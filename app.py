import json
import os
from html import escape
import streamlit as st
from google import genai
from agents import Agents, PROMPTS
from profile_resume import is_structured, validate_extraction, activate_profile, render_resume, edit_section, snapshot
from workspace import (STAGES,STATUSES,new_db,new_application,completion,next_stage,
                       answered_count,invalidate_final,normalize_application,now,
                       export_workspace,import_workspace,save_experience,remove_experience,
                       mark_profile_changed,fact_time,resume_target,preview_resume_patch,apply_resume_patch,restore_profile_version)

st.set_page_config(page_title='JobPrep AI｜求職工作台',page_icon='💼',layout='wide')
st.markdown('''<style>
[data-testid="stMainBlockContainer"], [data-testid="stAppViewContainer"] .main .block-container {max-width:1180px;padding-top:2.1rem;padding-bottom:4rem;}
[data-testid="stSidebar"] {border-right:1px solid #e0e8f2;}
[data-testid="stSidebar"] button {text-align:left;justify-content:flex-start;}
[data-testid="stTextArea"] textarea {border-radius:10px;line-height:1.6;}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button {border-radius:9px;font-weight:600;}
[data-testid="stExpander"] details {border-radius:11px;}
.jp-banner {background:linear-gradient(120deg,#142d50,#28578e);color:white;border-radius:18px;padding:25px 30px;margin:4px 0 20px;}
.jp-kicker {font-size:12px;letter-spacing:1.6px;color:#c6dcf8;font-weight:700;}
.jp-banner h1 {font-size:30px;line-height:1.35;margin:8px 0;color:#fff;padding:0;}
.jp-banner p {color:#e5edf9;margin:0;font-size:15px;line-height:1.6;}
.jp-steps {display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin-bottom:20px;}
.jp-step {border:1px solid #dce5f1;border-radius:11px;background:#f4f7fb;padding:11px;color:#455a73;font-size:13px;line-height:1.5;}
.jp-step strong {display:block;font-size:12px;margin-bottom:4px;}
.jp-step.active {background:#234d83;border-color:#234d83;color:white;}
.jp-step.done {background:#edf7f2;border-color:#c6e4d4;color:#23664b;}
.jp-step small {display:block;opacity:.85;margin-top:4px;}
.jp-instruction {background:#f1f5fa;border-left:4px solid #315eae;border-radius:8px;padding:13px 16px;margin:0 0 18px;font-size:14px;line-height:1.7;}
.jp-job {font-size:20px;font-weight:700;color:#172d49;margin-bottom:2px;overflow-wrap:anywhere;}
.jp-pill {display:inline-block;background:#e7eef9;color:#315eae;border-radius:7px;padding:3px 9px;font-size:12px;margin:5px 0;}
.jp-side-label {font-size:12px;color:#63758b;margin:12px 0 4px;font-weight:700;}
@media(max-width:720px){.jp-steps{grid-template-columns:repeat(2,minmax(0,1fr));}.jp-banner{padding:20px;}.jp-banner h1{font-size:25px;}}
</style>''',unsafe_allow_html=True)
s=st.session_state
if 'db' not in s: s.db=new_db()
s.db.setdefault('work_experiences',[])
s.db.setdefault('resume_apply_history',[])
s.db.setdefault('resume_layout',None)
s.db.setdefault('profile_history',[])
if 'experience_form_version' not in s: s.experience_form_version=0
if 'applications' not in s:
    # Preserve the old single-job session when possible.
    old=s.get('app',{})
    s.applications=[normalize_application(old)] if old.get('jd') else []
    if s.applications: s.applications[0]['title']='先前的職缺'
if 'active_id' not in s: s.active_id=s.applications[0]['id'] if s.applications else None
if 'view' not in s: s.view='home'
if 'epoch' not in s: s.epoch=0
if 'profile_version' not in s: s.profile_version=0
if 'pending_facts' not in s: s.pending_facts={}

def active(): return next((a for a in s.applications if a['id']==s.active_id),None)
def secret(name,default=''):
    try: return st.secrets.get(name,os.getenv(name,default))
    except Exception: return os.getenv(name,default)
def go(view): s.view=view
def touch(a): a['updated_at']=now()
def select_job(job_id,stage=None):
    s.active_id=job_id; s.epoch+=1; s.pending_facts={}
    a=active(); s.view=f'step{next_stage(s.db,a) if stage is None else stage}'
def create_job(company,title):
    a=new_application(company.strip(),title.strip()); s.applications.append(a); select_job(a['id'])
def profile_changed():
    s.profile_version=mark_profile_changed(s.applications,s.profile_version)
def key_for(name): return f'{name}_{s.epoch}_{s.active_id or "profile"}'
def context(a): return {'profile':s.db,'jd':a['jd'],'analysis':a['analysis']}
def run(fn):
    if not api_key: st.warning('請先在左側「AI 連線設定」提供 API Key，或設定 Streamlit Secrets。'); return None
    try:
        with st.spinner('AI 處理中，請稍候…'):
            return fn(Agents(genai.Client(api_key=api_key),model))
    except Exception as exc:
        msg=str(exc)
        if '429' in msg: st.error('API 額度或頻率受限（429）。請稍後重試或檢查額度。')
        elif '404' in msg: st.error('模型無法使用（404）。請使用 Colab 已成功呼叫的模型。')
        elif any(x in msg for x in ('403','401','API_KEY_INVALID')): st.error('API 金鑰或權限有問題。')
        else: st.error('生成失敗或輸出格式不正確，請重試。')
        return None

def banner(title,desc,kicker='JOBPREP AI / CAREER WORKSPACE'):
    st.markdown(f'<div class="jp-banner"><div class="jp-kicker">{escape(kicker)}</div><h1>{escape(title)}</h1><p>{escape(desc)}</p></div>',unsafe_allow_html=True)

def stepper(a,i):
    done=completion(s.db,a)
    parts=[]
    for n,label in enumerate(STAGES):
        cls='active' if n==i else 'done' if done[n] else ''
        status='目前步驟' if n==i else '已完成' if done[n] else '未完成' if n<=next_stage(s.db,a) else '待解鎖'
        parts.append(f'<div class="jp-step {cls}"><strong>{"✓" if done[n] and n!=i else f"STEP {n+1:02}"}</strong>{label}<small>{status}</small></div>')
    st.markdown('<div class="jp-steps">'+''.join(parts)+'</div>',unsafe_allow_html=True)

def instruction(task,next_text):
    st.markdown(f'<div class="jp-instruction"><b>本步驟：</b>{escape(task)}<br><b>下一步：</b>{escape(next_text)}</div>',unsafe_allow_html=True)

def footer(i,a,ready,reason=''):
    st.divider()
    col1,col2=st.columns([1,2])
    if i==0: col1.button('← 返回工作台',on_click=go,args=('home',),key=key_for('back_home'))
    else: col1.button('← 上一步：'+STAGES[i-1],on_click=go,args=(f'step{i-1}',),key=key_for('back'))
    if i<4:
        col2.button(f'下一步：{STAGES[i+1]} →',type='primary',disabled=not ready,on_click=go,args=(f'step{i+1}',),key=key_for('next'),use_container_width=True)
        if not ready: col2.caption(reason)
    else:
        col2.button('返回我的求職工作台 →',type='primary',on_click=go,args=('home',),key=key_for('finish'),use_container_width=True)

def fact_panel(scope,a=None):
    k=key_for('facts_'+scope)
    st.caption('只輸入真實經歷或事實修正，不要輸入寫作偏好。AI 整理後由你逐項確認。')
    detail=st.text_area('工作細節／事實修正',key=k,placeholder='例如：我負責基金比較資料，但沒有直接向客戶簡報。')
    if st.button('整理待確認資料',key=k+'_extract',disabled=not detail.strip()):
        result=run(lambda ai:ai.extract(s.db,detail))
        if result is not None:
            s.pending_facts[k]=[x for x in result if x['fact'] not in [y['fact'] for y in s.db['confirmed_updates']]]
            if not s.pending_facts[k]: st.info('沒有辨識到新事實。')
    pending=s.pending_facts.get(k,[])
    if pending:
        with st.form(k+'_form'):
            checks=[]; targets=[]
            labels={'':'一般背景（不指定經歷）',**{e['id']:e['company']+' · '+e['title'] for e in s.db['work_experiences']}}
            for n,x in enumerate(pending):
                checks.append(st.checkbox(x['fact'],key=k+f'_check_{n}_{x["fact"]}')); st.caption('原文依據：'+x['evidence'])
                targets.append(st.selectbox('此補充資料屬於哪段經歷？',list(labels),format_func=lambda v:labels[v],key=k+f'_target_{n}'))
            confirm=st.form_submit_button('儲存勾選的事實')
        if confirm:
            selected=[{**x,**({'experience_id':target} if target else {})} for x,ok,target in zip(pending,checks,targets) if ok]
            if selected and is_structured(s.db): snapshot(s.db,'確認補充事實')
            s.db['confirmed_updates'].extend([{**x,'updated_at':fact_time()} for x in selected]); s.pending_facts.pop(k,None)
            if selected:
                profile_changed()
                if a and scope=='resume':
                    # Existing finalized resume remains a historical snapshot until explicitly revised.
                    if not a['final_resume']: a['needs_revision']=True
                    touch(a)
                if a and scope=='interview': a['summary']=''; touch(a)
                st.success(f'已更新 {len(selected)} 項共用事實。其他職缺的既有履歷不會自動覆蓋。')
            else: st.info('未儲存任何資料。')

def resume_apply_panel(a):
    if not a.get('final_resume'): return
    st.subheader('套用至我的個人履歷（選用）')
    st.caption('將滿意的英文履歷段落同步至共用背景。其他職缺的確認履歷與面試紀錄不會覆蓋。')
    base=key_for('apply_'+str(len(a['history']))+'_'+str(s.profile_version))
    labels={} if is_structured(s.db) else {'original':'共用個人履歷文字'}
    labels.update({x['id']:x['company']+' · '+x['title']+' '+x['period'] for x in s.db['work_experiences']})
    if not labels:
        st.info('請先在個人資料庫新增或辨識對應的工作經歷。'); return
    target=st.selectbox('選擇要更新的位置',list(labels),format_func=lambda x:labels[x],key=base+'_target')
    k=base+'_'+target
    current=resume_target(s.db,target)
    source=a['final_resume']
    if s.pop('apply_notice',False): st.success('已套用至個人履歷。其他職缺的確認版本保留。')
    with st.expander('查看目前個人履歷與確認版本'):
        st.text(current);st.markdown('**本職缺已確認版本**');st.markdown(source)
    if st.button('AI 比對並預覽套用內容',key=k+'_auto',type='secondary',disabled=not current.strip()):
        result=run(lambda ai:ai.call('resume_apply',{'target_text':current,'target_label':labels[target],'confirmed_resume':source},True))
        if result is not None:
            try:
                before=result['before'];after=result['after']
                preview_resume_patch(current,before,after,source,target)
                s[k+'_before']=before;s[k+'_after']=after
            except (ValueError,KeyError,TypeError): st.warning('無法安全比對段落。請在下方手動貼上對應的完整行。')
    with st.expander('預覽／手動指定要套用的段落',expanded=True):
        before=st.text_area('要替換的原段落（完整行，逐字相同）',key=k+'_before',height=120)
        after=st.text_area('套用已確認版本的英文 bullet（完整行，逐字相同）',key=k+'_after',height=120)
        if before and after:
            try:
                updated=preview_resume_patch(current,before,after,source,target)
            except ValueError as exc: st.warning(str(exc))
            else:
                c1,c2=st.columns(2)
                c1.markdown('**修改前**');c1.text(before)
                c2.markdown('**修改後**');c2.text(after)
                if st.checkbox('查看套用後的完整目標文字',key=k+'_full'): st.text(updated)
                # Bind confirmation to this exact preview, not a prior edited proposal.
                import hashlib
                digest=hashlib.sha256(json.dumps([current,before,after,source],ensure_ascii=False).encode()).hexdigest()[:20]
                checked=st.checkbox('我確認兩段為同一工作經歷，且新版符合真實經歷、適合作為共用履歷',key=k+'_confirm_'+digest)
                if st.button('確認套用至我的個人履歷',type='primary',disabled=not checked,key=k+'_commit_'+digest):
                    try:
                        apply_resume_patch(s.db,target,before,after,a,current,source)
                        profile_changed();s.apply_notice=True;st.rerun()
                    except ValueError as exc: st.warning(str(exc))


def experience_panel():
    st.subheader('工作經歷管理')
    st.caption('可以直接新增實習、正職、專案或修改既有紀錄。不需要呼叫 AI；儲存即表示你確認這些資訊。所有職缺共用。')
    if s.pop('experience_notice',''): st.success('工作經歷已更新；既有確認履歷保留，未確認草稿需重新審查。')
    base=key_for('experience')
    with st.expander('＋ 新增工作經歷',expanded=not bool(s.db['work_experiences'])):
        with st.form(base+'_new_'+str(s.experience_form_version)):
            c1,c2=st.columns(2)
            company=c1.text_input('公司／組織名稱',placeholder='例如 Manulife')
            title=c2.text_input('職稱',placeholder='例如 Investment Analyst')
            period=st.text_input('任職期間（選填）',placeholder='例如 2026/06 – 至今')
            details=st.text_area('實際工作內容與成果',height=130,placeholder='請描述實際負責的工作、使用工具與有依據的成果。')
            replaces='' if is_structured(s.db) else st.text_input('若為原始履歷中既有經歷的修正，請指定原公司／職稱／期間（選填）',placeholder='新工作可留空')
            submit=st.form_submit_button('儲存工作經歷',type='primary')
        if submit:
            try:
                save_experience(s.db,company,title,period,details,replaces)
                profile_changed();s.experience_form_version+=1;s.experience_notice='saved';st.rerun()
            except ValueError as exc: st.warning(str(exc))
    if not s.db['work_experiences']:
        st.caption('尚無工作經歷卡片。可先解析履歷或新增經歷。')
    for entry in s.db['work_experiences']:
        eid=entry['id']; k=base+'_'+eid
        with st.container(border=True):
            st.markdown('**工作經歷**');st.write(entry['company']+' · '+entry['title'])
            if entry['period']: st.caption(entry['period'])
            st.write(entry['details'])
            if entry['replaces']: st.caption('修正原履歷：'+entry['replaces'])
            for fact in s.db['confirmed_updates']:
                if fact.get('experience_id')==eid: st.caption('已確認補充：'+fact['fact'])
            with st.expander('編輯工作經歷'):
                with st.form(k+'_edit_'+str(s.experience_form_version)):
                    c1,c2=st.columns(2)
                    company=c1.text_input('公司／組織名稱',value=entry['company'])
                    title=c2.text_input('職稱',value=entry['title'])
                    period=st.text_input('任職期間（選填）',value=entry['period'])
                    details=st.text_area('實際工作內容與成果',value=entry['details'],height=130)
                    replaces='' if is_structured(s.db) else st.text_input('修正原始履歷中的哪段經歷（選填）',value=entry['replaces'])
                    submit=st.form_submit_button('儲存修改',type='primary')
                if submit:
                    try:
                        save_experience(s.db,company,title,period,details,replaces,eid)
                        profile_changed();s.experience_form_version+=1;s.experience_notice='saved';st.rerun()
                    except ValueError as exc: st.warning(str(exc))
                st.caption('移除後，最新履歷與此經歷的已連結補充資料會同步移除；歷史版本保留，未連結的舊補充資料請自行檢查。' if is_structured(s.db) else '移除本紀錄不會刪除原始履歷或其他已確認的補充事實；如需完全移除，請一併修改那些來源。')
                checked=st.checkbox('確認移除這筆獨立工作經歷',key=k+'_confirm_delete')
                if st.button('移除工作經歷',key=k+'_delete',disabled=not checked):
                    remove_experience(s.db,eid);profile_changed();s.experience_notice='saved';st.rerun()

def profile_editor():
    if s.pop('parse_notice',False): st.success('已建立結構化職涯資料。工作經歷卡片與完整履歷會同步更新。')
    if not is_structured(s.db):
        st.subheader('匯入個人履歷')
        st.caption('貼上一次即可。AI 只擷取原文，不改寫或補充事實；確認後建立可編輯的經歷卡片。')
        resume=st.text_area('原始履歷（可貼英文）',value=s.db['original_resume'],height=260,key=key_for('resume_'+s.view),placeholder='貼上去識別化的履歷文字…')
        c1,c2=st.columns(2)
        parse=c1.button('儲存並自動解析履歷',type='primary',disabled=not resume.strip(),key=key_for('parse_profile'))
        save=c2.button('僅儲存文字（略過 AI）',disabled=not resume.strip(),key=key_for('save_profile'))
        if parse or save:
            source=resume.strip().replace('\r\n','\n').replace('\r','\n')
            if source!=s.db['original_resume']:
                if s.db['original_resume']: snapshot(s.db,'更新匯入履歷前')
                s.db['original_resume']=source;profile_changed()
            s.pop('resume_parse_pending',None)
            if parse:
                proposal=run(lambda ai:ai.call('resume_parser',{'resume_text':source},True))
                if proposal is not None:
                    try:
                        validate_extraction(source,proposal)
                        s.resume_parse_pending={'source':source,'proposal':proposal,'epoch':s.epoch,'profile_version':s.profile_version}
                    except ValueError as exc: st.warning('無法安全解析：'+str(exc)+' 原文已儲存，可重試。')
            else: st.success('已儲存完整履歷，可之後再解析。')
        pending=s.get('resume_parse_pending')
        if pending and pending['source']==s.db['original_resume'] and pending['epoch']==s.epoch and pending['profile_version']==s.profile_version:
            proposal=pending['proposal']; parsed=validate_extraction(pending['source'],proposal); entries=parsed['experiences']
            st.subheader('確認 AI 解析結果')
            st.info(f'辨識到 {len(entries)} 筆工作經歷及 {len(proposal.get("sections",[]))} 個其他區塊。未辨識原文也會完整保留。')
            if not entries: st.warning('沒有辨識到工作經歷。可重試或確認後手動新增。')
            for entry in entries:
                with st.container(border=True):
                    st.write(entry['company']+' · '+entry['title']);st.caption(entry['period'] or '未提供期間');st.text(entry['details'])
            with st.expander('查看其他區塊與保留的原文'):
                for part in parsed['layout']:
                    if part['kind']=='text' and part['text'].strip(): st.caption(part['label']);st.text(part['text'])
            mappings={}; choices=['請選擇','append']+list(range(len(entries)))
            if s.db['work_experiences']:
                st.warning('偵測到舊版手動經歷。請指定合併方式；對應的舊紀錄會保留其最新內容並替代原文解析段落。')
                for e in s.db['work_experiences']:
                    with st.expander(e['company']+' · '+e['title'],expanded=True):
                        st.text(e['details'])
                        mappings[e['id']]=st.selectbox('合併至解析經歷或保留為新經歷',choices,format_func=lambda x:'請選擇' if x=='請選擇' else '另外保留（確認不是重複經歷）' if x=='append' else '取代 '+entries[x]['company']+' · '+entries[x]['title'],key=key_for('merge_'+e['id']+'_'+str(s.profile_version)))
            ready=all(x!='請選擇' for x in mappings.values())
            import hashlib
            digest=hashlib.sha256(json.dumps([pending['source'],proposal,mappings],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]
            checked=st.checkbox('我已確認解析結果與合併方式，建立可編輯的個人履歷',key=key_for('parse_confirm_'+digest))
            if st.button('確認並建立個人資料卡片',type='primary',disabled=not ready or not checked,key=key_for('parse_commit_'+digest)):
                try:
                    activate_profile(s.db,pending['source'],proposal,mappings);profile_changed();s.pop('resume_parse_pending',None);s.epoch+=1;s.parse_notice=True;st.rerun()
                except ValueError as exc: st.warning(str(exc))
            if st.button('取消解析，保留原文',key=key_for('cancel_parse')): s.pop('resume_parse_pending',None);st.rerun()
        elif s.db['original_resume']: st.success('完整履歷已儲存。AI 可以使用此資料，不必重複填寫。')
    else:
        st.success('個人履歷已結構化。以下是最新整合版本。')
        current=render_resume(s.db)
        with st.expander('查看最新完整履歷',expanded=True):
            st.text(current)
            st.download_button('下載最新英文履歷 TXT',current,file_name='my_resume.txt',key=key_for('download_current_resume'))
        with st.expander('學歷、技能、證照及其他履歷區塊'):
            st.caption('原文區塊可直接編輯；工作經歷請在下方卡片編輯。未辨識內容也保留在這裡。')
            for part in s.db['resume_layout']:
                if part['kind']!='text' or not part['text'].strip(): continue
                k=key_for('section_'+part['id']+'_'+str(s.profile_version))
                with st.form(k):
                    value=st.text_area(part['label'],value=part['text'],height=110)
                    submit=st.form_submit_button('儲存區塊')
                if submit:
                    if value!=part['text']: edit_section(s.db,part['id'],value);profile_changed();st.rerun()
        st.caption('已確認的補充事實供 AI 使用；只有編輯履歷區塊或套用英文履歷時才會改寫英文正文。')
    with st.expander(f'個人履歷歷史版本（{len(s.db["profile_history"])}）'):
        for n,v in enumerate(reversed(s.db['profile_history'])):
            st.caption(v['updated_at']+' · '+v['reason'])
            k=key_for('history_resume_'+str(n)+'_'+str(s.profile_version))
            st.download_button('下載該版本',v['resume'],file_name='resume_history.txt',key=k)
            if st.checkbox('預覽／還原此版本',key=k+'_preview'):
                st.text(v['resume'])
                approved=st.checkbox('確認還原此版個人資料（含工作經歷及補充事實）；各職缺既有版本保留',key=k+'_confirm')
                if st.button('還原此版本',disabled=not approved,key=k+'_restore'):
                    try:
                        restore_profile_version(s.db,len(s.db['profile_history'])-1-n);profile_changed();s.epoch+=1;s.pending_facts={};s.pop('resume_parse_pending',None);st.rerun()
                    except (ValueError,KeyError,TypeError) as exc: st.warning('無法還原此版本，現有資料保留。')
        if not s.db['profile_history']: st.caption('尚無歷史版本。')


with st.sidebar:
    st.markdown('## JobPrep AI'); st.caption('你的個人化求職工作台')
    st.button('我的求職工作台',type='primary' if s.view=='home' else 'secondary',use_container_width=True,on_click=go,args=('home',),key='side_home')
    st.button('個人資料庫',type='primary' if s.view=='profile' else 'secondary',use_container_width=True,on_click=go,args=('profile',),key='side_profile')
    a=active()
    if a:
        st.divider(); st.markdown('**目前準備的職缺**'); st.write(f'{a["company"] or "未命名公司"} · {a["title"] or "未命名職缺"}')
        done=completion(s.db,a); st.progress(sum(done)/5,text=f'已完成 {sum(done)}/5 階段')
        for i,label in enumerate(STAGES):
            state='目前步驟' if s.view==f'step{i}' else '已完成' if done[i] else '可開始' if i<=next_stage(s.db,a) else '待解鎖'
            st.button(f'{i+1:02}  {label} · {state}',type='primary' if s.view==f'step{i}' else 'secondary',disabled=i>next_stage(s.db,a),use_container_width=True,on_click=go,args=(f'step{i}',),key=f'side_step{i}')
    st.divider()
    with st.expander('AI 連線設定',expanded=not bool(secret('GEMINI_API_KEY'))):
        own=st.text_input('Gemini API Key（不匯出）',type='password',key='api_own')
        api_key=own.strip() or secret('GEMINI_API_KEY')
        model=st.text_input('Gemini 模型',value=secret('GEMINI_MODEL','gemini-3.5-flash-lite'),key='api_model').strip()
        st.caption('金鑰不會寫入備份。請使用 Colab 已成功呼叫的模型。')
    with st.expander('資料與隱私'):
        st.caption('資料僅保留在本工作階段；重新連線可能遺失。模型請求會傳送至 Gemini。請使用去識別化資料。')
        if st.checkbox('我確認要清除所有資料',key='clear_confirm') and st.button('清除工作台'):
            s.db=new_db();s.applications=[];s.active_id=None;s.pending_facts={};s.epoch+=1;s.profile_version=0;s.view='home';st.rerun()

a=active()
if s.view.startswith('step') and not a: s.view='home'

if s.view=='home':
    banner('我的求職工作台','管理所有求職計畫、專屬履歷版本與面試準備進度。','JOBPREP AI / MY WORKSPACE')
    c1,c2,c3=st.columns(3)
    c1.metric('求職計畫',len(s.applications));c2.metric('履歷修改中',sum(bool(x['history']) and not x['final_resume'] for x in s.applications));c3.metric('已確認履歷',sum(bool(x['final_resume']) for x in s.applications))
    if not s.db['original_resume']:
        st.info('第一次使用？先建立共用個人資料庫，之後每個職缺都可以重複使用。')
        st.button('建立個人資料 →',type='primary',on_click=go,args=('profile',),key='home_profile')
    else: st.caption(f'共用個人履歷已建立 · 已確認補充資料 {len(s.db["confirmed_updates"])} 項 · 工作經歷 {len(s.db["work_experiences"])} 筆')
    st.subheader('我的求職計畫')
    with st.expander('＋ 新增職缺',expanded=not bool(s.applications)):
        with st.form('new_job',clear_on_submit=True):
            c1,c2=st.columns(2);company=c1.text_input('公司名稱',placeholder='例如 BlackRock');title=c2.text_input('職缺名稱',placeholder='例如 Analyst, Sales')
            submit=st.form_submit_button('建立職缺並開始準備 →',type='primary')
        if submit:
            if company.strip() and title.strip(): create_job(company,title);st.rerun()
            else: st.warning('請填寫公司及職缺名稱。')
    if not s.applications: st.caption('目前沒有求職計畫。新增第一個職缺開始準備。')
    for job in s.applications:
        jid=job['id'];done=completion(s.db,job);n=next_stage(s.db,job)
        actions=['建立個人資料','繼續職缺分析','繼續履歷修改','繼續模擬面試','查看成果報告']
        with st.container(border=True):
            c1,c2=st.columns([3,1])
            c1.markdown(f'<div class="jp-job">{escape(job["company"] or "未命名公司")}</div>',unsafe_allow_html=True);c1.write(job['title'] or '未命名職缺')
            status=c2.selectbox('實際申請狀態',STATUSES,index=STATUSES.index(job['status']),key='status_'+jid)
            if status!=job['status']: job['status']=status;touch(job)
            st.progress(sum(done)/5,text=f'準備進度 {sum(done)}/5 階段 · '+('全部完成' if all(done) else f'下一步：{STAGES[n]}'))
            st.caption('　'.join(('✓ ' if ok else '○ ')+label for label,ok in zip(STAGES,done)))
            c1,c2=st.columns([2,1]);c1.caption(f'履歷：'+('已確認最終版本' if job['final_resume'] else f'修改中 · V{len(job["history"])}' if job['history'] else '尚未建立初稿')+f'　｜　面試：{answered_count(job)}/5 題')
            c2.button(actions[n]+' →',type='primary',key='continue_'+jid,on_click=select_job,args=(jid,),use_container_width=True)
            if job['analysis'] and job['profile_version']!=s.profile_version: st.caption('共用個人資料有更新；可於職缺分析頁重新分析，既有履歷保留。')
            with st.expander('查看履歷版本與職缺資料'):
                if job['jd']: st.markdown('**職缺 JD**');st.write(job['jd'])
                if job['final_resume']: st.markdown('**已確認履歷**');st.markdown(job['final_resume']);st.download_button('下載確認履歷',job['final_resume'],file_name='resume.md',key='finaldl_'+jid)
                for i,v in reversed(list(enumerate(job['history']))):
                    st.markdown(f'**版本 V{i+1} · {v["review"]["status"]}**');st.markdown(v['draft']);st.caption(v['request'] or '初稿');st.divider()
                if not job['history']: st.caption('尚未生成履歷。')
                if st.checkbox('確認刪除此求職計畫',key='deletecheck_'+jid) and st.button('刪除這個職缺',key='delete_'+jid):
                    s.applications=[x for x in s.applications if x['id']!=jid]
                    if s.active_id==jid: s.active_id=None;s.epoch+=1;s.pending_facts={}
                    st.rerun()
    with st.expander('工作台備份與還原（包含所有職缺）'):
        st.caption('JSON 包含個人資料與所有準備紀錄，請自行保管；不含 API Key。')
        st.download_button('匯出完整工作台 JSON',json.dumps(export_workspace(s.db,s.applications,s.profile_version),ensure_ascii=False,indent=2),file_name='jobprep_workspace.json',mime='application/json')
        upload=st.file_uploader('匯入備份 JSON（取代目前工作台）',type='json',key='workspace_import')
        if upload and st.checkbox('我確認匯入會取代目前所有資料',key='restore_confirm') and st.button('還原工作台'):
            try:
                db,apps,pv=import_workspace(json.loads(upload.getvalue()));s.db=db;s.applications=apps;s.profile_version=pv;s.active_id=None;s.epoch+=1;s.pending_facts={};st.success('已還原工作台。');st.rerun()
            except Exception: st.error('無法匯入：備份格式不符或屬於舊 Colab 申請紀錄。現有資料未變更。')

elif s.view=='profile' or s.view=='step0':
    is_step=s.view=='step0'
    banner('Step 01｜建立個人資料庫' if is_step else '個人資料庫','建立可重複使用的背景，所有職缺共用已確認的經歷。')
    if is_step: stepper(a,0)
    instruction('首次貼上履歷並確認 AI 解析；之後直接編輯各區塊與工作經歷。','選擇或新增職缺，開始分析目標 JD。')
    profile_editor()
    experience_panel()
    with st.expander(f'履歷套用紀錄（{len(s.db["resume_apply_history"])} 次）'):
        for record in reversed(s.db['resume_apply_history']):
            st.markdown('**'+record['label']+'**');st.caption(record['company']+' · '+record['title']+' · V'+record['version']+' · '+record['updated_at'])
            c1,c2=st.columns(2);c1.text(record['before']);c2.text(record['after'])
            st.download_button('下載套用前的目標文字',record['previous_target'],file_name='previous_resume_section.txt',key=key_for('apply_backup_'+str(record['updated_at'])))
        if not s.db['resume_apply_history']: st.caption('尚無套用紀錄。')
    with st.expander('補充或修正個人經歷'): fact_panel('profile')
    with st.expander(f'已確認的補充資料（{len(s.db["confirmed_updates"])} 項）'):
        for i,x in enumerate(s.db['confirmed_updates']):
            c1,c2=st.columns([5,1]);c1.write(x['fact'])
            if c2.button('移除',key=key_for('deletefact'+str(i))):
                if is_structured(s.db): snapshot(s.db,'移除補充事實')
                s.db['confirmed_updates'].pop(i);profile_changed();st.rerun()
        if not s.db['confirmed_updates']: st.caption('目前沒有補充資料。')
    with st.expander('僅備份個人資料（不含申請紀錄）'):
        st.download_button('匯出個人資料 JSON',json.dumps(s.db,ensure_ascii=False,indent=2),file_name='candidate_profile.json',mime='application/json')
        st.caption('需要完整備份或匯入時，請回到工作台底部。')
    if is_step: footer(0,a,bool(s.db['original_resume']),'請先儲存原始履歷。')
    else:
        if a: st.button('返回目前職缺 →',type='primary',on_click=select_job,args=(a['id'],))
        st.button('返回工作台，選擇職缺 →',on_click=go,args=('home',))

elif s.view.startswith('step'):
    i=int(s.view[-1]);done=completion(s.db,a)
    descriptions=['','了解職缺需求、個人優勢與能力缺口。','透過多輪修改，產出經人工確認的履歷建議。','使用最新個人背景練習職缺專屬題目。','整理確認履歷與面試準備成果。']
    banner(f'Step {i+1:02}｜{STAGES[i]}',f'{a["company"]} · {a["title"]}｜{descriptions[i]}')
    stepper(a,i)
    if i>next_stage(s.db,a):
        st.warning('請先完成前一階段。');st.button('前往下一個未完成步驟',on_click=go,args=(f'step{next_stage(s.db,a)}',));st.stop()
    if a['analysis'] and a['profile_version']!=s.profile_version: st.info('個人資料有更新。AI 後續生成會使用最新背景；既有分析或已確認履歷保留為先前版本。可回職缺分析頁更新分析。')
    if i==1:
        instruction('貼上 JD 並執行分析，再產生履歷修改建議。','進入履歷修改，補充事實並與 AI 討論。')
        jd=st.text_area('目標職缺 JD',value=a['jd'],height=230,key=key_for('jd'),disabled=bool(a['analysis']))
        if a['analysis']: st.caption('已分析的 JD 固定於本職缺；如需不同 JD，請新增職缺，避免混用版本。')
        if st.button('重新分析（保留既有履歷版本）' if a['analysis'] else '分析職缺與候選人',type='primary',disabled=not jd.strip(),key=key_for('analyse')):
            result=run(lambda ai:ai.call('analyst',{'profile':s.db,'jd':jd.strip()}))
            if result is not None: a.update(jd=jd.strip(),analysis=result,profile_version=s.profile_version);touch(a);st.rerun()
        if a['analysis']:
            st.subheader('職缺適配分析');st.markdown(a['analysis'])
            if st.button('更新履歷修改建議' if a['advice'] else '產生履歷修改建議',type='primary'):
                result=run(lambda ai:ai.call('advisor',context(a)))
                if result is not None: a['advice']=result;touch(a);st.rerun()
            if a['advice']: st.subheader('履歷修改建議');st.markdown(a['advice']);st.success('分析與修改方向已準備完成。')
        footer(i,a,bool(a['analysis'] and a['advice']),'請先完成分析及履歷修改建議。')
    elif i==2:
        instruction('查看 AI 建議、確認新事實、產生並反覆修改履歷；最後人工確認。','依最終履歷生成專屬面試題。')
        st.button('＋ 新增／編輯共用工作經歷',on_click=go,args=('profile',),key=key_for('edit_experience_link'))
        with st.expander('AI 初始修改建議與待確認問題',expanded=not a['history']): st.markdown(a['advice'])
        with st.expander('補充或修正個人事實（選用）',expanded=not a['history']): fact_panel('resume',a)
        st.subheader('多輪履歷修改')
        if a['needs_revision']: st.warning('候選人資料已更新，請重新生成並審查。')
        for n,v in enumerate(a['history']):
            with st.expander(f'版本 V{n+1}｜{v["review"]["status"]}',expanded=n==len(a['history'])-1):
                if v['request']: st.caption('修改要求：'+v['request'])
                st.markdown(v['draft']);st.markdown('**Reviewer 審查**');st.markdown(v['review']['feedback'])
        request=st.text_area('本輪修改要求（寫作偏好）',key=key_for('request'+str(len(a['history']))),placeholder='例如：更強調基金分析，將第一點縮短。')
        st.caption('新經歷請先在上方確認，不能只寫在修改要求中。')
        allow=True
        if a['final_resume']:
            allow=st.checkbox('我了解重新修改成功後會取消最終確認及清除本職缺現有面試練習和總結（履歷歷史保留）',key=key_for('reopen'))
        if st.button('產生履歷初稿與審查' if not a['history'] else '產生新版履歷與審查',type='primary',disabled=not allow):
            previous=a['history'][-1] if a['history'] else {}
            def revision(ai):
                draft=ai.call('writer',{**context(a),'advice':a['advice'],'requests':[x['request'] for x in a['history']]+[request],'previous':previous})
                return {'request':request,'draft':draft,'review':ai.review(s.db,a['jd'],draft)}
            result=run(revision)
            if result is not None: invalidate_final(a);a['history'].append(result);a['needs_revision']=False;touch(a);st.rerun()
        if a['history']:
            v=a['history'][-1]
            if a['final_resume']: st.success('最終履歷已確認。')
            elif v['review']['status']=='PASS' and not a['needs_revision']:
                checked=st.checkbox('我已核對這份履歷，確認符合真實經歷',key=key_for('confirm'+str(len(a['history']))))
                if st.button('確認最終履歷',type='primary',disabled=not checked): a['final_resume']=v['draft'];touch(a);st.rerun()
            else: st.warning('仍有審查問題，請提出修改要求並重新生成。')
        if a['final_resume']: resume_apply_panel(a)
        footer(i,a,bool(a['final_resume'] and not a['needs_revision']),'請通過 Reviewer 審查並人工確認最終履歷。')
    elif i==3:
        instruction('產生五道題目，每題作答並取得教練回饋，可反覆練習。','完成五題後，查看面試總結與履歷。')
        language=st.selectbox('面試語言',['英文','繁體中文'],key=key_for('language'),disabled=bool(a['questions']))
        if not a['questions'] and st.button('生成五道面試題',type='primary'):
            result=run(lambda ai:ai.questions({**context(a),'final_resume':a['final_resume'],'language':language}))
            if result is not None:a['questions']=result;a['index']=0;touch(a);st.rerun()
        if a['questions']:
            # Revisit unanswered legacy skipped questions before finishing.
            if a['index']>=5 and answered_count(a)<5:
                missing=set(range(5))-{x['index'] for x in a['answers']};a['index']=min(missing)
            index=a['index'];st.progress(answered_count(a)/5,text=f'已回答 {answered_count(a)}/5 題')
            if index<len(a['questions']):
                q=a['questions'][index];st.subheader(f'第 {index+1} 題｜{q["category"]}');st.write(q['question']);past=[x for x in a['answers'] if x['index']==index]
                for n,x in enumerate(past):
                    with st.expander(f'練習版本 {n+1}',expanded=n==len(past)-1): st.write(x['answer']);st.markdown(x['feedback'])
                answer=st.text_area('你的回答',key=key_for(f'answer{index}_{len(past)}'),height=170)
                if st.button('取得教練回饋',type='primary',disabled=not answer.strip()):
                    result=run(lambda ai:ai.call('coach',{**context(a),'final_resume':a['final_resume'],'question':q,'answer':answer,'previous':past[-1] if past else {}}))
                    if result is not None:a['answers'].append({'index':index,'question':q,'answer':answer,'feedback':result});a['summary']='';touch(a);st.rerun()
                if st.button('下一題 →' if index<4 else '完成本輪練習',disabled=not past):a['index']+=1;a['summary']='';touch(a);st.rerun()
                if not past:st.caption('請先回答本題並取得回饋。')
            else: st.success('已完成五道面試練習。')
        with st.expander('面試中補充真實經歷（選用）'):fact_panel('interview',a)
        footer(i,a,bool(a['index']>=5 and answered_count(a)==5),'請先完成五道面試練習。')
    elif i==4:
        instruction('查看最終履歷並產生面試總結。','返回工作台，準備其他職缺或匯出成果。')
        st.subheader('最終履歷');st.markdown(a['final_resume']);st.download_button('下載履歷建議',a['final_resume'],file_name='resume_suggestions.md')
        resume_apply_panel(a)
        st.subheader('面試總結');st.caption(f'已回答 {answered_count(a)}/5 題')
        if st.button('產生面試練習總結',type='primary',disabled=not a['answers']):
            result=run(lambda ai:ai.call('summary',{**context(a),'questions':a['questions'],'answers':a['answers']}))
            if result is not None:a['summary']=result;touch(a);st.rerun()
        if a['summary']:st.markdown(a['summary']);st.success('本職缺求職準備已完成。')
        st.download_button('匯出本次申請紀錄',json.dumps({'profile':s.db,'application':a},ensure_ascii=False,indent=2),file_name='jobprep_report.json',mime='application/json')
        with st.expander('查看 AI 角色 Prompt（報告用）'):
            for name,p in PROMPTS.items():st.markdown('**'+name+'**');st.code(p,language=None)
        footer(i,a,True)

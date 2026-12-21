import json
import os
import streamlit as st
from google import genai
from agents import Agents, PROMPTS

st.set_page_config(page_title='JobPrep AI｜求職工作台', page_icon='💼', layout='wide')

def new_db(): return {'original_resume':'', 'confirmed_updates':[]}
def new_application(): return {'jd':'','analysis':'','advice':'','history':[], 'final_resume':'','questions':[], 'answers':[], 'index':0,'summary':''}
if 'db' not in st.session_state: st.session_state.db=new_db()
if 'app' not in st.session_state: st.session_state.app=new_application()
if 'pending' not in st.session_state: st.session_state.pending=[]
if 'pages_epoch' not in st.session_state: st.session_state.pages_epoch=0
s=st.session_state

def secret(name, default=''):
    try: return st.secrets.get(name, os.getenv(name,default))
    except Exception: return os.getenv(name,default)

def reset_application():
    s.app=new_application(); s.pending=[]; s.pages_epoch+=1

def profile(): return s.db

def context(): return {'profile':profile(),'jd':s.app['jd'],'analysis':s.app['analysis']}

def invalidate_final():
    a=s.app
    a.update(final_resume='',questions=[],answers=[],index=0,summary='')

def invalidate_analysis():
    invalidate_final(); s.app.update(analysis='',advice='',history=[])

def run(fn):
    if not key:
        st.warning('請在側欄輸入 API Key，或設定伺服器 Secrets。'); return None
    try:
        with st.spinner('AI 處理中…'):
            return fn(Agents(genai.Client(api_key=key), model))
    except Exception as exc:
        # Never print request or credentials to the public interface.
        msg=str(exc)
        if '429' in msg: st.error('API 額度或頻率受限（429）。請稍後重試或檢查額度。')
        elif '404' in msg: st.error('模型不存在或無法使用（404）。請輸入 Colab 已成功使用的 MODEL。')
        elif '403' in msg or '401' in msg or 'API_KEY_INVALID' in msg: st.error('API 金鑰或權限有問題。')
        else: st.error('生成失敗或輸出格式不正確，請重試。既有資料不會被刪除。')
        return None

def fact_panel(scope):
    st.markdown('#### 補充或修正個人事實')
    st.caption('只輸入真實經歷，不要放寫作偏好；AI 提取後，由你逐項確認。')
    detail=st.text_area('工作細節／事實修正',key=f'fact_{scope}_{s.pages_epoch}',placeholder='例如：我負責準備基金比較資料，但沒有直接向客戶簡報。')
    if st.button('整理待確認資料',key=f'extract_{scope}_{s.pages_epoch}',disabled=not detail.strip()):
        result=run(lambda ai: ai.extract(profile(), detail))
        if result is not None:
            s.pending=[x for x in result if x['fact'] not in [y['fact'] for y in s.db['confirmed_updates']]]
            if not s.pending: st.info('沒有辨識到可新增的事實。')
    if s.pending:
        st.write('待確認資料：')
        with st.form(f'approve_{scope}_{s.pages_epoch}'):
            checks=[st.checkbox(x['fact'],key=f'pending_{scope}_{i}_{x["fact"]}') for i,x in enumerate(s.pending)]
            for x in s.pending: st.caption('原文依據：'+x['evidence'])
            confirm=st.form_submit_button('儲存勾選的事實')
        if confirm:
            selected=[x for x,ok in zip(s.pending,checks) if ok]
            s.db['confirmed_updates'].extend(selected); s.pending=[]
            if selected:
                # Before finalization require regeneration using newest profile.
                # During interview keep approved resume as historical snapshot.
                if scope != 'interview':
                    invalidate_final()
                    s.app['needs_revision']=True
                else:
                    s.app['summary']=''
                    st.info('面試補充已儲存；已確認履歷保留為歷史版本，後續履歷修改可使用新資料。')
                st.success(f'已儲存 {len(selected)} 項確認資料。')
            else: st.info('未儲存任何新資料。')

with st.sidebar:
    st.title('JobPrep AI')
    st.caption('個人化求職工作台')
    page=st.radio('功能導覽',['1 個人資料庫','2 職缺分析','3 履歷修改','4 模擬面試','5 成果報告'])
    st.divider()
    own_key=st.text_input('Gemini API Key（不儲存至匯出檔）',type='password')
    key=own_key.strip() or secret('GEMINI_API_KEY')
    model=st.text_input('Gemini 模型',value=secret('GEMINI_MODEL','gemini-3.5-flash-lite')).strip()
    st.caption('請使用 Colab 已成功呼叫的模型名稱。')
    st.caption('資料僅保留於當前工作階段。重新連線可能遺失，請匯出備份。模型請求會傳送至 Gemini。請使用去識別化資料。')
    if st.button('清除本次所有資料'):
        s.db=new_db(); reset_application(); st.rerun()

st.title(page[2:])
a=s.app
if page.startswith('1'):
    st.caption('建立可重複使用的個人背景；只有你確認的資訊才會加入資料庫。')
    resume=st.text_area('原始履歷（可貼英文）',value=s.db['original_resume'],height=270,key=f'resume_{s.pages_epoch}')
    if st.button('儲存原始履歷',disabled=not resume.strip()):
        if resume.strip()!=s.db['original_resume']:
            s.db={'original_resume':resume.strip(),'confirmed_updates':[]}; reset_application(); st.success('已儲存新履歷，並清除舊職缺及補充資料以避免混用。')
        else: st.info('履歷沒有變更。')
    if s.db['original_resume']:
        st.success('原始履歷已儲存，可前往「職缺分析」。')
        fact_panel('profile')
    st.subheader('已確認的補充資料')
    for i,x in enumerate(s.db['confirmed_updates']):
        c1,c2=st.columns([5,1]); c1.write(x['fact'])
        if c2.button('移除',key=f'delete_{i}'):
            s.db['confirmed_updates'].pop(i); invalidate_analysis(); st.rerun()
    if not s.db['confirmed_updates']: st.caption('目前沒有補充資料。')
    st.download_button('匯出個人資料 JSON',json.dumps(s.db,ensure_ascii=False,indent=2),file_name='candidate_profile.json',mime='application/json')
    upload=st.file_uploader('匯入已備份的個人資料 JSON（將取代目前資料）',type='json')
    if upload and st.button('確認匯入並取代目前資料'):
        try:
            d=json.loads(upload.getvalue()); updates=d['confirmed_updates']
            if not isinstance(d['original_resume'],str) or not d['original_resume'].strip() or not isinstance(updates,list): raise ValueError()
            normalized=[]
            for x in updates:
                if isinstance(x,str): normalized.append({'fact':x,'evidence':'由使用者匯入的確認資料'})
                elif isinstance(x,dict) and isinstance(x.get('fact'),str) and isinstance(x.get('evidence'),str): normalized.append({'fact':x['fact'],'evidence':x['evidence']})
                else: raise ValueError()
            s.db={'original_resume':d['original_resume'],'confirmed_updates':normalized}; reset_application(); st.success('已匯入。')
        except Exception: st.error('JSON 格式不符合候選人資料庫。')
elif page.startswith('2'):
    if not s.db['original_resume']: st.info('請先儲存個人履歷。'); st.stop()
    jd=st.text_area('目標職缺 JD',value=a['jd'],height=230,key=f'jd_{s.pages_epoch}')
    if st.button('分析職缺與候選人',type='primary',disabled=not jd.strip()):
        result=run(lambda ai: ai.call('analyst',{'profile':profile(),'jd':jd.strip()}))
        if result is not None:
            s.app=new_application(); a=s.app; a.update(jd=jd.strip(),analysis=result); s.pending=[]
    if a['analysis']:
        st.subheader('職缺適配分析'); st.markdown(a['analysis'])
        if st.button('產生履歷修改建議',type='primary'):
            result=run(lambda ai: ai.call('advisor',context()))
            if result is not None: a['advice']=result
        if a['advice']:
            st.subheader('履歷修改建議'); st.markdown(a['advice']); st.success('可以前往「履歷修改」繼續討論。')
elif page.startswith('3'):
    if not a['advice']: st.info('請先完成職缺分析及履歷修改建議。'); st.stop()
    with st.expander('AI 初始修改建議與待確認問題',expanded=not a['history']): st.markdown(a['advice'])
    fact_panel('resume')
    st.divider(); st.subheader('多輪履歷修改')
    if a.get('needs_revision'): st.warning('候選人資料有更新，請重新產生並審查履歷。')
    for i,v in enumerate(a['history']):
        with st.expander(f'版本 V{i+1}｜{v["review"]["status"]}',expanded=i==len(a['history'])-1):
            if v['request']: st.caption('修改要求：'+v['request'])
            st.markdown(v['draft']); st.markdown('**Reviewer 審查**'); st.markdown(v['review']['feedback'])
    request=st.text_area('本輪修改要求（僅寫作偏好）',key=f'request_{s.pages_epoch}_{len(a["history"])}',placeholder='例如：更強調基金分析，將第一點縮短。')
    st.caption('若要補充新經歷，請使用上方事實確認區，不能只寫在修改要求中。')
    if st.button('產生初稿' if not a['history'] else '產生新版履歷與審查',type='primary'):
        previous=a['history'][-1] if a['history'] else {}
        def revision(ai):
            draft=ai.call('writer',{**context(),'advice':a['advice'],'requests':[x['request'] for x in a['history']]+[request],'previous':previous})
            review=ai.review(profile(),a['jd'],draft)
            return {'request':request,'draft':draft,'review':review}
        result=run(revision)
        if result is not None:
            invalidate_final(); a['history'].append(result); a['needs_revision']=False; st.rerun()
    if a['history']:
        v=a['history'][-1]
        if a['final_resume']: st.success('最終履歷已確認，可前往模擬面試。')
        elif v['review']['status']=='PASS' and not a.get('needs_revision'):
            checked=st.checkbox('我已確認這份履歷符合真實經歷',key=f'confirm_resume_{s.pages_epoch}_{len(a["history"])}')
            if st.button('確認最終履歷',disabled=not checked):
                a['final_resume']=v['draft']; st.rerun()
        else: st.warning('仍有審查問題或資料更新，請修改後重新審查。')
elif page.startswith('4'):
    if not a['final_resume']: st.info('請先確認最終履歷。'); st.stop()
    language=st.selectbox('面試語言',['英文','繁體中文'])
    if not a['questions']:
        if st.button('生成五道面試題',type='primary'):
            result=run(lambda ai: ai.questions({**context(),'final_resume':a['final_resume'],'language':language}))
            if result is not None: a['questions']=result; a['index']=0; st.rerun()
    if a['questions']:
        index=a['index']; st.progress(min(index/5,1),text=f'已前進 {index}/5 題')
        if index<len(a['questions']):
            q=a['questions'][index]; st.subheader(f'第 {index+1} 題｜{q["category"]}'); st.write(q['question'])
            past=[x for x in a['answers'] if x['index']==index]
            for i,x in enumerate(past):
                with st.expander(f'練習版本 {i+1}',expanded=i==len(past)-1):
                    st.write(x['answer']); st.markdown(x['feedback'])
            answer=st.text_area('你的回答',key=f'answer_{s.pages_epoch}_{index}_{len(past)}',height=170)
            if st.button('取得教練回饋',type='primary',disabled=not answer.strip()):
                result=run(lambda ai: ai.call('coach',{**context(),'final_resume':a['final_resume'],'question':q,'answer':answer,'previous':past[-1] if past else {}}))
                if result is not None: a['answers'].append({'index':index,'question':q,'answer':answer,'feedback':result}); a['summary']=''; st.rerun()
            if st.button('下一題' if index<4 else '結束本輪練習'):
                a['index']+=1; a['summary']=''; st.rerun()
        else: st.success('已走完題庫；可前往成果報告生成總結。')
        with st.expander('面試中補充真實經歷'): fact_panel('interview')
elif page.startswith('5'):
    st.subheader('最終履歷')
    if a['final_resume']:
        st.markdown(a['final_resume']); st.download_button('下載履歷建議文字',a['final_resume'],file_name='resume_suggestions.md')
    else: st.caption('尚未確認履歷。')
    st.subheader('面試總結')
    answered=len({x['index'] for x in a['answers']}); st.caption(f'已回答 {answered}/5 題（重複練習不重複計數）')
    if st.button('產生面試練習總結',disabled=not a['answers']):
        result=run(lambda ai: ai.call('summary',{**context(),'questions':a['questions'],'answers':a['answers']}))
        if result is not None: a['summary']=result
    if a['summary']: st.markdown(a['summary'])
    st.download_button('匯出完整本次申請紀錄',json.dumps({'profile':s.db,'application':a},ensure_ascii=False,indent=2),file_name='jobprep_report.json',mime='application/json')
    st.caption('完整申請紀錄含個人資料，請自行保管，不要上傳公開 GitHub。')
    with st.expander('查看 AI 角色 Prompt（報告用）'):
        for name,p in PROMPTS.items(): st.markdown('**'+name+'**'); st.code(p,language=None)

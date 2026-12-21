"""Session-only multi-application state. No personal data is stored on disk."""
from copy import deepcopy
from uuid import uuid4
from datetime import datetime, timezone
from profile_resume import is_structured, sync_resume, snapshot, header_for, insert_experience, normalize_layout

STAGES = ['個人資料庫','職缺分析','履歷修改','模擬面試','成果報告']
STATUSES = ['準備中','已投遞','收到面試邀約','已錄取','未錄取','暫停']

def new_db():
    return {'original_resume':'','confirmed_updates':[],'work_experiences':[],'resume_apply_history':[], 'resume_layout':None, 'profile_history':[]}

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def new_application(company='', title=''):
    return dict(id=uuid4().hex,company=company,title=title,status='準備中',jd='',analysis='',advice='',history=[],final_resume='',questions=[],answers=[],index=0,summary='',needs_revision=False,profile_version=-1,updated_at=now())

def answered_count(a):
    return len({x['index'] for x in a['answers'] if 0 <= x['index'] < 5})

def completion(db,a):
    return [bool(db['original_resume']),bool(a['analysis'] and a['advice']),bool(a['final_resume'] and not a['needs_revision']),bool(a['questions'] and a['index']>=5 and answered_count(a)==5),bool(a['summary'] and a['final_resume'] and a['index']>=5 and answered_count(a)==5)]

def next_stage(db,a):
    return next((i for i,v in enumerate(completion(db,a)) if not v),4)

def invalidate_final(a):
    a.update(final_resume='',questions=[],answers=[],index=0,summary='')

def text(value):
    if not isinstance(value,str): raise ValueError('文字格式錯誤')
    return value

def fact_time():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def normalize_experience(d):
    if not isinstance(d,dict): raise ValueError('工作經歷格式錯誤')
    out={k:text(d.get(k,'')).strip() for k in ('company','title','period','details','replaces','id','updated_at')}
    if not all(out[k] for k in ('company','title','details')): raise ValueError('請填寫公司、職稱及工作內容。')
    if not out['id']: raise ValueError('工作經歷缺少識別碼')
    if 'header' in d:
        out['header']=text(d['header'])
        # Imported structured layout must keep verbatim bullet whitespace.
        out['details']=text(d['details'])
    return out


def save_experience(db, company, title, period, details, replaces='', experience_id=None):
    records=db.setdefault('work_experiences',[])
    entry=normalize_experience(dict(company=company,title=title,period=period,details=details,replaces=replaces,id=experience_id or uuid4().hex,updated_at=fact_time()))
    if experience_id is None:
        if any((x['company'].casefold(),x['title'].casefold(),x['period'].casefold())==(entry['company'].casefold(),entry['title'].casefold(),entry['period'].casefold()) for x in records):
            raise ValueError('已有相同公司、職稱及期間的紀錄，請編輯現有經歷。')
        if is_structured(db):
            snapshot(db,'新增工作經歷'); entry['header']=header_for(entry); entry['replaces']=''; insert_experience(db,entry)
        records.append(entry)
    else:
        idx=next((i for i,x in enumerate(records) if x['id']==experience_id),None)
        if idx is None: raise ValueError('找不到要修改的經歷。')
        if any(x['id']!=experience_id and (x['company'].casefold(),x['title'].casefold(),x['period'].casefold())==(entry['company'].casefold(),entry['title'].casefold(),entry['period'].casefold()) for x in records):
            raise ValueError('與另一筆工作經歷重複。')
        if is_structured(db):
            snapshot(db,'編輯工作經歷')
            entry['header']=records[idx]['header'] if all(entry[k]==records[idx][k] for k in ('company','title','period')) else header_for(entry)
            entry['replaces']=''
        records[idx]=entry
    sync_resume(db)
    return entry


def remove_experience(db, experience_id):
    records=db.get('work_experiences',[])
    idx=next((i for i,x in enumerate(records) if x['id']==experience_id),None)
    if idx is None: raise ValueError('找不到要移除的經歷。')
    if is_structured(db):
        snapshot(db,'移除工作經歷')
        db['resume_layout']=[p for p in db['resume_layout'] if not(p['kind']=='experience' and p['id']==experience_id)]
        db['confirmed_updates']=[f for f in db['confirmed_updates'] if f.get('experience_id')!=experience_id]
    removed=records.pop(idx); sync_resume(db); return removed


def resume_target(db, target_id):
    if target_id == 'original':
        if is_structured(db): raise ValueError('請選擇對應工作經歷，完整履歷會同步更新。')
        return db['original_resume']
    entry=next((x for x in db['work_experiences'] if x['id']==target_id),None)
    if entry is None: raise ValueError('找不到要更新的工作經歷。')
    return entry['details']


def preview_resume_patch(current, before, after, source, target_id='original'):
    # Only a unique, complete line block may be replaced. Never infer a missing match.
    if not all(isinstance(x,str) and x.strip() for x in (current,before,after,source)):
        raise ValueError('請提供非空白的原段落與新版文字。')
    if before == after: raise ValueError('修改前後相同。')
    if current.count(before)!=1: raise ValueError('原段落必須完整對應且只能出現一次。')
    start=current.index(before); end=start+len(before)
    if (start and current[start-1]!='\n') or (end<len(current) and current[end]!='\n'):
        raise ValueError('請選擇完整行或段落，不要替換半句文字。')
    if target_id=='original' and current.strip()==before.strip():
        raise ValueError('不能將局部履歷建議套用為整份個人履歷。')
    if after not in source: raise ValueError('新版文字必須直接取自已確認的職缺履歷。')
    n=source.index(after); e=n+len(after)
    if (n and source[n-1]!='\n') or (e<len(source) and source[e]!='\n'):
        raise ValueError('新版文字必須是已確認履歷中的完整行。')
    return current[:start]+after+current[end:]


def apply_resume_patch(db, target_id, before, after, application, expected_target, expected_source):
    source=application.get('final_resume','')
    if not source or source!=expected_source: raise ValueError('職缺履歷已變更，請重新預覽。')
    current=resume_target(db,target_id)
    if current!=expected_target: raise ValueError('個人履歷已變更，請重新預覽。')
    updated=preview_resume_patch(current,before,after,source,target_id)
    if is_structured(db): snapshot(db,'套用職缺履歷')
    label='共用履歷文字'
    if target_id=='original': db['original_resume']=updated
    else:
        entry=next(x for x in db['work_experiences'] if x['id']==target_id)
        label=entry['company']+' · '+entry['title']
        entry['details']=updated; entry['updated_at']=fact_time()
    record={'target':target_id,'label':label,'company':application.get('company',''),
            'title':application.get('title',''),'version':str(len(application.get('history',[]))),
            'before':before,'after':after,'previous_target':current,'updated_at':fact_time()}
    db.setdefault('resume_apply_history',[]).append(record)
    sync_resume(db)
    return record


def mark_profile_changed(apps, version):
    for job in apps:
        if job['history'] and not job['final_resume']:
            job['needs_revision']=True
    return version+1


def normalize_profile(d):
    if not isinstance(d,dict): raise ValueError('資料格式錯誤')
    resume=text(d['original_resume']); updates=d['confirmed_updates']
    if not isinstance(updates,list): raise ValueError('補充資料格式錯誤')
    out=[]
    for x in updates:
        if isinstance(x,str): out.append({'fact':x,'evidence':'使用者匯入的確認資料'})
        elif isinstance(x,dict):
            fact={'fact':text(x['fact']),'evidence':text(x['evidence'])}
            if 'updated_at' in x: fact['updated_at']=text(x['updated_at'])
            if 'experience_id' in x: fact['experience_id']=text(x['experience_id'])
            out.append(fact)
        else: raise ValueError('補充資料格式錯誤')
    raw=d.get('work_experiences',[])
    if not isinstance(raw,list): raise ValueError('工作經歷格式錯誤')
    experiences=[normalize_experience(x) for x in raw]
    if len({x['id'] for x in experiences})!=len(experiences): raise ValueError('工作經歷識別碼重複')
    history=d.get('resume_apply_history',[])
    if not isinstance(history,list): raise ValueError('履歷套用紀錄格式錯誤')
    fields=('target','label','company','title','version','before','after','previous_target','updated_at')
    clean_history=[]
    for record in history:
        if not isinstance(record,dict): raise ValueError('履歷套用紀錄格式錯誤')
        clean_history.append({k:text(record[k]) for k in fields})
    result={'original_resume':resume,'confirmed_updates':out,'work_experiences':experiences,'resume_apply_history':clean_history}
    result['resume_layout']=normalize_layout(result,d.get('resume_layout'))
    h=d.get('profile_history',[])
    if not isinstance(h,list) or not all(isinstance(x,dict) and all(isinstance(x.get(k),str) for k in ('updated_at','reason','resume')) for x in h): raise ValueError('履歷歷史格式錯誤')
    result['profile_history']=deepcopy(h)
    sync_resume(result)
    return result

def normalize_application(d):
    if not isinstance(d,dict): raise ValueError('職缺格式錯誤')
    a=new_application()
    for k in ['company','title','jd','analysis','advice','final_resume','summary','updated_at']:
        if k in d: a[k]=text(d[k])
    a['status']=d.get('status','準備中')
    if a['status'] not in STATUSES: raise ValueError('狀態格式錯誤')
    if not isinstance(d.get('history',[]),list): raise ValueError('履歷版本格式錯誤')
    for v in d.get('history',[]):
        r=v['review']; status=r['status']
        if status not in ['PASS','REVISE']: raise ValueError('審查格式錯誤')
        a['history'].append({'request':text(v['request']),'draft':text(v['draft']),'review':{'status':status,'feedback':text(r['feedback'])}})
    if not isinstance(d.get('questions',[]),list) or not isinstance(d.get('answers',[]),list): raise ValueError('面試格式錯誤')
    a['questions']=[{'category':text(q['category']),'question':text(q['question'])} for q in d.get('questions',[])]
    if len(a['questions']) not in (0,5): raise ValueError('題庫格式錯誤')
    for x in d.get('answers',[]):
        i=x['index']; q=x['question']
        if type(i) is not int or not 0<=i<len(a['questions']): raise ValueError('面試索引錯誤')
        a['answers'].append({'index':i,'question':{'category':text(q['category']),'question':text(q['question'])},'answer':text(x['answer']),'feedback':text(x['feedback'])})
    i=d.get('index',0)
    if type(i) is not int or not 0<=i<=len(a['questions']): raise ValueError('進度格式錯誤')
    a['index']=i
    a['needs_revision']=bool(d.get('needs_revision',False))
    pv=d.get('profile_version',-1)
    a['profile_version']=pv if type(pv) is int else -1
    # New unique ID on import; prevents collisions and stale widget state.
    return a

def export_workspace(db,apps,profile_version):
    return deepcopy({'schema_version':6,'profile':db,'applications':apps,'profile_version':profile_version})

def import_workspace(d):
    if 'profile' not in d:
        # Legacy profile-only backups; never silently discard an old application collection.
        if d.get('applications'): raise ValueError('舊 Colab 申請紀錄格式不同，請匯入純個人資料備份。')
        return normalize_profile(d),[],0
    db=normalize_profile(d['profile'])
    raw=d.get('applications',[d['application']] if 'application' in d else [])
    if not isinstance(raw,list): raise ValueError('申請格式錯誤')
    apps=[normalize_application(a) for a in raw]
    version=d.get('profile_version',0)
    if type(version) is not int or version<0: raise ValueError('版本格式錯誤')
    return db,apps,version


def restore_profile_version(db, index):
    history=db.get('profile_history',[])
    if type(index) is not int or not 0<=index<len(history): raise ValueError('找不到歷史版本。')
    previous=history[index]
    # Validate the entire restored profile before altering current state.
    restored=normalize_profile({'original_resume':previous['resume'],'confirmed_updates':previous['confirmed_updates'],
        'work_experiences':previous['experiences'],'resume_layout':previous['layout'],
        'resume_apply_history':db['resume_apply_history']})
    snapshot(db,'還原歷史版本前')
    for k in ('original_resume','confirmed_updates','work_experiences','resume_layout'):
        db[k]=restored[k]
    sync_resume(db)

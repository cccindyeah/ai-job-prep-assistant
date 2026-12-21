"""Session-only multi-application state. No personal data is stored on disk."""
from copy import deepcopy
from uuid import uuid4
from datetime import datetime, timezone

STAGES = ['個人資料庫','職缺分析','履歷修改','模擬面試','成果報告']
STATUSES = ['準備中','已投遞','收到面試邀約','已錄取','未錄取','暫停']

def new_db():
    return {'original_resume':'','confirmed_updates':[]}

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

def normalize_profile(d):
    if not isinstance(d,dict): raise ValueError('資料格式錯誤')
    resume=text(d['original_resume']); updates=d['confirmed_updates']
    if not isinstance(updates,list): raise ValueError('補充資料格式錯誤')
    out=[]
    for x in updates:
        if isinstance(x,str): out.append({'fact':x,'evidence':'使用者匯入的確認資料'})
        elif isinstance(x,dict): out.append({'fact':text(x['fact']),'evidence':text(x['evidence'])})
        else: raise ValueError('補充資料格式錯誤')
    return {'original_resume':resume,'confirmed_updates':out}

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
    return deepcopy({'schema_version':2,'profile':db,'applications':apps,'profile_version':profile_version})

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

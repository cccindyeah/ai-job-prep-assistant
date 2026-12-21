"""Lossless, user-confirmed resume extraction and canonical section rendering."""
from copy import deepcopy
from uuid import uuid4
from datetime import datetime, timezone

def stamp(): return datetime.now(timezone.utc).isoformat(timespec='microseconds')

def is_structured(db): return db.get('resume_layout') is not None

def validate_extraction(source, proposal):
    if not isinstance(proposal,dict) or not isinstance(proposal.get('experiences'),list) or not isinstance(proposal.get('sections',[]),list):
        raise ValueError('解析格式錯誤。')
    spans=[]
    def locate(block):
        if not isinstance(block,str) or not block.strip() or source.count(block)!=1:
            raise ValueError('解析段落須逐字對應原履歷，且只出現一次。')
        start=source.index(block); end=start+len(block)
        if (start and source[start-1]!='\n') or (end<len(source) and source[end]!='\n'):
            raise ValueError('解析段落須為完整行。')
        return start,end
    for e in proposal['experiences']:
        if not isinstance(e,dict): raise ValueError('經歷格式錯誤。')
        vals={k:e.get(k,'') for k in ('company','title','period','block','details')}
        if not all(isinstance(x,str) for x in vals.values()) or not all(vals[k].strip() for k in ('company','title','block','details')):
            raise ValueError('工作經歷缺少必要文字。')
        block=vals['block']; details=vals['details']
        if not block.endswith('\n'+details): raise ValueError('工作內容必須是原段落末尾的完整行。')
        header=block[:-len(details)]
        if any(v not in header for v in (vals['company'],vals['title'],vals['period']) if v): raise ValueError('公司、職稱或日期未逐字出現在原段落標頭。')
        start,end=locate(block)
        record={k:vals[k] for k in ('company','title','period','details')}
        record.update(id=uuid4().hex,replaces='',updated_at=stamp(),header=header)
        spans.append((start,end,{'kind':'experience','id':record['id']},record))
    for section in proposal.get('sections',[]):
        if not isinstance(section,dict) or not isinstance(section.get('label'),str) or not section['label'].strip(): raise ValueError('履歷區塊格式錯誤。')
        start,end=locate(section.get('block'))
        spans.append((start,end,{'kind':'text','id':uuid4().hex,'label':section['label'][:80],'text':section['block']},None))
    spans.sort(key=lambda x:x[0]); layout=[]; experiences=[]; pos=0
    def gap(value):
        if value: layout.append({'kind':'text','id':uuid4().hex,'label':'其他原文' if value.strip() else '分隔空白','text':value})
    for start,end,item,record in spans:
        if start<pos: raise ValueError('解析段落重疊，請重試。')
        gap(source[pos:start]);layout.append(item);pos=end
        if record: experiences.append(record)
    gap(source[pos:])
    # Preserve every character, including sections the model did not classify.
    return {'layout':layout,'experiences':experiences}

def render_resume(db):
    if not is_structured(db): return db['original_resume']
    by_id={e['id']:e for e in db['work_experiences']}
    out=[]
    for part in db['resume_layout']:
        if part['kind']=='text': out.append(part['text'])
        else:
            e=by_id[part['id']]
            out.append(e['header']+e['details'])
    return ''.join(out)

def sync_resume(db):
    if is_structured(db): db['original_resume']=render_resume(db)

def snapshot(db, reason):
    # Nonrecursive snapshots of the canonical profile, not application data.
    db.setdefault('profile_history',[]).append({'updated_at':stamp(),'reason':reason,'resume':render_resume(db),
        'layout':deepcopy(db.get('resume_layout')),'experiences':deepcopy(db['work_experiences']),
        'confirmed_updates':deepcopy(db.get('confirmed_updates',[]))})

def header_for(e):
    return '\n'.join(x for x in (e['company'],e['title'],e['period']) if x)+'\n'

def insert_experience(db,e):
    layout=db['resume_layout']; idx=next((i for i in range(len(layout)-1,-1,-1) if layout[i]['kind']=='experience'),None)
    def raw(t): return {'kind':'text','id':uuid4().hex,'label':'分隔空白','text':t}
    entry={'kind':'experience','id':e['id']}
    if idx is None: layout.extend([raw('\n\nWORK EXPERIENCE\n'),entry])
    else: layout[idx+1:idx+1]=[raw('\n\n'),entry]

def activate_profile(db, source, proposal, mappings):
    if source != db['original_resume'] or is_structured(db): raise ValueError('個人履歷已變更，請重新解析。')
    parsed=validate_extraction(source,proposal)
    # UI uses indices, not transient generated IDs.
    old=db['work_experiences']; new=parsed['experiences']; layout=parsed['layout']
    if set(mappings)!= {e['id'] for e in old}: raise ValueError('請確認每筆舊經歷的合併方式。')
    used=set(); additions=[]
    for e in old:
        target=mappings[e['id']]
        if target=='append': additions.append(deepcopy(e)); continue
        if type(target) is not int or not 0<=target<len(new) or target in used: raise ValueError('每筆解析經歷只能對應一筆舊紀錄。')
        used.add(target); parsed_entry=new[target]; entry=deepcopy(e)
        entry['header']=parsed_entry['header'] if all(entry[k]==parsed_entry[k] for k in ('company','title','period')) else header_for(entry)
        entry['replaces']=''; new[target]=entry
        for part in layout:
            if part['kind']=='experience' and part['id']==parsed_entry['id']: part['id']=entry['id']
    combined=new+additions
    keys=[tuple(e[k].strip().casefold() for k in ('company','title','period')) for e in combined]
    if len(set(keys))!=len(keys): raise ValueError('存在重複經歷，請將舊紀錄對應到正確的解析項目。')
    snapshot(db,'啟用結構化履歷前')
    db['resume_layout']=layout;db['work_experiences']=combined
    for e in additions:
        e['header']=header_for(e);e['replaces']='';insert_experience(db,e)
    sync_resume(db)

def edit_section(db, section_id, content):
    part=next((x for x in db['resume_layout'] if x['kind']=='text' and x['id']==section_id),None)
    if part is None or not isinstance(content,str): raise ValueError('找不到履歷區塊。')
    if part['text']!=content:
        snapshot(db,'編輯履歷區塊');part['text']=content;sync_resume(db)

def normalize_layout(db, raw):
    if raw is None: return None
    if not isinstance(raw,list): raise ValueError('履歷結構格式錯誤。')
    layout=[]; ids=set(); experience_ids=[]
    for p in raw:
        if not isinstance(p,dict) or p.get('kind') not in ('text','experience') or not isinstance(p.get('id'),str) or not p['id'] or p['id'] in ids: raise ValueError('履歷結構格式錯誤。')
        ids.add(p['id']); kind=p['kind']
        if kind=='text':
            if not isinstance(p.get('text'),str) or not isinstance(p.get('label'),str): raise ValueError('履歷區塊格式錯誤。')
            layout.append({k:p[k] for k in ('kind','id','label','text')})
        else:
            experience_ids.append(p['id']);layout.append({k:p[k] for k in ('kind','id')})
    if set(experience_ids)!={e['id'] for e in db['work_experiences']} or any('header' not in e for e in db['work_experiences']): raise ValueError('履歷與工作經歷對應錯誤。')
    return layout

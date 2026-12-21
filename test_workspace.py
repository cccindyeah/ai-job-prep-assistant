import unittest
from workspace import *

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.db={**new_db(),'original_resume':'Demo resume'}
        self.a=new_application('A','Sales')
        self.b=new_application('B','Analyst')
    def test_job_isolation(self):
        self.a['jd']='Sales JD';self.a['history'].append({'request':'','draft':'Sales bullet','review':{'status':'PASS','feedback':'OK'}})
        self.assertEqual(self.b['jd'],'');self.assertEqual(self.b['history'],[])
        self.assertNotEqual(self.a['id'],self.b['id'])
    def test_stage_gates(self):
        self.assertEqual(next_stage(new_db(),self.a),0)
        self.assertEqual(next_stage(self.db,self.a),1)
        self.a.update(analysis='analysis',advice='advice')
        self.assertEqual(next_stage(self.db,self.a),2)
        self.a['final_resume']='draft'
        self.assertEqual(next_stage(self.db,self.a),3)
        self.a['questions']=[{'category':'q','question':str(i)} for i in range(5)]
        self.a['answers']=[{'index':i} for i in range(5)]
        self.a['index']=5
        self.assertEqual(next_stage(self.db,self.a),4)
        self.a['summary']='report'
        self.assertTrue(all(completion(self.db,self.a)))
    def test_no_false_interview_completion(self):
        self.a.update(analysis='a',advice='b',final_resume='c',index=5,questions=[{}]*5,answers=[{'index':0}]*5,summary='report')
        self.assertEqual(answered_count(self.a),1)
        self.assertEqual(next_stage(self.db,self.a),3)
        self.assertFalse(completion(self.db,self.a)[4])
    def test_backup_round_trip(self):
        self.a.update(jd='JD',analysis='analysis',advice='advice')
        self.a['history'].append({'request':'shorter','draft':'text','review':{'status':'PASS','feedback':'ok'}})
        self.db['confirmed_updates']=[{'fact':'fact','evidence':'evidence'}]
        payload=export_workspace(self.db,[self.a,self.b],2)
        db,apps,v=import_workspace(payload)
        self.assertEqual(db,self.db);self.assertEqual(v,2)
        self.assertEqual(apps[0]['history'],self.a['history']);self.assertEqual(apps[1]['company'],'B')
        self.assertNotEqual(apps[0]['id'],self.a['id'])
        apps[0]['history'].clear();self.assertTrue(self.a['history'])
    def test_legacy_profile_and_report(self):
        db,apps,v=import_workspace({'original_resume':'old','confirmed_updates':['fact']})
        self.assertEqual(db['confirmed_updates'][0]['fact'],'fact');self.assertEqual(apps,[])
        _,apps,_=import_workspace({'profile':self.db,'application':self.a})
        self.assertEqual(len(apps),1)
    def test_invalid_backup(self):
        with self.assertRaises(ValueError):import_workspace({'profile':self.db,'applications':[{'index':8}]})
    def test_reopen_keeps_other_jobs_and_history(self):
        self.a['history']=[{'draft':'old'}];self.a['final_resume']='old';self.a['summary']='old report';self.b['final_resume']='other'
        invalidate_final(self.a)
        self.assertEqual(self.a['history'],[{'draft':'old'}]);self.assertEqual(self.a['summary'],'');self.assertEqual(self.b['final_resume'],'other')

    def test_add_edit_remove_work_experience(self):
        x=save_experience(self.db,'Demo Company','Analyst','2026/06 – 至今','Fund monitoring')
        self.assertEqual(len(self.db['work_experiences']),1)
        y=save_experience(self.db,'Demo Company','Analyst','2026/06 – 2026/12','Fund monitoring and comparison','Original Analyst entry',x['id'])
        self.assertEqual(y['id'],x['id'])
        self.assertEqual(self.db['work_experiences'][0]['details'],'Fund monitoring and comparison')
        self.assertEqual(len(self.db['work_experiences']),1)
        remove_experience(self.db,x['id'])
        self.assertEqual(self.db['work_experiences'],[])
        self.assertEqual(self.db['original_resume'],'Demo resume')
    def test_invalid_and_duplicate_experience(self):
        with self.assertRaises(ValueError):save_experience(self.db,'','Analyst','','work')
        save_experience(self.db,'Demo','Analyst','','work')
        with self.assertRaises(ValueError):save_experience(self.db,'demo','analyst','','another')
        with self.assertRaises(ValueError):save_experience(self.db,'Demo','Other','','work',experience_id='unknown')
        self.assertEqual(len(self.db['work_experiences']),1)
    def test_work_experience_backup(self):
        save_experience(self.db,'Demo','Analyst','2026','Work','Original entry')
        self.db['confirmed_updates']=[{'fact':'fact','evidence':'evidence','updated_at':fact_time()}]
        payload=export_workspace(self.db,[self.a,self.b],4)
        db,apps,v=import_workspace(payload)
        self.assertEqual(db,self.db);self.assertEqual(v,4)
        self.assertEqual(len(apps),2)
        db['work_experiences'].clear();self.assertEqual(len(self.db['work_experiences']),1)
    def test_legacy_backups_without_experience(self):
        old={'original_resume':'old','confirmed_updates':[]}
        db,apps,v=import_workspace({'schema_version':2,'profile':old,'applications':[self.a]})
        self.assertEqual(db['work_experiences'],[]);self.assertEqual(db['original_resume'],'old');self.assertEqual(len(apps),1)
    def test_invalid_experience_backup(self):
        with self.assertRaises(ValueError):import_workspace({'original_resume':'old','confirmed_updates':[],'work_experiences':[{}]})
    def test_profile_updates_preserve_confirmed_versions(self):
        self.a.update(history=[{'draft':'old'}],final_resume='old',questions=[{}]*5,summary='old summary')
        self.b['history']=[{'draft':'pending'}]
        save_experience(self.db,'Demo','Analyst','','New work')
        self.assertEqual(mark_profile_changed([self.a,self.b],2),3)
        self.assertFalse(self.a['needs_revision']);self.assertEqual(self.a['final_resume'],'old');self.assertEqual(self.a['summary'],'old summary')
        self.assertTrue(self.b['needs_revision']);self.assertEqual(self.b['history'],[{'draft':'pending'}])

    def test_apply_preserves_other_resume_sections_and_jobs(self):
        self.db['original_resume']='EDUCATION\nNCCU\nCompany A\n- Old bullet\nCompany B\n- Keep this'
        self.a['final_resume']='Company A\n- Improved bullet\n說明：調整用字'
        self.b['final_resume']='Other approved resume'
        self.b['summary']='Other report'
        old=self.db['original_resume']; src=self.a['final_resume']
        record=apply_resume_patch(self.db,'original','- Old bullet','- Improved bullet',self.a,old,src)
        self.assertEqual(self.db['original_resume'],old.replace('- Old bullet','- Improved bullet'))
        self.assertEqual(record['previous_target'],old)
        self.assertEqual(self.a['final_resume'],src)
        self.assertEqual(self.b['final_resume'],'Other approved resume')
        self.assertEqual(self.b['summary'],'Other report')
        db,_,_=import_workspace(export_workspace(self.db,[self.a,self.b],1))
        self.assertEqual(db,self.db)

    def test_apply_card_does_not_modify_original(self):
        entry=save_experience(self.db,'A','Analyst','','Old details')
        self.a['final_resume']='- Improved details'
        apply_resume_patch(self.db,entry['id'],'Old details','- Improved details',self.a,'Old details',self.a['final_resume'])
        self.assertEqual(self.db['original_resume'],'Demo resume')
        self.assertEqual(entry['details'],'- Improved details')
        self.assertEqual(len(self.db['resume_apply_history']),1)

    def test_apply_rejects_whole_resume_ambiguous_and_invented_text(self):
        cases=[('Original','Original','New','New'),('A\nOld\nOld','Old','New','New'),('A\nOld','Old','New','Different'),('A\nOld text','Old','New','New'),('A\nOld','Old','New','New content')]
        for current,before,after,source in cases:
            with self.subTest(current=current,source=source):
                with self.assertRaises(ValueError):preview_resume_patch(current,before,after,source)

    def test_apply_rejects_stale_or_unconfirmed_source(self):
        self.db['original_resume']='Education\nOld'
        with self.assertRaises(ValueError):apply_resume_patch(self.db,'original','Old','New',self.a,self.db['original_resume'],'New')
        self.a['final_resume']='New'
        with self.assertRaises(ValueError):apply_resume_patch(self.db,'original','Old','New',self.a,'Earlier resume','New')
        with self.assertRaises(ValueError):apply_resume_patch(self.db,'original','Old','New',self.a,self.db['original_resume'],'Different')
        self.assertEqual(self.db['resume_apply_history'],[])
        self.assertEqual(self.db['original_resume'],'Education\nOld')

if __name__=='__main__':unittest.main()

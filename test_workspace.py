import unittest
from workspace import *

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.db={'original_resume':'Demo resume','confirmed_updates':[]}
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

if __name__=='__main__':unittest.main()

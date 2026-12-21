import unittest
from copy import deepcopy
from workspace import *
from profile_resume import *
from agents import Agents

SOURCE='EDUCATION\nUniversity\n\nEXPERIENCE\nFirm A\nAnalyst | 2025\n- Old work\n- Keep detail\n\nFirm B\nIntern | 2024\n- Other work\n\nSKILLS\nExcel\n\nUnclassified information'
PROPOSAL={'experiences':[{'company':'Firm A','title':'Analyst','period':'2025','block':'Firm A\nAnalyst | 2025\n- Old work\n- Keep detail','details':'- Old work\n- Keep detail'},{'company':'Firm B','title':'Intern','period':'2024','block':'Firm B\nIntern | 2024\n- Other work','details':'- Other work'}],'sections':[{'label':'學歷','block':'EDUCATION\nUniversity'},{'label':'技能','block':'SKILLS\nExcel'}]}
class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.db=new_db();self.db['original_resume']=SOURCE
    def activate(self): activate_profile(self.db,SOURCE,deepcopy(PROPOSAL),{})
    def test_lossless(self):
        self.activate();self.assertEqual(render_resume(self.db),SOURCE);self.assertEqual(self.db['original_resume'],SOURCE);self.assertEqual(len(self.db['work_experiences']),2)
    def test_edit_sync(self):
        self.activate();e=self.db['work_experiences'][0];save_experience(self.db,e['company'],e['title'],e['period'],'- Updated\n- Keep detail',experience_id=e['id']);self.assertEqual(self.db['original_resume'],SOURCE.replace('- Old work','- Updated'));self.assertEqual(self.db['profile_history'][-1]['resume'],SOURCE)
    def test_add_remove_sync(self):
        self.activate();e=save_experience(self.db,'Firm C','Associate','2026','- New job');self.assertIn('Firm C\nAssociate\n2026\n- New job',render_resume(self.db));self.assertIn('SKILLS\nExcel',render_resume(self.db));remove_experience(self.db,e['id']);self.assertNotIn('Firm C',render_resume(self.db));self.assertIn('Firm B',render_resume(self.db))
    def test_remove_parsed(self):
        self.activate();e=self.db['work_experiences'][0];self.db['confirmed_updates']=[{'fact':'old','evidence':'old','experience_id':e['id']},{'fact':'other','evidence':'other'}];remove_experience(self.db,e['id']);self.assertNotIn('Firm A',render_resume(self.db));self.assertEqual(len(self.db['confirmed_updates']),1)
    def test_apply_sync(self):
        self.activate();e=self.db['work_experiences'][0];a=new_application('Target','Role');a['final_resume']='Firm A\n- New wording';b=new_application('Other','Role');b['final_resume']='Keep';b['summary']='Keep report';apply_resume_patch(self.db,e['id'],'- Old work','- New wording',a,e['details'],a['final_resume']);self.assertEqual(self.db['original_resume'],SOURCE.replace('- Old work','- New wording'));self.assertEqual(b['final_resume'],'Keep');self.assertEqual(b['summary'],'Keep report')
    def test_block_raw_patch(self):
        self.activate();self.assertRaises(ValueError,resume_target,self.db,'original')
    def test_section_sync(self):
        self.activate();p=next(p for p in self.db['resume_layout'] if p.get('label')=='技能');edit_section(self.db,p['id'],'SKILLS\nExcel, Python');self.assertEqual(self.db['original_resume'],SOURCE.replace('SKILLS\nExcel','SKILLS\nExcel, Python'))
    def test_round_trip(self):
        self.activate();backup=export_workspace(self.db,[new_application('A','B')],4);db,apps,v=import_workspace(backup);self.assertEqual(db,self.db);self.assertEqual(v,4);self.assertEqual(len(apps),1)
    def test_reject_hallucination_and_overlap(self):
        for change in ('invented','overlap','details'):
            p=deepcopy(PROPOSAL)
            if change=='invented':p['experiences'][0]['company']='Made up'
            elif change=='overlap':p['sections'].append({'label':'x','block':p['experiences'][0]['block']})
            else:p['experiences'][0]['details']='- Not in original'
            with self.subTest(change=change): self.assertRaises(ValueError,activate_profile,self.db,SOURCE,p,{})
        self.assertEqual(self.db['original_resume'],SOURCE);self.assertFalse(is_structured(self.db))
    def test_legacy_merge(self):
        old=save_experience(self.db,'Firm A','Analyst','2025','- Confirmed correction','Firm A')
        activate_profile(self.db,SOURCE,PROPOSAL,{old['id']:0});self.assertEqual(len(self.db['work_experiences']),2);self.assertIn('- Confirmed correction',render_resume(self.db));self.assertNotIn('- Old work',render_resume(self.db))
    def test_legacy_mapping_required_and_atomic(self):
        e=save_experience(self.db,'Firm A','Analyst','2025','- Corrected');before=deepcopy(self.db)
        self.assertRaises(ValueError,activate_profile,self.db,SOURCE,PROPOSAL,{})
        self.assertRaises(ValueError,activate_profile,self.db,SOURCE,PROPOSAL,{e['id']:'append'})
        self.assertEqual(self.db,before)
    def test_legacy_extra(self):
        e=save_experience(self.db,'New Firm','New Role','2026','- New');activate_profile(self.db,SOURCE,PROPOSAL,{e['id']:'append'});self.assertEqual(len(self.db['work_experiences']),3);self.assertIn('New Firm',render_resume(self.db))
    def test_restore_history(self):
        self.activate();e=self.db['work_experiences'][0];save_experience(self.db,e['company'],e['title'],e['period'],'- Modified',experience_id=e['id']);a=new_application('A','Role');a['final_resume']='Keep';restore_profile_version(self.db,1);self.assertEqual(render_resume(self.db),SOURCE);self.assertTrue(is_structured(self.db));self.assertEqual(a['final_resume'],'Keep');self.assertIn('- Modified',self.db['profile_history'][-1]['resume'])
    def test_stale(self):
        self.assertRaises(ValueError,activate_profile,self.db,'Older',PROPOSAL,{})
    def test_history_excluded_from_llm(self):
        self.activate();captured={}
        class Models:
            def generate_content(self,**kwargs):
                captured.update(kwargs);return type('Response',(),{'text':'ok'})()
        client=type('Client',(),{'models':Models()})();Agents(client,'test').call('analyst',{'profile':self.db});self.assertNotIn('profile_history',captured['contents']);self.assertNotIn('resume_layout',captured['contents']);self.assertIn('Firm A',captured['contents'])
if __name__=='__main__':unittest.main()

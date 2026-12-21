import unittest
from types import SimpleNamespace
from agents import Agents
class Tests(unittest.TestCase):
    def fake(self,text):
        return Agents(SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw:SimpleNamespace(text=text))), 'fake')
    def test_fact_evidence(self):
        ai=self.fake('[{"fact":"曾整理基金資料","evidence":"整理基金資料"},{"fact":"增加收入20%","evidence":"20%"}]')
        self.assertEqual(len(ai.extract({},'我整理基金資料')),1)
    def test_preference(self): self.assertEqual(self.fake('[]').extract({},'更精簡'),[])
    def test_review(self): self.assertEqual(self.fake('{"status":"REVISE","feedback":"缺乏數據依據"}').review({},'jd','draft')['status'],'REVISE')
    def test_review_invalid(self):
        with self.assertRaises(ValueError): self.fake('{"status":"OK"}').review({},'jd','draft')
    def test_questions_invalid(self):
        with self.assertRaises(ValueError): self.fake('[]').questions({})
if __name__=='__main__': unittest.main()

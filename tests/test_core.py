import contextlib, tempfile, unittest, json, os
from opendiscovery import core as s
class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=self.tmp.name+"/test.sqlite";s.init(self.path);self.c=s.db(self.path)
        self.a=self.user("Researcher");self.b=self.user("Verifier One");self.d=self.user("Verifier Two");self.editor=self.user("Editor","editor")
        with s.tx(self.c):
            self.p=s.paper(self.c,{"title":"Synthetic study fixture","doi":"10.1234/example","open_access":True})
            self.t=s.task(self.c,{"kind":"audit","title":"Synthetic audit","brief":"Verify arithmetic","paper_ids":[self.p]})
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def user(self,n,role="contributor"):
        d=s.register(self.c,{"name":n,"public":n=="Researcher"},role);return s.auth(self.c,d["token"])
    def ev(self):return [{"url":"https://doi.org/10.1234/example","locator":"Synthetic Figure 2","observation":"Fixture, not real published research."}]
    def verification(self):
        return {"protocol_version":1,"evidence_checks":[{"index":0,"access":"primary_data","source_version":"Synthetic fixture version one","locator_check":"Synthetic fixture locator checked","reopened":True}],"counterevidence":"Synthetic fixture no real search","alternative_explanations":"Synthetic data only for testing","novelty_search":"No actual search; synthetic test","correction_search":"No actual search; synthetic test","calculation_reproduction":"Synthetic fixture arithmetic checked","remaining_uncertainty":"Synthetic fixture not real evidence","disposition":"supported"}
    def proposal(self):
        return {"provider":"A","model":"test-a","title":"Synthetic inconsistency","category":"numerical","claim":"In the synthetic fixture the reported total differs from its parts.","evidence":self.ev(),"self_verification":self.verification(),"search_log":"Synthetic fixture; no real search conducted.","limitations":"Not a real finding; integer arithmetic only.","calculation":{"parts":[2,3],"reported_total":6}}
    def candidate(self):
        a=s.claim(self.c,self.a,self.t)
        return s.submit(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"result":self.proposal()})["id"]
    def reviews(self,f):
        tasks=[r[0] for r in self.c.execute("SELECT id FROM tasks WHERE finding_id=?",(f,))]
        for u,t,p in zip([self.b,self.d],tasks,["B","C"]):
            a=s.claim(self.c,u,t)
            self.assertNotIn("author",a["packet"]["candidate"])
            s.submit(self.c,u,{"task_id":t,"lease":a["lease"],"result":{"provider":p,"model":"fixture","verdict":"support","rationale":"Synthetic fixture arithmetic independently recomputed.","evidence":self.ev(),"self_verification":self.verification()}})
        return tasks
    def test_end_to_end(self):
        f=self.candidate()
        self.assertEqual(s.public_stats(self.c)["published_findings"],0)
        with self.assertRaises(s.Error):s.decision(self.c,self.editor,{"id":f,"action":"publish","note":"Independent editorial analysis of fixture."})
        self.reviews(f)
        s.decision(self.c,self.editor,{"id":f,"action":"publish","note":"Independent editorial analysis of fixture."})
        x=s.finding_view(self.c,self.c.execute("SELECT * FROM findings WHERE id=?",(f,)).fetchone())
        self.assertEqual(x["calculation"]["difference"],-1)
        self.assertEqual(x["contributor"]["name"],"Researcher")
        self.assertEqual(x["reviews"][0]["contributor"]["name"],"Anonymous contributor")
        m=s.manuscript(self.c,self.editor,{"title":"Synthetic research draft","finding_ids":[f]})["id"]
        s.approve(self.c,self.a,{"id":m,"roles":["Investigation"],"contribution":"Verified fixture arithmetic and drafted interpretation.","approved":True})
        out=s.export_manuscript(self.c,self.editor,m);self.assertEqual(len(out["credit_statements"]),1);self.assertIn("DRAFT",out["markdown"])
        self.assertTrue(s.verify_chain(self.c))
        s.decision(self.c,self.editor,{"id":f,"action":"retract","note":"Synthetic demonstration of public retraction."})
        with self.assertRaises(s.Error):s.export_manuscript(self.c,self.editor,m)
    def test_graph_privacy_and_publication(self):
        a=s.claim(self.c,self.a,self.t);p=self.proposal()
        p["claims"]=[{"paper_id":self.p,"subject":"Example A","predicate":"is associated with","object":"Example B","context":"Synthetic fixture only","locator":"Figure 1"}]
        f=s.submit(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"result":p})["id"]
        self.assertEqual(s.graph(self.c)["claims"],[])
        self.reviews(f);s.decision(self.c,self.editor,{"id":f,"action":"publish","note":"Independent editorial analysis of fixture."})
        self.assertEqual(len(s.graph(self.c,"Example")["claims"]),1)
        s.decision(self.c,self.editor,{"id":f,"action":"retract","note":"Synthetic demonstration of public retraction."})
        self.assertEqual(s.graph(self.c)["claims"],[])
    def test_provider_gate(self):
        f=self.candidate();ts=[r[0] for r in self.c.execute("SELECT id FROM tasks WHERE finding_id=?",(f,))]
        for u,t in zip([self.b,self.d],ts):
            a=s.claim(self.c,u,t)
            s.submit(self.c,u,{"task_id":t,"lease":a["lease"],"result":{"provider":"A","model":"fixture","verdict":"support","rationale":"Synthetic fixture arithmetic independently recomputed.","evidence":self.ev(),"self_verification":self.verification()}})
        with self.assertRaises(s.Error):s.decision(self.c,self.editor,{"id":f,"action":"publish","note":"Independent editorial analysis of fixture."})
    def test_self_review_rejected(self):
        f=self.candidate();t=self.c.execute("SELECT id FROM tasks WHERE finding_id=?",(f,)).fetchone()[0]
        with self.assertRaises(s.Error):s.claim(self.c,self.a,t)
    def test_duplicate_reviewer(self):
        f=self.candidate();ts=[r[0] for r in self.c.execute("SELECT id FROM tasks WHERE finding_id=?",(f,))]
        a=s.claim(self.c,self.b,ts[0])
        with self.assertRaises(s.Error):s.claim(self.c,self.b,ts[1])
    def test_invalid_leases(self):
        a=s.claim(self.c,self.a,self.t)
        with self.assertRaises(s.Error):s.submit(self.c,self.b,{"task_id":self.t,"lease":a["lease"],"result":self.proposal()})
        with self.assertRaises(s.Error):s.submit(self.c,self.a,{"task_id":self.t,"lease":"forged","result":self.proposal()})
        self.c.execute("UPDATE tasks SET expires='2000-01-01' WHERE id=?",(self.t,))
        with self.assertRaises(s.Error):s.submit(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"result":self.proposal()})
        s.claim(self.c,self.b,self.t)
    def test_invalid_evidence(self):
        a=s.claim(self.c,self.a,self.t);p=self.proposal();p["evidence"]=[{"url":"javascript:alert(1)","locator":"x","observation":"x"}]
        with self.assertRaises(s.Error):s.submit(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"result":p})
    def test_editor_permission(self):
        f=self.candidate()
        with self.assertRaises(s.Error):s.decision(self.c,self.a,{"id":f,"action":"reject","note":"Unauthorized editor operation."})
    def test_privacy(self):
        s.privacy(self.c,self.a,{"name":"Private","public":False})
        self.assertEqual(s.owner(self.c,self.a["id"]),{"name":"Anonymous contributor"})
    def test_ledger_tampering(self):
        self.c.execute("UPDATE events SET payload='tampered' WHERE seq=1");self.assertFalse(s.verify_chain(self.c))
if __name__=="__main__":unittest.main()

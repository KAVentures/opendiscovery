import tempfile,unittest,json
from opendiscovery import core as s,coordination as d
import test_core
class Desk(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=self.tmp.name+"/db";s.init(p);self.c=s.db(p)
        self.a=self.user("A");self.b=self.user("B");self.e=self.user("Editor","editor")
        with s.tx(self.c):
            self.paper=s.paper(self.c,{"title":"Synthetic fixture","doi":"10.1234/fixture","disciplines":["medicine"]})
            self.t=self.task("Fixture A");self.t2=self.task("Fixture B")
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def user(self,n,role="contributor"):return s.auth(self.c,s.register(self.c,{"name":n},role)["token"])
    def task(self,title):return s.task(self.c,{"kind":"audit","title":title,"brief":"Synthetic fixture only","paper_ids":[self.paper]})
    def test_next_and_expiry(self):
        a=d.next_task(self.c,self.a,{"discipline":"medicine"});tid=a["packet"]["task_id"]
        with self.assertRaises(s.Error):d.heartbeat(self.c,self.b,{"task_id":tid,"lease":a["lease"]})
        self.assertIn("expires",d.heartbeat(self.c,self.a,{"task_id":tid,"lease":a["lease"]}))
        self.c.execute("UPDATE tasks SET expires='2000-01-01' WHERE id=?",(tid,))
        b=d.next_task(self.c,self.b,{"discipline":"medicine"})
        self.assertNotEqual(b["packet"]["task_id"],tid);self.assertEqual(d.desk(self.c)["attempts"]["expired"],1)
    def test_private_handoff(self):
        a=s.claim(self.c,self.a,self.t)
        h={"method":"Synthetic fixture calculation only","what_did_not_work":"Fixture test blocked on input","next_step":"Inspect another synthetic source","limitations":"No real research was conducted","sources":["https://example.org/fixture"]}
        d.give_back(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"reason":"handoff","handoff":h})
        self.assertEqual(s.packet(self.c,self.c.execute("SELECT * FROM tasks WHERE id=?",(self.t,)).fetchone())["approved_handoffs"],[])
        id=d.inbox(self.c,self.e)["handoffs"][0]["id"]
        with self.assertRaises(s.Error):d.moderate(self.c,self.a,{"id":id,"action":"approve","note":"Fixture moderation test."})
        d.moderate(self.c,self.e,{"id":id,"action":"approve","note":"Fixture moderation test."})
        b=s.claim(self.c,self.b,self.t)
        self.assertEqual(len(b["packet"]["approved_handoffs"]),1)
        self.assertNotIn("actor",b["packet"]["approved_handoffs"][0])
        self.assertEqual(d.desk(self.c)["returned_reasons"],{"handoff":1})
    def test_decompose_parent(self):
        a=s.claim(self.c,self.a,self.t)
        q={"task_id":self.t,"rationale":"Split fixture into two independent tasks.","steps":[{"kind":"audit","title":"Fixture 1","brief":"Check synthetic fixture methods","paper_ids":[self.paper]},{"kind":"replication","title":"Fixture 2","brief":"Recompute synthetic fixture value","paper_ids":[self.paper]}]}
        id=d.propose_split(self.c,self.a,q)["id"]
        with self.assertRaises(s.Error):d.split_decision(self.c,self.e,{"id":id,"action":"approve","note":"Fixture moderation rationale."})
        d.give_back(self.c,self.a,{"id":self.t})
        r=d.split_decision(self.c,self.e,{"id":id,"action":"approve","note":"Fixture moderation rationale."})
        self.assertEqual(len(r["children"]),2);self.assertEqual(d.desk(self.c)["blocked"],1)
        with self.assertRaises(s.Error):s.claim(self.c,self.b,self.t)
        with self.assertRaises(s.Error):d.reopen_parent(self.c,self.e,{"id":self.t,"note":"Children have not actually been adjudicated."})
        child=s.claim(self.c,self.b,r["children"][0]);self.assertEqual(child["packet"]["verification_contract"]["kind"],"audit")
    def test_independent_review_packet(self):
        # Create actual candidate via the tested fixture helper, with no imported handoff context.
        a=s.claim(self.c,self.a,self.t)
        helper=test_core.Workflow();p=helper.proposal()
        f=s.submit(self.c,self.a,{"task_id":self.t,"lease":a["lease"],"result":p})["id"]
        self.assertEqual(d.desk(self.c)["attempts"]["submitted"],1)
        r=self.c.execute("SELECT id FROM tasks WHERE finding_id=?",(f,)).fetchone()[0]
        b=s.claim(self.c,self.b,r)
        self.assertNotIn("approved_handoffs",b["packet"])
        self.assertEqual(b["packet"]["verification_contract"]["kind"],"review")

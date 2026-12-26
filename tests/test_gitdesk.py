import copy,datetime as dt,unittest
from opendiscovery import gitdesk as g,verification
from test_research import fixture
NOW=dt.datetime(2026,1,1,12,tzinfo=dt.timezone.utc)
def c(i,who,p,when=NOW):
    t=when.isoformat();return {"id":i,"user":{"login":who},"created_at":t,"updated_at":t,"body":g.message(p)}
class GitDesk(unittest.TestCase):
    def test_leases(self):
        a=c(1,"a",{"action":"claim"});b=c(2,"b",{"action":"claim"})
        cur,h=g.lease_state([b,a],NOW);self.assertEqual(cur["actor"],"a");self.assertEqual(h,[1])
        spoof=c(3,"b",{"action":"return","lease":1})
        self.assertEqual(g.lease_state([a,spoof],NOW)[0]["actor"],"a")
        release=c(4,"a",{"action":"return","lease":1})
        self.assertIsNone(g.lease_state([a,release],NOW)[0])
        self.assertIsNone(g.lease_state([a],NOW+dt.timedelta(days=2))[0])
    def test_edited_ignored(self):
        a=c(1,"a",{"action":"claim"});a["updated_at"]="2026-01-02T00:00:00Z";self.assertIsNone(g.lease_state([a],NOW)[0])
    def bundle(self):
        b=fixture();b["result"]["category"]="replication";b["task"]["disciplines"]=["general"]
        from opendiscovery import research
        e=g.envelope({"mission_id":"open-data-replication","issue":1,"lease":2},b,research.seal(b),True)
        return e
    def test_category_path(self):
        e=self.bundle();self.assertIn("research/contributions/open-data-replication",g.validate_envelope(e))
        with self.assertRaises(g.DeskError):g.validate_envelope(e,"bad.json")
        b=fixture()
        from opendiscovery import research
        with self.assertRaises(g.DeskError):g.envelope({"mission_id":"open-data-replication","issue":1,"lease":2},b,research.seal(b),True)
    def test_gate(self):
        e=self.bundle();pr={"user":{"login":"author"},"head":{"sha":"abc"},"merged":False}
        r={"provider":"B","model":"test","verdict":"support","rationale":"Synthetic fixture review; not real research.","evidence":e["bundle"]["result"]["evidence"],"self_verification":e["bundle"]["result"]["self_verification"]}
        p=g.review_payload(pr,e,r)
        a=c(1,"reviewer1",p);b=c(2,"reviewer2",p);self_review=c(3,"author",p)
        self.assertTrue(g.evaluate(pr,e,[a,b,self_review],lambda _:True)["independent_support"])
        self.assertFalse(g.evaluate(pr,e,[a,b],lambda _:True)["publication_eligible"])
        editor=c(4,"editor",{"action":"editor","head":"abc","bundle_sha256":e["manifest"]["bundle_sha256"],"decision":"approve","rationale":"Synthetic independent editorial decision only.","review_ids":[1,2]})
        self.assertTrue(g.evaluate(pr,e,[a,b,editor],lambda x:x=="editor")["publication_eligible"])
        self.assertFalse(g.evaluate(pr,e,[a,b,editor],lambda x:x=="editor")["published"])
        pr["merged"]=True;self.assertTrue(g.evaluate(pr,e,[a,b,editor],lambda x:x=="editor")["published"])
        pr["head"]["sha"]="changed";self.assertFalse(g.evaluate(pr,e,[a,b,editor],lambda x:x=="editor")["publication_eligible"])

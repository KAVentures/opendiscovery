import copy, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from opendiscovery import core, research, sources, verification

def fixture():
    b=research.template("Synthetic audit","Check synthetic fixture only","general","audit")
    b["provenance"].update(finished_at="2026-01-01T00:01:00Z",tool_access="Synthetic test, no actual sources")
    b["searches"]=[{"source":"fixture","query":"synthetic fixture","retrieved":"2026-01-01","outcome":"Mock only"}]
    b["papers"]=[{"title":"Synthetic fixture paper","url":"https://example.org/fixture","source":"fixture"}]
    r=b["result"];r.update(provider="A",model="test",title="Synthetic test",category="numerical",claim="Synthetic fixture total is different from the sum.",evidence=[{"url":"https://example.org/fixture","locator":"fixture table 1","observation":"Synthetic test only, not a finding."}],search_log="Synthetic test only, no real search",limitations="Synthetic test only, not real research",calculation={"type":"sum","parts":[2,3],"reported_total":6})
    v=verification.template();v.update(disposition="supported",evidence_checks=[{"index":0,"access":"primary_data","source_version":"Synthetic fixture version one","locator_check":"Synthetic test locator checked","reopened":True}]);r["self_verification"]=v
    return b
class Research(unittest.TestCase):
    def test_package_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"package"; b=fixture();m=research.export_package(b,p)
            self.assertEqual(research.check_package(p)[1],m)
            b["result"]["claim"]+=" altered";(p/"research.json").write_text(json.dumps(b))
            with self.assertRaises(ValueError):research.check_package(p)
    def test_checks(self):
        b=fixture();r=b["result"]
        for key in ("self_verification", "calculation"):
            other=copy.deepcopy(r);del other[key]
            with self.assertRaises(ValueError):verification.validate(other)
        r["self_verification"]["evidence_checks"][0]["access"]="abstract"
        with self.assertRaises(ValueError):research.seal(b)
        r["category"]="negative_result";r["self_verification"]["disposition"]="inconclusive"
        self.assertEqual(research.seal(b)["review_status"],"unreviewed")
    def test_private_intake(self):
        with tempfile.TemporaryDirectory() as d:
            path=d+"/db";core.init(path);c=core.db(path)
            a=core.auth(c,core.register(c,{"name":"Private test"})["token"])
            e=core.auth(c,core.register(c,{"name":"Editor"},"editor")["token"])
            b=fixture();m=research.seal(b)
            r=core.receive_bundle(c,a,{"bundle":b,"manifest":m})
            self.assertEqual(core.public_stats(c)["papers"],0)
            self.assertEqual(core.public_stats(c)["open_tasks"],0)
            with self.assertRaises(core.Error):core.receive_bundle(c,a,{"bundle":b,"manifest":m})
            with self.assertRaises(core.Error):core.admit_bundle(c,a,{"id":r["id"],"action":"admit","note":"Fixture only, adequate admission note."})
            f=core.admit_bundle(c,e,{"id":r["id"],"action":"admit","note":"Fixture only, adequate admission note."})
            self.assertEqual(f["status"],"admitted_for_review")
            self.assertEqual(core.public_stats(c)["open_tasks"],2)
            self.assertEqual(core.public_stats(c)["published_findings"],0)
            self.assertTrue(core.verify_chain(c));c.close()
    def test_federated_failure(self):
        with patch.object(sources,"search",side_effect=[[{"title":"synthetic"}],sources.SourceError("429")]):
            r=sources.federated("test",["eric","dblp"],1)
        self.assertEqual([x["status"] for x in r["search_log"]],["ok","failed"])
    def test_extra_adapters(self):
        with patch.object(sources,"_json",return_value={"studies":[{"protocolSection":{"identificationModule":{"nctId":"NCT123","briefTitle":"Synthetic"}}}]}):
            self.assertEqual(sources.search("clinicaltrials","test",1)[0]["kind"],"trial registry record")
        with patch.object(sources,"_json",return_value={"response":{"docs":[{"id":"ED123","title":"Synthetic"}]}}):
            self.assertEqual(sources.search("eric","test",1)[0]["source_id"],"ED123")
        self.assertEqual(len(sources.providers()),15)

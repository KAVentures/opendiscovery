import copy, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from opendiscovery import research, sources, verification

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
    def test_unknown_fields_refused(self):
        for where in (lambda b:b,lambda b:b["task"],lambda b:b["provenance"],lambda b:b["searches"][0],lambda b:b["papers"][0],lambda b:b["result"],lambda b:b["result"]["evidence"][0],lambda b:b["result"]["calculation"],lambda b:b["result"]["self_verification"],lambda b:b["result"]["self_verification"]["evidence_checks"][0]):
            b=fixture();where(b)["private_notes"]="Synthetic text nobody screened"
            with self.assertRaisesRegex(ValueError,"unexpected fields"):research.seal(b)
    def test_malformed_packages_fail_cleanly(self):
        for key in research.TOP:
            for bad in ([],None,"x",3):
                b=fixture();b[key]=bad
                if b==fixture():continue
                if key=="contributor" and bad is None:continue
                with self.assertRaises(ValueError,msg=(key,bad)):research.seal(b)
    def test_numerical_finding_needs_a_discrepancy(self):
        b=fixture();b["result"]["calculation"]["reported_total"]=5
        with self.assertRaisesRegex(ValueError,"no discrepancy"):research.seal(b)
    def test_claim_graph(self):
        b=fixture();c={"paper_index":0,"subject":"a","predicate":"b","object":"c","context":"d","locator":"e"}
        b["result"].update(claims=[c,c],relationships=[{"source":0,"target":1,"relation":"extends","rationale":"Synthetic rationale"}]);research.seal(b)
        b["result"]["relationships"][0]["target"]=2
        with self.assertRaises(ValueError):research.seal(b)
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

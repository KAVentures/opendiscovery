import contextlib,json,tempfile,unittest
from unittest.mock import patch
from opendiscovery import core as s,disciplines,sources,planner,checks
class Multi(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=self.tmp.name+"/db";s.init(self.db);self.c=s.db(self.db)
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def test_registry(self):
        self.assertEqual(len(disciplines.REGISTRY),16)
        for d in disciplines.D:
            self.assertTrue(d.questions);self.assertTrue(all(x in sources.SOURCES for x in d.sources))
        with self.assertRaises(s.Error):s.resolve_disciplines(["unregistered"])
    def test_provenance_and_dedup(self):
        with s.tx(self.c):
            a=s.paper(self.c,{"title":"Test","doi":"10.1234/one","source":"crossref","source_id":"10.1234/one","disciplines":["physics"]})
            b=s.paper(self.c,{"title":"Test","doi":"https://doi.org/10.1234/ONE","source":"openalex","source_id":"W123","pmid":"1234","disciplines":["engineering"]})
            self.assertEqual(a,b);self.assertEqual(len(s.paper_detail(self.c,self.c.execute("SELECT * FROM papers WHERE id=?",(a,)).fetchone())["sources"]),2)
            self.assertEqual(s.fields_for(self.c,"paper",a),["engineering","physics"])
            with self.assertRaises(s.Error):s.paper(self.c,{"title":"Conflict","doi":"10.1234/two","source":"openalex","source_id":"W123"})
    def test_no_doi_dedup(self):
        with s.tx(self.c):
            d={"title":"Test","url":"https://arxiv.org/abs/1234.56789","source":"arxiv","source_id":"1234.56789"}
            self.assertEqual(s.paper(self.c,d),s.paper(self.c,d))
    def test_cross_field_planner(self):
        with s.tx(self.c):
            a=s.paper(self.c,{"title":"Adaptive thermal control in buildings","doi":"10.1234/a","disciplines":["engineering"]})
            b=s.paper(self.c,{"title":"Adaptive thermal control in biological systems","doi":"10.1234/b","disciplines":["biology"]})
            c=s.paper(self.c,{"title":"Unrelated political voting","doi":"10.1234/c","disciplines":["social-sciences"]})
            ids=planner.plan(self.c,[a,b,c])
            self.assertEqual(len(ids),4);self.assertEqual(planner.plan(self.c,[a,b,c]),[])
            t=self.c.execute("SELECT * FROM tasks WHERE kind='discovery'").fetchone()
            packet=s.packet(self.c,t);self.assertEqual(set(packet["disciplines"]),{"biology","engineering"});self.assertIn("Lexical overlap only",packet["brief"]);self.assertEqual(len(packet["discipline_rubrics"]),2)
    def test_artifact_task(self):
        with s.tx(self.c):
            id=s.paper(self.c,{"title":"Synthetic dataset","doi":"10.1234/data","source":"datacite","kind":"Dataset"})
            self.assertEqual(len(planner.plan(self.c,[id])),2)
            self.assertEqual(self.c.execute("SELECT COUNT(*) FROM tasks WHERE kind='replication'").fetchone()[0],1)
    def test_checks(self):
        self.assertTrue(checks.check({"type":"sum","parts":[5,2],"reported_total":6})["flag"])
        self.assertFalse(checks.check({"type":"percent","numerator":1,"denominator":3,"reported_percent":33.3,"decimals":1})["flag"])
        self.assertTrue(checks.check({"type":"interval","estimate":3,"lower":1,"upper":2})["flag"])
        self.assertTrue(checks.check({"type":"ci_p","lower":1,"upper":2,"null":0,"p":.1,"same_two_sided_test":True})["flag"])
        with self.assertRaises(checks.CheckError):checks.check({"type":"ci_p","lower":1,"upper":2,"null":0,"p":.1})
class Adapters(unittest.TestCase):
    @patch("opendiscovery.sources._json")
    def test_crossref(self,m):
        m.return_value={"message":{"items":[{"DOI":"10.1234/x","title":["Title"],"published":{"date-parts":[[2025]]},"container-title":["Journal"]}]}}
        a=sources.search("crossref","test",1)[0];self.assertEqual(a["year"],2025);self.assertEqual(a["doi"],"10.1234/x")
    @patch("opendiscovery.sources._json")
    def test_openalex(self,m):
        m.return_value={"results":[{"id":"https://openalex.org/W123","title":"Title","ids":{"pmid":"https://pubmed.ncbi.nlm.nih.gov/42"},"open_access":{"is_oa":True},"primary_location":None}]}
        a=sources.search("openalex","test",1)[0];self.assertEqual(a["pmid"],"42");self.assertTrue(a["open_access"])
    @patch("opendiscovery.sources._json")
    def test_europepmc(self,m):
        m.return_value={"resultList":{"result":[{"title":"Title","pmcid":"PMC123","isOpenAccess":"Y"}]}}
        self.assertEqual(sources.search("europepmc","test",1)[0]["source_id"],"PMC123")
    @patch("opendiscovery.sources.time.sleep")
    @patch("opendiscovery.sources._json")
    def test_pubmed(self,m,delay):
        m.side_effect=[{"esearchresult":{"idlist":["42"]}},{"result":{"42":{"title":"Title","pubdate":"2025 Nov","articleids":[{"idtype":"doi","value":"10.1234/x"}]}}}]
        self.assertEqual(sources.search("pubmed","test",1)[0]["pmid"],"42")
    @patch("opendiscovery.sources._request")
    def test_arxiv(self,m):
        m.return_value=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1234.56789v1</id><title>Title</title><published>2025-01-01</published></entry></feed>'
        self.assertEqual(sources.search("arxiv","test",1)[0]["kind"],"preprint")
    @patch("opendiscovery.sources._json")
    def test_datacite(self,m):
        m.return_value={"data":[{"id":"10.1234/x","attributes":{"titles":[{"title":"Data"}],"types":{"resourceTypeGeneral":"Dataset"},"publicationYear":2025}}]}
        self.assertEqual(sources.search("datacite","test",1)[0]["kind"],"Dataset")
    def test_provider_validation(self):
        with self.assertRaises(sources.SourceError):sources.search("http://evil","test")
        with self.assertRaises(sources.SourceError):sources.search("crossref","test",1001)
if __name__=="__main__":unittest.main()

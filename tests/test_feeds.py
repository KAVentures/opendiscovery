import tempfile,unittest
from unittest.mock import patch
from opendiscovery import core as s, feeds,sources
class Feed(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=self.tmp.name+"/db";s.init(p);self.c=s.db(p)
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def register(self):
        with s.tx(self.c):return feeds.create(self.c,{"provider":"crossref","query":"test","disciplines":["physics"],"limit":1,"interval_hours":6})
    @patch("opendiscovery.feeds.sources.search")
    def test_due_and_idempotent(self,m):
        id=self.register();m.return_value=[{"title":"Test","doi":"10.1234/fixture","source":"crossref","source_id":"10.1234/fixture"}]
        r=feeds.run_due(self.c);self.assertEqual(r[0]["status"],"success");self.assertEqual(r[0]["tasks"],1);self.assertEqual(feeds.run_due(self.c),[])
        self.c.execute("UPDATE metadata_feeds SET next_due='2000-01-01' WHERE id=?",(id,));r=feeds.run_due(self.c);self.assertEqual(r[0]["tasks"],0);self.assertEqual(s.public_stats(self.c)["papers"],1)
    @patch("opendiscovery.feeds.sources.search")
    def test_failure_retry(self,m):
        id=self.register();m.side_effect=sources.SourceError("Provider unavailable");r=feeds.run_due(self.c)
        self.assertEqual(r[0]["status"],"failed");self.assertEqual(feeds.run_due(self.c),[]);self.assertFalse(feeds.list_feeds(self.c)[0]["leased"])
if __name__=="__main__":unittest.main()

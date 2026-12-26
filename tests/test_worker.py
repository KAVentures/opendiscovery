import os,tempfile,unittest
from opendiscovery.worker import base_url,write_private,WorkerError
class Worker(unittest.TestCase):
    def test_https(self):
        self.assertEqual(base_url("https://example.org/"),"https://example.org")
        self.assertEqual(base_url("http://127.0.0.1:8080"),"http://127.0.0.1:8080")
        for u in ["http://example.org","https://secret@example.org","https://example.org/path","https://example.org?token=abc"]:
            with self.assertRaises(WorkerError):base_url(u)
    def test_lease_file_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=d+"/lease.json";write_private(p,{"lease":"example"})
            self.assertEqual(os.stat(p).st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):write_private(p,{"lease":"new"})
if __name__=="__main__":unittest.main()

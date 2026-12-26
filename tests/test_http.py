import tempfile,threading,unittest,json,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from opendiscovery import core
from opendiscovery.server import Handler
class HTTP(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.path=self.t.name+"/db";core.init(self.path)
        self.s=ThreadingHTTPServer(("127.0.0.1",0),Handler);self.s.dbpath=self.path
        self.th=threading.Thread(target=self.s.serve_forever,daemon=True);self.th.start()
        self.base="http://127.0.0.1:"+str(self.s.server_port)
    def tearDown(self):self.s.shutdown();self.s.server_close();self.th.join();self.t.cleanup()
    def call(self,path,data=None,token=None):
        headers={"Content-Type":"application/json"} if data is not None else {}
        if token:headers["Authorization"]="Bearer "+token
        with urllib.request.urlopen(urllib.request.Request(self.base+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)) as r:return r.status,r.read()
    def test_home_and_api(self):
        self.assertIn(b"OpenDiscovery",self.call("/")[1])
        self.assertEqual(json.loads(self.call("/api/overview")[1])["papers"],0)
        d=json.loads(self.call("/api/register",{"name":"Tester","public":False})[1])
        self.assertEqual(json.loads(self.call("/api/me",token=d["token"])[1])["name"],"Tester")
        self.assertEqual(json.loads(self.call("/api/contributors")[1]),[])
        with self.assertRaises(urllib.error.HTTPError) as e:self.call("/api/admin",token=d["token"])
        self.assertEqual(e.exception.code,403)
if __name__=="__main__":unittest.main()

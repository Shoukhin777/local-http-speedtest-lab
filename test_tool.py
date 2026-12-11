# Created and owned by Shoukhin.
import unittest
import json
import threading
from http.client import HTTPConnection
from tool import LocalServer, LOOPBACK, MAX_BYTES, measure

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=LocalServer()
        cls.port=cls.server.server_port
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(5)
    def request(self,method,path,body=None,headers=None):
        c=HTTPConnection(LOOPBACK,self.port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse()
            return r.status,r.read()
        finally:c.close()
    def test_loopback(self):
        self.assertEqual(self.server.server_address[0],LOOPBACK)
    def test_health(self):
        code,data=self.request("GET","/health")
        self.assertEqual((code,json.loads(data)),(200,{"ok":True}))
    def test_download(self):
        code,data=self.request("GET","/download?bytes=65537")
        self.assertEqual(code,200);self.assertEqual(data,bytes(65537))
    def test_upload(self):
        code,data=self.request("POST","/upload",b"test"*100)
        self.assertEqual((code,json.loads(data)),(200,{"received":400}))
    def test_multistream_download(self):
        x=measure(self.port,"download",131073,4)
        self.assertEqual(x["bytes_transferred"],4*131073)
        self.assertGreater(x["payload_bits_per_second"],0)
    def test_multistream_upload(self):
        x=measure(self.port,"upload",131073,4)
        self.assertEqual(x["bytes_transferred"],4*131073)
    def test_invalid_download(self):
        for q in ("bytes=0","bytes=-1","bytes=1&bytes=2","other=1","bytes="+str(MAX_BYTES+1),"bytes=x"):
            self.assertEqual(self.request("GET","/download?"+q)[0],400)
    def test_oversize_upload(self):
        self.assertEqual(self.request("POST","/upload",b"",{"Content-Length":str(MAX_BYTES+1)})[0],413)
    def test_transfer_encoding_rejected(self):
        self.assertEqual(self.request("POST","/upload",b"",{"Transfer-Encoding":"chunked","Content-Length":"1"})[0],400)
    def test_unknown_endpoint(self):
        self.assertEqual(self.request("GET","/unknown")[0],404)
    def test_invalid_measure(self):
        for args in ((0,"download",1,1),(self.port,"bad",1,1),(self.port,"upload",MAX_BYTES+1,1),(self.port,"download",1,9),(self.port,"download",True,1)):
            with self.assertRaises(ValueError):measure(*args)

# Created and owned by Shoukhin.
"""Bounded loopback HTTP speed-test laboratory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from urllib.parse import urlsplit, parse_qs

# Deliberately loopback-only; no network address argument.
LOOPBACK = "127.0.0.1"
MAX_BYTES = 8 * 1024 * 1024
MAX_STREAMS = 8
BLOCK = bytes(65536)

def bounded(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("integer outside supported bounds")
    return value

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "LocalSpeedLab"
    sys_version = ""
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status, body=b"", content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        parts=urlsplit(self.path)
        if parts.path == "/health" and not parts.query:
            self.reply(200,b'{"ok":true}')
            return
        if parts.path != "/download":
            self.reply(404)
            return
        try:
            q=parse_qs(parts.query,strict_parsing=True,max_num_fields=1)
            if set(q)!={"bytes"} or len(q["bytes"])!=1:
                raise ValueError("invalid query")
            raw=q["bytes"][0]
            if not raw.isascii() or not raw.isdecimal() or len(raw)>9:
                raise ValueError("invalid size")
            n=bounded(int(raw),1,MAX_BYTES)
        except ValueError:
            self.reply(400)
            return
        self.send_response(200)
        self.send_header("Content-Type","application/octet-stream")
        self.send_header("Content-Length",str(n))
        self.send_header("Cache-Control","no-store")
        self.send_header("Connection","close")
        self.end_headers()
        while n:
            size=min(n,len(BLOCK))
            self.wfile.write(BLOCK[:size])
            n-=size

    def do_POST(self):
        if self.path!="/upload":
            self.reply(404)
            return
        if self.headers.get_all("Transfer-Encoding"):
            self.reply(400)
            return
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1:
            self.reply(411 if not lengths else 400)
            return
        raw=lengths[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw)>9:
            self.reply(400)
            return
        n=int(raw)
        if n>MAX_BYTES:
            self.reply(413)
            return
        if n<1:
            self.reply(400)
            return
        remaining=n
        while remaining:
            chunk=self.rfile.read(min(remaining,len(BLOCK)))
            if not chunk:
                self.reply(400)
                return
            remaining-=len(chunk)
        self.reply(200,json.dumps({"received":n}).encode("ascii"))

class LocalServer(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=16
    def __init__(self, port=0):
        self.slots=threading.BoundedSemaphore(MAX_STREAMS)
        super().__init__((LOOPBACK,bounded(port,0,65535)),Handler)
    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            try:
                request.settimeout(1)
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()
    def handle_error(self,request,address):
        # No peer identifiers or raw request data in diagnostics.
        pass

def transfer(port,mode,n):
    connection=HTTPConnection(LOOPBACK,port,timeout=10)
    try:
        if mode=="download":
            connection.request("GET","/download?bytes="+str(n))
            response=connection.getresponse()
            if response.status!=200 or response.getheader("Content-Length")!=str(n):
                raise ValueError("unexpected download response")
            count=0
            while True:
                chunk=response.read(len(BLOCK))
                if not chunk:break
                count+=len(chunk)
                if count>n:raise ValueError("oversize download")
            if count!=n:raise ValueError("incomplete download")
        else:
            connection.putrequest("POST","/upload")
            connection.putheader("Content-Length",str(n))
            connection.putheader("Content-Type","application/octet-stream")
            connection.endheaders()
            remaining=n
            while remaining:
                size=min(remaining,len(BLOCK))
                connection.send(BLOCK[:size])
                remaining-=size
            response=connection.getresponse()
            if response.status!=200:
                raise ValueError("upload rejected")
            result=response.read(1025)
            if len(result)>1024 or json.loads(result)!={"received":n}:
                raise ValueError("upload acknowledgement mismatch")
        return n
    finally:
        connection.close()

def measure(port,mode,n,streams):
    bounded(port,1,65535);bounded(n,1,MAX_BYTES);bounded(streams,1,MAX_STREAMS)
    if mode not in ("download","upload"):
        raise ValueError("invalid measurement mode")
    start=time.monotonic_ns()
    with ThreadPoolExecutor(max_workers=streams) as pool:
        jobs=[pool.submit(transfer,port,mode,n) for _ in range(streams)]
        total=sum(job.result() for job in jobs)
    elapsed=time.monotonic_ns()-start
    if elapsed<=0:raise ValueError("nonpositive timer interval")
    return {"mode":mode,"streams":streams,"bytes_transferred":total,
            "elapsed_ns":elapsed,"payload_bits_per_second":total*8*10**9/elapsed,
            "scope":"loopback-only"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    s=sub.add_parser("serve");s.add_argument("--port",type=int,default=8765)
    m=sub.add_parser("measure")
    m.add_argument("--port",type=int,default=8765)
    m.add_argument("--mode",choices=["download","upload"],required=True)
    m.add_argument("--bytes",type=int,default=1048576)
    m.add_argument("--streams",type=int,default=4)
    a=p.parse_args()
    try:
        if a.command=="serve":
            with LocalServer(a.port) as server:
                print(json.dumps({"scope":"loopback-only","port":server.server_port}),flush=True)
                try:server.serve_forever()
                except KeyboardInterrupt:pass
        else:
            print(json.dumps(measure(a.port,a.mode,a.bytes,a.streams),indent=2))
    except (OSError,ValueError) as exc:
        p.error("local speed-test request failed")
if __name__=="__main__":main()

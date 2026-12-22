import http.client
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from vigie import models
from vigie.__main__ import demo_config
from vigie.engine import Engine
from vigie.web import report, server


class ModelAPI(unittest.TestCase):
    def test_local_ollama_protocol(self):
        requests = []
        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, body))
                reply = json.dumps(dict(diagnostic="Précision",before="n/1000",after="n/1000.0"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"message":{"content":reply}}).encode())

        api = HTTPServer(("127.0.0.1",0),Stub)
        self.addCleanup(api.server_close)
        thread = threading.Thread(target=api.handle_request, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection(*api.server_address,timeout=4)
        with patch("vigie.models.http.client.HTTPConnection",return_value=connection) as constructor:
            text,note = models.ask_model("local","f.cpp","return n/1000;","FAIL",None)
            constructor.assert_called_once_with("127.0.0.1",11434,timeout=100)
        thread.join(3)
        self.assertEqual(requests[0][0],"/api/chat")
        self.assertFalse(requests[0][1]["stream"])
        self.assertEqual(requests[0][1]["format"],models.SCHEMA)
        self.assertEqual(text,"return n/1000.0;")
        self.assertEqual(note,"Précision")


class WebAPI(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conf=demo_config(Path(tmp.name))
        conf["sample_s"]=1
        self.agent=Engine(conf,demo=True)
        self.addCleanup(self.agent.close)
        self.agent.sample()
        self.api,url=server(self.agent)
        self.addCleanup(self.api.server_close)
        self.prefix,self.secret=url.split("#")
        self.t=threading.Thread(target=self.api.serve_forever,args=(.05,),daemon=True)
        self.t.start()
        self.addCleanup(self.api.shutdown)

    def call(self,path="/state",body=None,token=True,headers=None):
        h={"Content-Type":"application/json"}
        if token:
            h["Authorization"]="Bearer "+self.secret
        if headers:
            h.update(headers)
        conn=http.client.HTTPConnection(*self.api.server_address,timeout=10)
        try:
            conn.request("GET" if body is None else "POST",path,
                         None if body is None else json.dumps(body).encode(),h)
            res=conn.getresponse()
            raw=res.read().decode()
            return res.status,json.loads(raw) if "application/json" in res.getheader("Content-Type") else raw
        finally:
            conn.close()

    def until_idle(self, n):
        end=time.monotonic()+15
        while time.monotonic()<end:
            status,state=self.call()
            if status==200 and len(state["runs"])>=n and not state["running"]:
                return state
            time.sleep(.15)
        self.fail("Le cycle n'a pas terminé dans le délai de test.")

    def test_static_and_token(self):
        for path in ("/","/app.css","/app.js"):
            status,content=self.call(path,token=False)
            self.assertEqual(status,200)
            self.assertNotIn(self.secret,content)
        self.assertEqual(self.call(token=False)[0],403)
        self.assertEqual(self.call(headers={"Host":"unknown.invalid"})[0],403)
        self.assertEqual(self.call(headers={"Origin":"http://unknown.invalid"})[0],403)
        self.assertEqual(self.call("/action",{"action":"run"},token=False)[0],403)
        self.assertEqual(self.call("/action",{"action":"exec"})[0],409)
        self.assertEqual(self.call("/unavailable")[0],404)
        self.assertEqual(self.call()[0],200)

    def test_offline_export_escapes_html(self):
        state=self.agent.state()
        state["host"]["name"]="</script><img src=x>"
        html=report(state)
        self.assertNotIn("</script><img",html)
        self.assertNotIn('src="/app.js"',html)
        self.assertNotIn('href="/app.css"',html)
        self.assertEqual(html.count("</script>"),2)
        self.assertIn('id="snapshot"',html)
        self.assertNotIn(self.secret,html)

    def test_api_roundtrip(self):
        self.agent.start()
        state=self.until_idle(1)
        p=state["patch"]
        self.assertEqual(self.call("/action",{"action":"pause"})[0],200)
        self.assertTrue(self.call()[1]["paused"])
        self.assertEqual(self.call("/action",{"action":"apply","id":p["id"]})[0],200)
        state=self.until_idle(2)
        self.assertTrue(state["runs"][0]["ok"])
        self.assertEqual(self.call("/action",{"action":"apply","id":p["id"]})[0],409)
        self.assertEqual(self.call("/action",{"action":"rollback","id":state["undo"]["id"]})[0],200)
        state=self.until_idle(3)
        self.assertFalse(state["runs"][0]["ok"])
        self.assertEqual(state["patch"]["proposed"],40)
        deadline = time.monotonic()+2
        while len(state["rows"]) < 2 and time.monotonic() < deadline:
            time.sleep(.1)
            state = self.call()[1]
        self.assertGreaterEqual(len(state["rows"]),2)
        status,html=self.call("/report")
        self.assertEqual(status,200)
        self.assertIn("capture.json",html)
        self.assertEqual(self.call("/action",{"action":"resume"})[0],200)
        self.assertFalse(self.call()[1]["paused"])

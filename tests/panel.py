"""Loopback fixture. No driver, installation or Wi-Fi calls."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import threading

panel=(Path(__file__).resolve().parents[1]/'panel/plugin/index.html').read_bytes()
css=(Path(sys.argv[1])/'web/luna-panel.css').read_bytes()
identity={'schema':1,'family':'Amlogic W1','module':'vlsicomm','board':'plum','sdio':'8888:8888','status':'matched','kernel':'4.9.113','build':'4795647582','strategy':'lab-patch','probe_allowed':True,'fingerprint':{'ko':'fixture','mac':'hidden-mac'},'ip':'hidden-ip','ssid':'hidden-ssid','password':'hidden-password'}
state={'nat':True,'available':True,'bridge':False,'mode':'nat','reason':'ok','state':'off','frequency':5220,'profile_supported':True}
class Fixture(BaseHTTPRequestHandler):
 def send(self,value,mime='application/json',status=200):
  data=value if isinstance(value,bytes) else json.dumps(value).encode()
  self.send_response(status);self.send_header('Content-Type',mime+'; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path=='/':return self.send(panel,'text/html')
  if self.path=='/luna-panel.css':return self.send(css,'text/css')
  if self.path=='/api/wifi-repeater':return self.send(state)
  if self.path=='/api/wifi-repeater/radio':return self.send(identity)
  if self.path=='/unsupported':
   state.update(available=False,nat=False,reason='w1_concurrency');identity.update(status='unknown-build',probe_allowed=False);return self.send({})
  if self.path=='/bridge':
   state.update(available=True,nat=True,reason='ok',bridge=True);return self.send({})
  if self.path=='/done':
   self.send({});threading.Thread(target=self.server.shutdown).start();return
  self.send_error(404)
 def do_POST(self):
  value=json.loads(self.rfile.read(int(self.headers['content-length'])))
  if self.path=='/api/wifi-repeater/probe' and value=={'ko':'fixture'} and identity['probe_allowed']:
   return self.send(dict(identity,guarded_probe='rejected'))
  if self.path=='/api/wifi-repeater/trial' and value.get('password')=='fail-only':
   return self.send({'error':'AP did not start broadcasting','stage':'ready','raw':value},status=409)
  if self.path=='/api/wifi-repeater/trial' and value.get('password')=='unknown-failure':
   return self.send({'error':'hidden-untrusted','stage':'hidden-detail'},status=503)
  if self.path=='/api/wifi-repeater/trial' and value['mode']=='nat' and value['ssid']=='Luna-WiFi' and value['password']=='test-only':
   state.update(session='fixture',state='trial',seconds_left=118,ssid_hex='4c756e612d57694669');return self.send(state)
  if self.path=='/api/wifi-repeater/confirm' and value=={'session':'fixture'}:
   state.update(state='active');return self.send(state)
  if self.path=='/api/wifi-repeater/stop' and value=={'session':'fixture'}:
   state.update(session='',state='off');return self.send(state)
  self.send_error(409)
HTTPServer(('127.0.0.1',39544),Fixture).serve_forever()

from http.server import BaseHTTPRequestHandler,HTTPServer
import json
class Handler(BaseHTTPRequestHandler):
 def do_POST(self):
  raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
  try:
   data=json.loads(raw);print(json.dumps({'groupLabels':data.get('groupLabels'),'status':data.get('status'),'alerts':len(data.get('alerts',[]))}),flush=True)
   self.send_response(200);self.end_headers();self.wfile.write(b'ok')
  except ValueError:
   self.send_response(400);self.end_headers()
HTTPServer(('0.0.0.0',8081),Handler).serve_forever()

from openpilot.selfdrive.navigation import tw_offline
import os,json,hmac,ipaddress,time,re,subprocess,urllib.parse as u,fcntl
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
import requests
from openpilot.common.params import Params
root=Path('/data/sp-phone')
os.umask(0o077)
def valid_pin(value):
 try: code=(root/'pin').read_bytes().strip()
 except OSError:return False
 return bool(re.fullmatch(rb'[0-9]{8}',code)) and hmac.compare_digest(value.encode(),code)
key=root/'token'
p=Params()
def require(ok,msg='無法處理，請檢查輸入。'):
 if not ok:raise ValueError(msg)
def parked():
 require(p.get_bool('IsOffroad') and not p.get_bool('IsEngaged') and p.get_bool('NavigationEnabled'),'請在車機駐車且導航已開啟時設定。')
def coords(s):
 m=re.fullmatch(r'\s*(-?\d{1,3}(?:\.\d+)?)\s*[,，]\s*(-?\d{1,3}(?:\.\d+)?)\s*',s)
 if not m:return None
 a,b=map(float,m.groups());require(abs(a)<=85 and abs(b)<=180,'座標超出範圍')
 return {'latitude':a,'longitude':b}
def fmt(c):return f"{c['latitude']:.6f},{c['longitude']:.6f}"
def place(q):
 for _ in range(4):
  url=u.urlsplit(q)
  require(url.scheme=='https' and url.netloc in ('maps.app.goo.gl','goo.gl','www.google.com','maps.google.com','www.google.com.tw','maps.google.com.tw','maps.apple.com','google.com'),'請貼 Google Maps 地點連結或緯度,經度')
  if url.netloc in ('maps.app.goo.gl','goo.gl'):
   with requests.get(q,timeout=5,allow_redirects=False,stream=True) as r:
    require(r.is_redirect,'短連結無法展開，請改貼座標')
    q=u.urljoin(q,r.headers['Location'])
   continue
  args=u.parse_qs(url.query)
  for k in ['destination','query','q','coordinate','daddr']:
   c=coords(args.get(k,[''])[0])
   if c:return c
  pairs=re.findall(r'!3d(-?[\d.]+)!4d(-?[\d.]+)',u.unquote(q))
  if len(pairs)==1:return coords(','.join(pairs[0]))
  if url.netloc=='maps.apple.com':return coords(args.get('ll',[''])[0])
  match=re.search(r'/maps/place/([^/?]+)',u.unquote_plus(url.path))
  if match:return coords(match[1])
  break
 return None
def api(path,token,**args):
 r=requests.get('https://api.mapbox.com/'+path,params=dict(args,access_token=token),timeout=9,allow_redirects=False)
 require(r.status_code==200,'Mapbox 回覆 '+str(r.status_code))
 return r.json()
def probe(token):
 data=api('directions/v5/mapbox/driving-traffic/121.515,25.047;121.564,25.034',token,steps='true',geometries='geojson',overview='full',banner_instructions='true',alternatives='false',language='zh-Hant')
 require(data.get('routes') and data['routes'][0]['legs'][0]['steps'],'沒有路線')
import threading
memory=root/'destination.json'
mutex=threading.RLock()
def sync_dir():
 fd=os.open(root,os.O_RDONLY)
 try:os.fsync(fd)
 finally:os.close(fd)
def forget():
 memory.unlink(missing_ok=True)
 sync_dir()
def remember(c):
 c=coords(fmt(c))
 require(c is not None)
 temp=root/'destination.tmp'
 with open(temp,'w') as out:
  os.fchmod(out.fileno(),0o600)
  json.dump(c,out);out.flush();os.fsync(out.fileno())
 temp.replace(memory)
 sync_dir()
def reconcile(startup,previous):
 with mutex:
  off=p.get_bool('IsOffroad')
  current=p.get('NavDestination')
  if p.get('PrimeType')==-1 or not p.get_bool('NavigationEnabled'):
   if memory.exists():forget()
   return off
  if current:
   if not memory.exists() or json.loads(memory.read_text())!=coords(fmt(current)):remember(current)
  elif memory.exists():
   if startup or (off and previous is False):
    c=coords(fmt(json.loads(memory.read_text())))
    if c and off and not p.get_bool('IsEngaged') and not p.get('NavDestination'):
     p.put('NavDestination',c,block=True)
   else:forget()
  return off
def monitor():
 import openpilot.cereal.messaging as messaging
 sock=messaging.sub_sock('managerState',timeout=2500,conflate=True)
 previous=None
 while True:
  try:
   msg=messaging.recv_one(sock)
   if msg is None or not msg.valid:continue
   previous=reconcile(previous is None,previous)
  except Exception:time.sleep(2)

def handle(a,q):
 msg='';items=[]
 require(p.get_bool('NavigationEnabled'),'導航未開啟')
 if a=='key':
  parked()
  require(not key.exists() and re.fullmatch(r'pk\.[\w-]+\.[\w-]+',q),'請使用公開金鑰')
  probe(q)
  parked()
  with key.open('x') as f:f.write(q)
  msg='測試路線成功，已儲存。'
 elif a=='search':
  require((tw_offline.active() or key.exists()) and q,'請輸入地點')
  c=coords(q)
  if q.startswith(('https:', 'http:')):
   c=place(q);require(c,'連結未提供明確座標。請在 Google Maps 長按目的地，複製緯度和經度。')
  if c:items=[dict(name='地圖座標',coords=fmt(c))]
  elif tw_offline.active():
   items=tw_offline.place_search(q)
  else:
   require(len(q)<=120,'請縮短地址')
   data=api('search/geocode/v6/forward',key.read_text(),q=q,language='zh',limit=5,country='TW',autocomplete='false')
   for x in data['features']:
    b,l=x['geometry']['coordinates'][:2];props=x['properties']
    items.append(dict(name=props.get('full_address') or props['name'],coords=fmt(dict(latitude=l,longitude=b))))
  msg='請點選正確地點，再確認送出。' if items else '查無結果，請改用座標。'
 elif a=='set':
  c=coords(q);require(c and (tw_offline.active() or key.exists()))
  with mutex:
   remember(c)
   p.put('NavDestination',c,block=True);require(p.get('NavDestination')==c,'車機未確認目的地')
  msg='已送到車機。離線算路需要行車模式和 GPS 定位。' if tw_offline.active() else '已送到車機。規劃路線需要行車模式、網路和 GPS 定位。'
 elif a=='clear':
  with mutex:
   forget();p.remove('NavDestination');msg='已取消目的地。'
 elif a!='status':raise ValueError('未知操作')
 dest=p.get('NavDestination')
 return dict(progress=tw_offline.progress(),onroad=not p.get_bool('IsOffroad') or p.get_bool('IsEngaged'),offline=tw_offline.active(),ready=tw_offline.active() or key.exists(),msg=msg,items=items,dest=fmt(dest) if dest else '')
def wifi():
 rows=json.loads(subprocess.check_output(['/usr/sbin/ip','-j','-4','addr','show','dev','wlan0'],stderr=subprocess.DEVNULL))
 for row in rows:
  for i in row['addr_info']:
   ip=i['local']
   if ipaddress.ip_address(ip).is_private:return ip,ipaddress.ip_network(ip+'/'+str(i['prefixlen']),strict=False)
 return None,None
bad=[]
class H(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def setup(self):
  self.request.settimeout(6);super().setup()
 def reply(self,status,data,typ='application/json'):
  b=data if isinstance(data,bytes) else json.dumps(data).encode()
  self.send_response(status);self.send_header('Content-Type',typ+'; charset=utf-8');self.send_header('Cache-Control','no-store')
  self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")
  self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def valid(self):
  return self.headers.get('Host')==address and ipaddress.ip_address(self.client_address[0]) in network
 def do_GET(self):
  if self.valid() and self.path=='/':self.reply(200,Path(__file__).with_suffix('.html').read_bytes(),'text/html')
  else:self.reply(404,{})
 def do_POST(self):
  if not self.valid() or self.path!='/action' or self.headers.get('Origin')!='http://'+address or self.headers.get('Content-Type')!='application/json':return self.reply(403,{})
  bad[:]=[t for t in bad if time.monotonic()-t<60]
  if len(bad)>=6:return self.reply(429,{'msg':'請稍候一分鐘'})
  if not valid_pin(self.headers.get('X-Pair','')):
   bad.append(time.monotonic());return self.reply(403,{'msg':'配對碼不符'})
  try:
   n=int(self.headers['Content-Length']);require(0<n<=5000)
   data=json.loads(self.rfile.read(n));res=handle(data['action'],data.get('q','').strip())
  except ValueError as e:return self.reply(400,{'msg':str(e)[:100] if type(e) is ValueError else '資料錯誤'})
  except Exception:return self.reply(503,{'msg':'連線失敗，請檢查網路或改用座標'})
  self.reply(200,res)
def main():
 global ip,network,address
 root.mkdir(mode=0o700,exist_ok=True)
 if root.is_symlink() or root.stat().st_uid!=os.getuid():return
 root.chmod(0o700)
 lock=(root/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 threading.Thread(target=monitor,daemon=True).start()
 while True:
  try:
   if not p.get_bool('NavigationEnabled') or not (root/'pin').is_file():
    time.sleep(2);continue
   ip,network=wifi()
   if not ip:time.sleep(5);continue
   address=ip+':8082'
   with HTTPServer((ip,8082),H) as server:
    server.timeout=5
    while p.get_bool("NavigationEnabled") and wifi()==(ip,network):server.handle_request()
  except (OSError,subprocess.CalledProcessError,KeyError,ValueError):time.sleep(3)

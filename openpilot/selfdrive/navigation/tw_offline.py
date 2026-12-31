"""Taiwan OSM pack. Routing, map and named places never require a service token."""
from pathlib import Path
from contextlib import closing
import sqlite3
import sys
import zlib
from functools import lru_cache

ROOT = Path('/data/tw-osm-v1')
def active():
  return (ROOT / 'READY').is_file()


def progress():
  if active():
    return ''
  try:
    return (ROOT.parent / '.tw-osm-v1-install/status').read_text()[:100]
  except OSError:
    return '請在停車模式下連接網路，等待圖資下載'


def db(name):
  return sqlite3.connect(f'file:{ROOT / name}?mode=ro&immutable=1', uri=True)


def place_search(q):
  q = q.strip().replace('台', '臺')
  if len(q) < 2:
    raise ValueError('請輸入至少兩個字，或貼上座標。')
  sql = """SELECT name,label,lat,lon FROM places
           WHERE instr(replace(name,'台','臺'),?)>0
           ORDER BY length(name),length(label) DESC LIMIT 8"""
  with closing(db('places.db')) as con:
    return [dict(name=f'{name} {label}'.strip(), coords=f'{lat:.6f},{lon:.6f}') for name,label,lat,lon in con.execute(sql,(q,))]


@lru_cache(maxsize=1)
def router():
  sys.path.insert(0, str(ROOT))
  try:
    import valhalla
  finally:
    sys.path.remove(str(ROOT))
  return valhalla.Actor(str(ROOT / 'config.json'))


def route(start, end):
  import numpy as np
  from openpilot.selfdrive.navigation.route import local_meters
  points = [dict(lon=x,lat=y,radius=100) for x,y in (start,end)]
  reply = router().route(dict(locations=points,costing='auto',format='osrm',shape_format='geojson',
                              language='zh-TW',banner_instructions=True))
  steps = reply['routes'][0]['legs'][0]['steps']
  paths = []
  for step in steps:
    path = np.asarray(step['geometry']['coordinates'],dtype=np.float64)
    if len(path)==1:
      path = np.repeat(path,2,axis=0)
    if len(path)<2 or not np.isfinite(path).all():
      raise ValueError('Invalid step')
    step.setdefault('bannerInstructions',[])
    paths.append(path)
  if len(paths)<2 or any(np.linalg.norm(local_meters(p,q))>150 for p,q in [(paths[0][0],start),(paths[-1][-1],end)]):
    raise ValueError('Destination too far from routable road')
  return steps, paths


def renderer():
  import numpy as np
  from openpilot.selfdrive.navigation.renderer import MapRenderer

  class LocalRoads(MapRenderer):
    def __init__(self):
      self.archive = db('roads.db')
      self.zoom = 15
      self.roads = lru_cache(maxsize=16)(self._load_roads)

    def prefetch(self, route):
      pass  # Read just the visible tiles from local flash.

    def _load_roads(self,x,y):
      row = self.archive.execute('SELECT data FROM roads WHERE id=?',(x*32768+y,)).fetchone()
      if not row:
        return None
      records = np.frombuffer(zlib.decompress(row[0]),dtype=[('xy','<i4',(4,)),('style','i1'),('level','i1')])
      pts = records['xy'].astype(np.float64) / (1 << 30)
      return pts[:,:2],pts[:,2:],records['style'],records['level'],np.zeros((len(pts),2),bool)
  return LocalRoads()

"""Non-blocking, offroad-only provisioning for the optional Taiwan navigation pack."""
import fcntl
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile

import requests

from openpilot.selfdrive.navigation.tw_offline import ROOT

FILES = (
  ('roads.tar.gz', 'https://github.com/csn5866/openpilot/releases/download/tw-osm-v1/tw-osm-v1.tar.gz',
   190675121, '884690dacad8dea9352d5b4cbce2933fbc87540d59cf8574b3fd558f9864c263'),
  ('runtime.whl', 'https://files.pythonhosted.org/packages/22/24/1d84917eb27c89e077998fddfff2d56c45c558735abfc81fe2f120007913/'
   'pyvalhalla-3.9.3-cp312-abi3-manylinux_2_28_aarch64.whl',
   34904374, 'ae53672819129a7dbe18c097d5413cb35b289503d9d289816431955c652b1cd8'),
)
BLOCK = 1024 * 1024
WORK = ROOT.parent / '.tw-osm-v1-install'
STATUS = WORK / 'status'


def report(text):
  tmp = WORK / 'status.tmp'
  tmp.write_text(text)
  tmp.replace(STATUS)


def digest(path):
  with path.open('rb') as stream:
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(path, url, size, sha):
  have = path.stat().st_size if path.exists() else 0
  if have > size:
    path.unlink()
    have = 0
  if have < size:
    headers = {'Accept-Encoding': 'identity'}
    if have:
      headers['Range'] = f'bytes={have}-'
    with requests.get(url, headers=headers, stream=True, timeout=(10, 30)) as response:
      response.raise_for_status()
      if response.status_code == 200:
        have = 0
      elif response.status_code != 206 or response.headers.get('Content-Range') != f'bytes {have}-{size-1}/{size}':
        raise ValueError('Unexpected download range')
      with path.open('ab' if have else 'wb') as out:
        for chunk in response.iter_content(BLOCK):
          have += len(chunk)
          if have > size:
            raise ValueError('Oversized file')
          out.write(chunk)
          report(('下載圖資' if path.name == 'roads.tar.gz' else '下載算路程式') + f' {100 * have // size}%')
  if have != size:
    raise ValueError('Incomplete download')
  if digest(path) != sha:
    path.unlink()
    raise ValueError('Download checksum mismatch')


def unpack(stage):
  manifest = Path(__file__).with_name('tw_v1.sha256').read_text()
  expected = {name.removeprefix('./'): sha for sha, name in (s.split('  ', 1) for s in manifest.splitlines())}
  if len(expected) != 332:
    raise ValueError('Invalid manifest')

  def write(name, stream):
    if name not in expected or Path(name).is_absolute() or '..' in Path(name).parts:
      raise ValueError('Unexpected file')
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
      shutil.copyfileobj(stream, out, BLOCK)
      out.flush()
      os.fsync(out.fileno())
    if digest(target) != expected.pop(name):
      raise ValueError('File checksum mismatch')

  with tarfile.open(WORK / 'roads.tar.gz', 'r|gz', bufsize=BLOCK) as data:
    for entry in data:
      if not entry.isfile():
        raise ValueError('Non-regular map file')
      write(entry.name, data.extractfile(entry))
  with zipfile.ZipFile(WORK / 'runtime.whl') as wheel:
    for name in list(expected):
      with wheel.open(name) as stream:
        write(name, stream)
  if expected:
    raise ValueError('Missing files')
  (stage / 'SHA256SUMS').write_text(manifest)


def install(parked):
  if (ROOT / 'READY').is_file():
    return
  if ROOT.exists() or ROOT.is_symlink():
    report('偵測到既有圖資目錄，已保留，請檢查')
    return
  if not parked():
    return
  stage = WORK / 'unpacking'
  if stage.exists():
    shutil.rmtree(stage)
  disk = shutil.disk_usage(ROOT.parent)
  if disk.free < max(5 * 1024**3, disk.total // 10) + 1024**3:
    report('剩餘空間不足，暫停安裝圖資')
    return
  for name, url, size, sha in FILES:
    if not parked():
      return
    download(WORK / name, url, size, sha)
  report('驗證台灣圖資與算路程式')
  stage.mkdir()
  unpack(stage)
  subprocess.run([sys.executable, '-IB', '-c',
                  'import sys; sys.path.insert(0,sys.argv[1]); import valhalla; assert valhalla.__version__.startswith("3.9.3")',
                  str(stage)], check=True, timeout=45, cwd=stage)
  if not parked() or ROOT.exists():
    return
  (stage / 'READY').write_text('tw-osm-v1\n')
  for name, *_ in FILES:
    (WORK / name).unlink(missing_ok=True)
  if not parked() or ROOT.exists():
    return
  stage.rename(ROOT)
  fd = os.open(ROOT.parent, os.O_DIRECTORY)
  try:
    os.fsync(fd)
  finally:
    os.close(fd)
  report('台灣離線導航已就緒')


def main():
  from openpilot.common.hardware import HARDWARE
  from openpilot.common.params import Params
  if HARDWARE.get_device_type() != "mici":
    return
  params = Params()

  def parked():
    return params.get_bool('IsOffroad') and not params.get_bool('IsEngaged')

  os.umask(0o077)
  os.nice(10)
  WORK.mkdir(mode=0o700, exist_ok=True)
  if WORK.is_symlink() or WORK.stat().st_uid != os.getuid():
    return
  with (WORK / 'lock').open('a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if platform.machine() != 'aarch64' or sys.version_info < (3,12):
      report('此系統不支援台灣離線圖資')
      return
    wait = 15
    while not (ROOT / 'READY').is_file():
      if parked():
        try:
          install(parked)
        except Exception as exc:
          report(f'圖資安裝暫停，將自動重試（{type(exc).__name__}）')
        if (ROOT / 'READY').is_file():
          return
        time.sleep(wait)
        wait = min(300, wait * 2)
      else:
        time.sleep(3)

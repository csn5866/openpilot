"""Install the bundled mapd TW snapshot once, independently of the navigation pack."""
import hashlib
import os
from pathlib import Path
import shutil
import tarfile
import time

DATA = Path(__file__).with_name("tw_data")
PENDING = Path("/data/.chronos-tw-map-pending")


def request(params, pending=PENDING):
  if params.get("OsmLocationName") is None and params.get("OsmLocal") is None:
    pending.touch(mode=0o600, exist_ok=True)


def verify(offline, data=DATA):
  for line in (data / "official.sha256").read_text().splitlines():
    sha, name = line.split()
    if hashlib.sha256((offline / Path(name).relative_to("offline")).read_bytes()).hexdigest() != sha:
      raise ValueError("TW tile checksum mismatch")


def unpack(stage, data=DATA):
  expected = {name: sha for sha, name in (line.split() for line in (data / "official.sha256").read_text().splitlines())}
  if len(expected) != 192:
    raise ValueError("Incomplete TW manifest")
  for lat in (20, 22, 24):
    with tarfile.open(data / f"{lat}.tar.gz", "r|gz") as archive:
      for item in archive:
        if item.isdir():
          continue
        if not item.isfile() or item.name not in expected or not item.name.startswith(f"offline/{lat}/120/") or ".." in Path(item.name).parts:
          raise ValueError("Unexpected TW tile")
        target = stage / item.name
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.extractfile(item) as src, target.open("xb") as dst:
          shutil.copyfileobj(src, dst)
          dst.flush()
          os.fsync(dst.fileno())
        expected.pop(item.name)
  if expected:
    raise ValueError("Missing TW tiles")
  verify(stage / "offline", data)


def install(params, root, parked, pending=PENDING, data=DATA):
  def changed():
    return (params.get("OsmLocationName") not in (None, "TW") or params.get("OsmLocal") is False or
            params.get_bool("Mapd_ClearCache") or params.get_bool("OsmDbUpdatesCheck"))

  if not pending.exists() or not parked():
    return
  if changed():
    pending.unlink(missing_ok=True)
    return
  root.mkdir(parents=True, exist_ok=True)
  stage = root / ".chronos-tw-stage"
  dest = root / "offline"
  if stage.exists():
    shutil.rmtree(stage)
  if dest.exists() and not (dest / ".chronos-tw").is_file() and any(dest.iterdir()):
    pending.unlink(missing_ok=True)  # leave manually downloaded data intact
    return
  if not (dest / ".chronos-tw").is_file():
    if shutil.disk_usage(root).free < 256 * 1024 * 1024:
      raise OSError("Insufficient space for TW maps")
    stage.mkdir(mode=0o700)
    try:
      unpack(stage, data)
      if not parked() or changed() or not pending.exists():
        return
      (stage / "offline" / ".chronos-tw").touch()
      (stage / "offline").rename(dest)
    finally:
      shutil.rmtree(stage, ignore_errors=True)
  else:
    verify(dest, data)
  if not parked() or changed():
    return
  params.put("OsmLocationName", "TW", block=True)
  params.put("OsmLocationTitle", "Taiwan", block=True)
  params.put("OsmDownloadedDate", str(time.time()), block=True)
  params.put_bool("OsmLocal", True, block=True)
  pending.unlink(missing_ok=True)


def main():
  from openpilot.common.hardware.hw import Paths
  from openpilot.common.params import Params
  from openpilot.common.swaglog import cloudlog

  os.nice(10)
  params = Params()

  def parked():
    return params.get_bool("IsOffroad") and not params.get_bool("IsEngaged")

  while PENDING.exists():
    try:
      install(params, Path(Paths.mapd_root()), parked)
    except (OSError, ValueError, tarfile.TarError, EOFError):
      cloudlog.exception("Could not install bundled Taiwan maps")
      time.sleep(60)
    time.sleep(2)

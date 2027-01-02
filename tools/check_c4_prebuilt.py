"""Use these device-built artifacts only on a matching internal-GPU comma four."""
import hashlib
import sys
from pathlib import Path


def matches(root, sysroot):
  if (sysroot / 'VERSION').read_text().strip() != '18.4':
    return False
  model = sysroot / 'sys/firmware/devicetree/base/model'
  if model.read_bytes().rstrip(b'\x00\n') != b'comma mici':
    return False
  for device in (sysroot / 'sys/bus/usb/devices').glob('*'):
    if (device / 'idVendor').is_file() and int((device / 'idVendor').read_text(), 16) == 0xADD1:
      if int((device / 'idProduct').read_text(), 16) == 1:
        return False
  lines = (root / 'tools/c4-runtime.sha256').read_text().splitlines()
  if len(lines) != 107:
    return False
  for line in lines:
    digest, name = line.split('  ', 1)
    path = root / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
      return False
    with path.open('rb') as f:
      if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
        return False
  return True


if __name__ == '__main__':
  try:
    sys.exit(0 if matches(Path(__file__).resolve().parents[1], Path('/')) else 1)
  except (ValueError, OSError) as exc:
    print(f'Prebuilt unavailable: {exc}', file=sys.stderr)
    sys.exit(1)

from pathlib import Path
import shutil
import tempfile
import unittest

from openpilot.sunnypilot.mapd import tw_seed as seed


class FakeParams(dict):
  def put(self, key, value, block):
    self[key] = value

  put_bool = put
  get_bool = dict.get


class TestTaiwanSeed(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.root = Path(temp.name)
    self.pending = self.root / "pending"
    self.params = FakeParams()

  def install(self, parked=True, data=seed.DATA):
    seed.install(self.params, self.root, lambda: parked, self.pending, data)

  def test_install_resume_delete(self):
    seed.request(self.params, self.pending)
    self.install(False)
    self.assertFalse(self.params)
    self.assertTrue(self.pending.exists())
    self.install()
    self.assertTrue(self.params["OsmLocal"])
    self.assertEqual(self.params["OsmLocationName"], "TW")
    self.assertFalse(self.pending.exists())
    offline = self.root / "offline"
    self.assertEqual(len(list(offline.glob("*/*/*"))), 192)
    self.pending.touch()
    self.params.clear()
    self.install()
    self.assertTrue(self.params["OsmLocal"])
    shutil.rmtree(offline)
    self.params.clear()
    self.install()
    self.assertFalse(offline.exists())

  def test_respect_existing_settings(self):
    for value in ({"OsmLocationName": "JP"}, {"OsmLocal": False}):
      seed.request(FakeParams(value), self.pending)
      self.assertFalse(self.pending.exists())
    seed.request(self.params, self.pending)
    self.params["OsmLocationName"] = "US"
    self.install()
    self.assertEqual(self.params, {"OsmLocationName": "US"})

  def test_missing_and_corrupt(self):
    seed.request(self.params, self.pending)
    manifest = (seed.DATA / "official.sha256").read_text()
    (self.root / "official.sha256").write_text(manifest)
    with self.assertRaises(FileNotFoundError):
      self.install(data=self.root)
    for path in seed.DATA.glob("*.tar.gz"):
      (self.root / path.name).symlink_to(path.resolve())
    (self.root / "official.sha256").write_text("X" + manifest[1:])
    with self.assertRaises(ValueError):
      self.install(data=self.root)
    self.assertTrue(self.pending.exists())
    self.assertFalse(self.params)
    self.assertFalse((self.root / "offline").exists())

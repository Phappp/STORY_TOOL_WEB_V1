import io
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import page_brand as brand
import brand_secret


@unittest.skipUnless(os.name == "nt", "DPAPI requires Windows")
class BrandSecretTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"LOCALAPPDATA": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.target = dict(workspace_id="danmach", uid="100", profile="26", pid="101")

    def test_saved_password_scope_and_rotation(self):
        t = self.target
        value = secrets.token_hex()
        brand_secret.save(t, value)
        self.assertNotIn(value.encode(), brand_secret._path(t).read_bytes())
        self.assertEqual(brand_secret.load(dict(t, pid="102")), value)
        for key in ("workspace_id", "uid", "profile"):
            other = dict(t, **{key: "444"})
            self.assertFalse(brand_secret.exists(other))
            brand_secret._path(other).write_bytes(brand_secret._path(t).read_bytes())
            with self.assertRaises(ValueError):
                brand_secret.load(other)
        brand_secret.save(t, " changed ")
        with self.assertRaises(ValueError):
            brand_secret.save(t, "")
        self.assertEqual(brand_secret.load(t), " changed ")
        brand_secret.forget(t)
        self.assertFalse(brand_secret.exists(t))

    def test_unreadable_secret(self):
        t = self.target
        brand_secret.save(t, "test")
        brand_secret._path(t).write_bytes(b"broken")
        with self.assertRaises(ValueError):
            brand_secret.load(t)
        with self.assertRaises(ValueError):
            brand_secret.save(dict(t, uid=""), "invalid")


class DraftTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = patch.object(brand.paths, "data_dir", return_value=Path(temp.name))
        directory.start()
        self.addCleanup(directory.stop)
        self.t = dict(workspace_id="one", country="DK", binding="a", pid="123", slug="page")
        image = io.BytesIO()
        Image.new("RGB", (200, 200)).save(image, "PNG")
        self.raw = image.getvalue()

    def test_scoped_revisions(self):
        first = brand.save(self.t, "First", self.raw, None)
        second = brand.save(self.t, "Second", self.raw, first)
        with self.assertRaises(ValueError):
            brand.save(self.t, "Stale", self.raw, first)
        for field in ("workspace_id", "country", "binding", "pid"):
            self.assertFalse(brand.history({**self.t, field: "changed"}))
        restored = brand.save(self.t, brand.read(first)["name"], self.raw, second)
        self.assertEqual(brand.read(first), brand.read(restored))

    def test_invalid_upload(self):
        for name, raw in [(" ", self.raw), ("Page", b"not an image")]:
            with self.assertRaises(ValueError):
                brand.save(self.t, name, raw, None)
        self.assertFalse(brand.history(self.t))

    def test_changed_page_blocked(self):
        version = brand.save(self.t, "First", self.raw, None)
        with patch.object(brand, "target", return_value=dict(self.t, profile="new")),                 patch.object(brand.data, "snapshot"), patch.object(brand.data, "run") as run:
            with self.assertRaises(ValueError):
                brand.apply(".", self.t, version, "name")
            run.assert_not_called()

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_data as data
import studio_jobs as jobs


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "manager"
        self.ws = self.base / "test"
        self.db = self.base / "jobs.sqlite"
        self.page = self.root / "pages" / "travel"
        self.meta = {
            "slug": "travel",
            "name": "Travel",
            "fb_uid": "1",
            "page_id": "23",
            "url": "https://facebook.com/23",
        }
        self.write(self.page / "page.json", self.meta)
        self.write(self.root / "config/page-allowlist.json", {"travel": "1"})
        self.write(self.root / "config/profiles.json", {"accounts": [{"fb_uid": "1", "fb_name": "A"}]})
        self.video = self.ws / "story_001/video.mp4"
        self.video.parent.mkdir(parents=True)
        self.video.write_bytes(b"test")
        self.job = jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", 2400, True)

    @staticmethod
    def write(file, obj):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(obj), encoding="utf8")

    def test_missing(self):
        self.assertFalse(data.snapshot(self.ws).pages)
        self.assertTrue(data.snapshot(self.ws).warnings)

    def test_archive_collision(self):
        import stories

        saved = stories.archive_story(self.ws, "story_001")
        self.video.parent.mkdir()
        with self.assertRaises(ValueError):
            data.restore(self.ws, saved.name)
        self.assertTrue(saved.is_dir())
        self.video.parent.rmdir()
        data.restore(self.ws, saved.name)
        self.assertEqual(self.video.read_bytes(), b"test")

    def test_gate_dispatch(self):
        import time

        tools = self.root / "tools"
        tools.mkdir()
        self.write(self.video.parent / "manifest.json", {"category": "travel", "run_id": "demo"})
        (tools / "fbpm.py").write_text(
            """
import json
from pathlib import Path
from contextlib import nullcontext
def now(): return 'test'
def page_meta(slug): return {}
def in_scope(page): return True
def publish_block_reason(folder, post): return Path('block').exists()
def _validate(folder, post): assert post['text']=='caption'
def queue_lock(*args): return nullcontext()
def gpm_session(): return nullcontext()
def write_json(file, post): file.write_text(json.dumps(post))
def post_one(slug,name):
    file = Path('pages') / slug / 'posts' / name / 'post.json'
    doc = json.loads(file.read_text())
    assert doc['source']=='sstorytool' and doc['status']=='ready'
    write_json(file, dict(doc, status='posted', verified=True))
""",
            encoding="utf8",
        )
        (tools / "autopost.py").write_text(
            """
def used_series(): return {}
def posted_today(slug): return 0
def last_post_of_account(owner): return None
def settings(): return dict(account_gap_minutes=3,daily_quota=3)
def _worker_key(page): return 'test'
""",
            encoding="utf8",
        )
        mark = self.root / "block"
        mark.touch()
        with self.assertRaises(data.Blocked):
            jobs.validate_source(self.root, self.job)
        mark.unlink()
        now = int(time.time())
        self.job["at"] = now
        jobs.approve(self.db, self.root, self.job, now - 1)
        self.assertFalse((self.page / "posts").exists())
        jobs.tick(self.db, self.root)
        self.assertEqual(jobs.list_jobs(self.db)[0]["state"], "sent")

    def test_scope(self):
        self.assertTrue(data.snapshot(self.root).pages["travel"]["active"])
        for change in [{"fb_uid": "2"}, {"scope": {"status": "blocked"}}]:
            self.write(self.page / "page.json", dict(self.meta, **change))
            self.assertFalse(data.snapshot(self.root).pages["travel"]["active"])
            with self.assertRaises(ValueError):
                jobs.check(self.root, self.job)

    def test_identity(self):
        self.write(self.page / "page.json", dict(self.meta, page_id="77"))
        with self.assertRaises(ValueError):
            jobs.check(self.root, self.job)

    def test_media(self):
        self.video.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            jobs.check(self.root, self.job)
        with self.assertRaises(ValueError):
            jobs.prepare(self.root, self.ws, "../story_001", "travel", "reel", "x", 2400, False)

    def test_feed(self):
        job = jobs.prepare(self.root, self.ws, "story_001", "travel", "feed", "x", 2400, False)
        jobs.save(self.db, job)
        self.assertEqual(jobs.list_jobs(self.db)[0]["state"], "draft")
        with self.assertRaises(ValueError):
            jobs.approve(self.db, self.root, job, 1200)

    @patch("studio_jobs.validate_source")
    def test_claim(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        with self.assertRaises(ValueError):
            jobs.approve(self.db, self.root, dict(self.job, id="a" * 32), 1200)
        self.assertIsNone(jobs.claim(self.db, 2399))
        self.assertEqual(jobs.claim(self.db, 2400)["id"], self.job["id"])
        self.assertIsNone(jobs.claim(self.db, 2401))
        with self.assertRaises(ValueError):
            jobs.cancel(self.db, self.job["id"])

    @patch("studio_jobs.validate_source")
    def test_missed(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        self.assertIsNone(jobs.claim(self.db, 3000))
        self.assertEqual(jobs.list_jobs(self.db)[0]["state"], "missed")

    @patch("studio_jobs.validate_source")
    def test_cancel(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        jobs.cancel(self.db, self.job["id"])
        self.assertIsNone(jobs.claim(self.db, 2400))

    @patch("studio_jobs.validate_source")
    def test_two_stories_same_page_and_slot(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        other = self.ws / "story_002/video.mp4"
        other.parent.mkdir()
        other.write_bytes(b"other")
        job = jobs.prepare(self.root, self.ws, "story_002", "travel", "reel", "other", 2400, False)
        with self.assertRaises(ValueError):
            jobs.approve(self.db, self.root, job, 1200)

    @patch("studio_jobs.validate_source")
    def test_unknown_outcome_no_second_attempt(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        with (
            patch("studio_jobs.time.time", return_value=2400),
            patch("studio_data.run", side_effect=TimeoutError) as run,
        ):
            jobs.tick(self.db, self.root)
            jobs.tick(self.db, self.root)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(jobs.list_jobs(self.db)[0]["state"], "review")

    def test_source_duplicate(self):
        from studio_gate import identify_series

        video = self.root / "library/series/part1.mp4"
        video.parent.mkdir(parents=True)
        video.write_bytes(b"file")
        self.write(video.parent / "manifest.json", {"run_id": "1234"})
        with self.assertRaises(ValueError):
            identify_series(video, {"uid:1234": []})

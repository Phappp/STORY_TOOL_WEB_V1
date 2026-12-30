import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_data as data
import studio_jobs as jobs
import stories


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
        (self.video.parent / "caption.txt").write_text("caption", encoding="utf8")
        (self.video.parent / "image.png").write_bytes(b"image")
        (self.video.parent / "seo.md").write_text("seo", encoding="utf8")
        self.job = jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", 2400, True)

    @staticmethod
    def write(file, obj):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(obj), encoding="utf8")

    def test_missing(self):
        self.assertFalse(data.snapshot(self.ws).pages)
        self.assertTrue(data.snapshot(self.ws).warnings)

    def test_scan_summary_only_counts_scanned_accounts(self):
        before = data.snapshot(self.root, posts=False)
        self.write(
            self.root / "config/profiles.json",
            {
                "accounts": [
                    {"fb_uid": "1", "fb_name": "A"},
                    {"fb_uid": "2", "browser": "ixbrowser", "scanned_at": "2026-12-30 11:40:21"},
                ]
            },
        )
        self.write(self.root / "pages/beach/page.json", dict(self.meta, slug="beach", fb_uid="2"))
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "beach": "2"})
        after = data.snapshot(self.root, posts=False)
        report = data.scan_report(before, after)
        self.assertEqual(report["added"], ["2"])
        self.assertEqual(report["updated"], [])
        self.assertEqual(report["pages"], ["beach"])
        before.accounts["2"] = dict(after.accounts["2"], scanned_at="2026-12-29 11:40:21")
        report = data.scan_report(before, after)
        self.assertEqual(report["updated"], ["2"])
        self.assertEqual(report["added"], [])
        self.assertFalse(data.scan_report(after, after)["pages"])

    def prepare_remove(self):
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "fbpm.py").write_text(
            "from contextlib import nullcontext\ndef queue_lock(*args): return nullcontext()\n"
            "def now(): return '2026-12-30 12:00:00'\n"
        )
        self.write(
            self.root / "config/profiles.json",
            {
                "custom": "keep",
                "accounts": [{"fb_uid": "1", "fb_name": "A"}, {"fb_uid": "2"}],
            },
        )
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "other": "2"})
        self.write(self.page / "posts/old/post.json", {"status": "posted"})
        return {"version": data.account_version(self.root), "calendar": str(self.db)}

    def test_remove_only_selected_account_keeps_page_and_history(self):
        payload = self.prepare_remove()
        data.run(self.root, ["remove-account", "1"], payload=payload)
        state = data.snapshot(self.root)
        self.assertEqual(list(state.accounts), ["2"])
        self.assertFalse(state.pages["travel"]["active"])
        self.assertEqual(state.posts[0]["status"], "posted")
        self.assertEqual(data.read(self.root / "config/profiles.json")["custom"], "keep")
        self.assertEqual(data.read(self.root / "config/page-allowlist.json"), {"other": "2"})

    def test_remove_fanpage_keeps_account_sibling_page_and_posts(self):
        payload = self.prepare_remove()
        self.write(self.root / "pages/beach/page.json", dict(self.meta, slug="beach", page_id="24"))
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "beach": "1", "other": "2"})
        payload.update(version=data.account_version(self.root), owner="1", page_id="23")
        config = (self.root / "config/profiles.json").read_bytes()
        data.run(self.root, ["remove-fanpage", "travel"], payload=payload)
        state = data.snapshot(self.root)
        self.assertFalse(state.pages["travel"]["active"])
        self.assertTrue(state.pages["beach"]["active"])
        self.assertEqual(state.posts[0]["status"], "posted")
        self.assertEqual((self.root / "config/profiles.json").read_bytes(), config)
        self.assertEqual(
            data.read(self.root / "config/page-allowlist.json"), {"beach": "1", "other": "2"}
        )

    def test_remove_fanpage_checks_identity(self):
        payload = self.prepare_remove()
        payload.update(owner="1", page_id="23")
        self.write(self.page / "page.json", dict(self.meta, page_id="changed"))
        with self.assertRaisesRegex(ValueError, "thay đổi"):
            data.run(self.root, ["remove-fanpage", "travel"], payload=payload)
        self.assertTrue(data.snapshot(self.root).pages["travel"]["active"])

    def test_remove_fanpage_blocks_only_its_own_schedule(self):
        payload = self.prepare_remove()
        self.write(self.root / "pages/beach/page.json", dict(self.meta, slug="beach", page_id="24"))
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "beach": "1"})
        payload.update(version=data.account_version(self.root), owner="1", page_id="23")
        with patch.object(jobs, "validate_source"):
            jobs.approve(self.db, self.root, self.job, 1)
        for state in ("planned", "running"):
            if state == "running":
                jobs.claim(self.db, self.job["at"], self.root)
            with self.assertRaisesRegex(ValueError, "lịch"):
                data.run(self.root, ["remove-fanpage", "travel"], payload=payload)
        data.run(self.root, ["remove-fanpage", "beach"], payload=dict(payload, page_id="24"))
        self.assertTrue(data.snapshot(self.root).pages["travel"]["active"])
        self.assertFalse(data.snapshot(self.root).pages["beach"]["active"])

    def test_remove_many_inactive_pages_moves_them_to_recoverable_trash(self):
        self.prepare_remove()
        old = self.root / "pages" / "old-page"
        self.write(old / "page.json", dict(self.meta, slug="old-page", name="Old Page", page_id="99"))
        self.write(old / "posts" / "saved" / "post.json", {"status": "posted", "text": "history"})
        self.write(self.root / "config/page-allowlist.json", {"travel": "1"})
        payload = {
            "version": data.account_version(self.root),
            "calendar": str(self.db),
            "slugs": ["old-page"],
            "pages": {"old-page": {"fb_uid": "1", "page_id": "99"}},
        }
        data.run(self.root, ["remove-fanpages"], payload=payload)
        self.assertFalse(old.exists())
        self.assertTrue(list((self.root / ".trash/removed-pages").glob("*/posts/saved/post.json")))
        self.assertTrue(data.snapshot(self.root).pages["travel"]["active"])
        self.assertNotIn("old-page", data.snapshot(self.root).pages)

    def test_remove_many_rejects_active_or_changed_pages_before_moving_anything(self):
        self.prepare_remove()
        old = self.root / "pages" / "old-page"
        self.write(old / "page.json", dict(self.meta, slug="old-page", page_id="99"))
        self.write(self.root / "config/page-allowlist.json", {"travel": "1"})
        payload = {
            "version": data.account_version(self.root),
            "calendar": str(self.db),
            "slugs": ["travel", "old-page"],
            "pages": {
                "travel": {"fb_uid": "1", "page_id": "23"},
                "old-page": {"fb_uid": "1", "page_id": "changed"},
            },
        }
        with self.assertRaisesRegex(ValueError, "thay đổi"):
            data.run(self.root, ["remove-fanpages"], payload=payload)
        self.assertTrue(old.exists())
        self.assertTrue(self.page.exists())

    def test_remove_rejects_stale_selection(self):
        payload = self.prepare_remove()
        self.write(self.root / "config/page-allowlist.json", {"other": "2"})
        with self.assertRaisesRegex(ValueError, "thay đổi"):
            data.run(self.root, ["remove-account", "1"], payload=payload)
        self.assertIn("1", data.snapshot(self.root).accounts)

    def test_remove_blocks_pending_jobs(self):
        payload = self.prepare_remove()
        with patch.object(jobs, "validate_source"):
            jobs.approve(self.db, self.root, self.job, 1)
        with self.assertRaisesRegex(ValueError, "lịch"):
            data.run(self.root, ["remove-account", "1"], payload=payload)
        jobs.claim(self.db, self.job["at"], self.root)
        with self.assertRaisesRegex(ValueError, "lịch"):
            data.run(self.root, ["remove-account", "1"], payload=payload)
        self.assertTrue(data.snapshot(self.root).pages["travel"]["active"])

    def test_ix_profiles(self):
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "fbpm.py").write_text(
            """
class Client:
    def profiles(self):
        return [dict(id=i, name='Demo', extra='private') for i in range(1, 301)]
def ix_client(): return Client()
"""
        )
        profiles = json.loads(data.run(self.root, ["ix-profiles"]))
        self.assertEqual(len(profiles), 300)
        self.assertEqual(profiles[-1], {"id": 300, "name": "Demo"})

    def test_ix_scan_errors(self):
        with patch("studio_data.subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "Không quét thành công profile ixBrowser nào."
            run.return_value.stdout = "UID private đã gắn profile khác. Dùng ix-link để chuyển."
            with self.assertRaisesRegex(ValueError, "Liên kết hồ sơ") as caught:
                data.run(self.root, ["scan", "--ixbrowser"])
            self.assertNotIn("private", str(caught.exception))
            run.return_value.stdout = "ixBrowser 42 — FB_NETWORK: ERR_CONNECTION_RESET"
            with self.assertRaisesRegex(ValueError, "ERR_CONNECTION_RESET.*proxy"):
                data.run(self.root, ["scan", "--ixbrowser"])
            run.return_value.stderr = "FB_NETWORK: ERR_TUNNEL_CONNECTION_FAILED"
            with self.assertRaisesRegex(ValueError, "ERR_TUNNEL_CONNECTION_FAILED"):
                data.run(self.root, ["ix-check", "--profile", "42", "--facebook"])
            run.return_value.stderr = "IX_API: connection error"
            with self.assertRaisesRegex(ValueError, "Local API"):
                data.run(self.root, ["ix-profiles"])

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
        (tools / "notify.py").write_text("def posted(*args,**kwargs): pass")
        (tools / "fbpm.py").write_text(
            """
import json
from pathlib import Path
from contextlib import nullcontext
WARMUP_VIDEO = Path("absent")
def now(): return '2026-01-01 10:00:00'
def page_meta(slug): return {}
def in_scope(page): return not Path("block").exists()
def is_crosspost(folder, post): return False
def _validate(folder, post):
    assert post['text']=='caption' and post["source"]=="sstorytool"
    assert Path(post["video"]).name=="video.mp4" and "series" not in post
    return {"type":"reel","video":post["video"]}
def _target(slug): return {"page_id":"23"}
def caption_rank(*args): return {"need":1}
def marker_of(text): return text
def queue_lock(*args): return nullcontext()
def gpm_session(): return nullcontext()
def profile_of(slug): return slug
def _remember_page_id(*args): pass
def log(*args): pass
def set_status(folder,post,status,**extra):
    post.update(status=status,**extra)
    (folder/"post.json").write_text(json.dumps(post))
def harness(params,profile):
    assert profile=="travel" and params["action"]=="post" and params["page_id"]=="23"
    assert params["ai_label"] and Path(params["video"]).read_bytes()==b"test"
    return {"verified":True,"url":"https://example.org/post"}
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

    def test_manager_contract(self):
        # Only copy source code. No real Page, credentials, browser or original config.
        import shutil

        native = data.manager() / "tools"
        if not (native / "fbpm.py").exists():
            self.skipTest("FBPageManager not installed")
        tools = self.root / "tools"
        tools.mkdir()
        for script in ("fbpm.py", "page_scope.py", "ixbrowser.py", "auto_repost.py"):
            shutil.copyfile(native / script, tools / script)
        jobs.validate_source(self.root, self.job)
        self.assertFalse((self.page / "posts").exists())
        with self.assertRaises(data.Blocked):
            data.run(self.root, ["post", str(self.db)], gate=True, payload=self.job)
        self.assertFalse((self.page / "posts").exists())
        post = {
            "slug": "travel",
            "source": "sstorytool",
            "folder": "original",
            "type": "reel",
            "status": "posted",
            "verified": True,
        }
        self.assertTrue(jobs.repost_reason(data.snapshot(self.root), post, self.root))
        from datetime import datetime, timedelta

        now = datetime.now(jobs.VN)
        post.update(
            posted_at=(now - timedelta(days=14)).isoformat(),
            followup={"views": 35000, "last_check": now.isoformat()},
        )
        self.assertEqual(jobs.repost_reason(data.snapshot(self.root), post, self.root), "")

    @patch("studio_jobs.validate_source")
    def test_approval_matches_job_and_install(self, validate):
        jobs.approve(self.db, self.root, self.job, 1200)
        self.assertFalse(jobs.approved(self.db, self.job))
        self.assertIsNone(jobs.claim(self.db, 3000, self.ws))
        claimed = jobs.claim(self.db, 2400, self.root)
        self.assertTrue(jobs.approved(self.db, claimed))
        self.assertFalse(jobs.approved(self.db, dict(claimed, caption="unexpected")))

    def test_followup_only_verified_storytool(self):
        from unittest.mock import MagicMock

        import studio_ops

        fbpm = MagicMock()
        autopost = MagicMock()
        autopost.settings.return_value = {"followup_threshold": {}}
        folder = self.page / "posts" / ("studio-" + self.job["id"])
        post = {
            "story_id": "story_001",
            "source": "sstorytool",
            "type": "reel",
            "status": "posted",
            "verified": True,
            "followup": {"status": "metrics"},
        }
        self.write(folder / "post.json", post)
        autopost.tracked_posts.return_value = [
            (folder, post),
            (folder, dict(post, source="other")),
            (folder, dict(post, verified=False)),
        ]
        fbpm._target.return_value = {}
        fbpm.harness.return_value = {
            "items": [{"key": folder.name, "found": True, "views": 100, "comments": 5}]
        }
        studio_ops.follow(fbpm, autopost, self.root, "travel", True)
        items = fbpm.harness.call_args.args[0]["items"]
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["read_only"])
        fbpm.write_json.assert_not_called()
        studio_ops.follow(fbpm, autopost, self.root, "travel", False)
        self.assertEqual(post["followup"]["views"], 100)
        fbpm.write_json.assert_called_once()
        autopost.followup_result.assert_not_called()
        autopost.queue_repost.assert_not_called()

    def test_scheduler_contract(self):
        from types import SimpleNamespace

        import studio_worker

        with patch(
            "studio_worker.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=b"Ready")
        ) as run:
            self.assertEqual(studio_worker.task("status", self.root, self.db), "Ready")
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["SST_MINUTES"], "1")
            studio_worker.task("start", self.root, self.db, "travel", "1")
            other = run.call_args.kwargs["env"]
            self.assertNotEqual(env["SST_TASK_NAME"], other["SST_TASK_NAME"])
            self.assertEqual(other["SST_MINUTES"], "60")
        with patch("studio_data.run") as run:
            with self.assertRaises(ValueError):
                studio_worker.run(self.root, self.db, "travel", "2")
            run.assert_not_called()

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

    def test_reel_requires_every_story_step(self):
        expected = {"caption.txt": "B1", "image.png": "B2", "seo.md": "B3", "video.mp4": "B4"}
        for name in expected:
            path = self.video.parent / name
            data = path.read_bytes() if path.suffix == ".png" else path.read_text(encoding="utf8")
            path.unlink()
            ready, reason = jobs.reel_readiness(self.ws, "story_001")
            self.assertFalse(ready)
            self.assertIn(expected[name], reason)
            if path.suffix == ".png":
                path.write_bytes(data)
            elif path.suffix == ".mp4":
                path.write_bytes(b"test")
            else:
                path.write_text(data, encoding="utf8")

    def test_refused_step_is_not_reel_ready(self):
        story = stories.load_story(self.ws, "story_001")
        story["b1"] = {"state": "refused"}
        stories.save_story(self.ws, "story_001", story)
        ready, reason = jobs.reel_readiness(self.ws, "story_001")
        self.assertFalse(ready)
        self.assertIn("B1", reason)

    def test_feed(self):
        with self.assertRaises(ValueError):
            jobs.prepare(self.root, self.ws, "story_001", "travel", "feed", "x", 2400, False)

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

    def test_legacy_source_rejected(self):
        with self.assertRaises(ValueError):
            jobs.check(self.root, dict(self.job, source=str(self.video)))

    @patch("studio_jobs.validate_source")
    def test_batch_rolls_back_on_duplicate(self, validate):
        duplicate = dict(self.job, id="c" * 32, at=9999)
        with self.assertRaises(ValueError):
            jobs.approve_many(self.db, self.root, [self.job, duplicate], 1200)
        self.assertEqual(jobs.list_jobs(self.db), [])

    def test_quota_and_gap(self):
        from datetime import datetime

        from studio_gate import limits

        s = data.snapshot(self.root)
        s.posts.append(
            {"slug": "travel", "folder": "test", "status": "posted", "posted_at": "2026-01-01 10:00:00"}
        )
        with self.assertRaises(ValueError):
            limits(s, self.job, datetime(2026, 1, 1, 10, 1))
        s.settings["daily_quota"] = 1
        with self.assertRaises(ValueError):
            limits(s, self.job, datetime(2026, 1, 1, 11))
        limits(s, self.job, datetime(2026, 1, 2, 10))

    @patch.dict("os.environ", FB_GRAPH_VERSION="v99.0", FB_PAGE_TOKEN_23="mock")
    def test_page_api(self):
        import httpx
        import studio_graph

        requests = []

        def send(req):
            self.assertEqual(req.headers["authorization"], "Bearer mock")
            self.assertNotIn("mock", str(req.url))
            requests.append(req.url.path)
            if req.url.path.endswith("/me"):
                return httpx.Response(200, json={"id": "23"})
            if req.method == "POST":
                self.assertIn(b"content", req.content)
                return httpx.Response(200, json={"id": "23_22", "post_id": "23_22"})
            return httpx.Response(
                200,
                json={"id": "23_22", "from": {"id": "23"}, "permalink_url": "https://example.org/22"},
            )

        with self.assertRaises(ValueError):
            jobs.prepare(self.root, self.ws, "story_001", "travel", "photo", "content", 3000, False)
        self.assertEqual(requests, [])
        jobs.check(self.root, self.job)

    @patch.dict("os.environ", FB_GRAPH_VERSION="v99.0", FB_PAGE_TOKEN_23="mock")
    def test_page_token_mismatch_never_submits(self):
        import httpx
        import studio_graph

        def send(req):
            self.assertEqual(req.method, "GET")
            return httpx.Response(200, json={"id": "24"})

        with self.assertRaises(ValueError):
            studio_graph.publish(dict(self.job, kind="feed"), None, httpx.MockTransport(send))

    def test_reconciliation_needs_same_story(self):
        file = self.page / "posts" / ("studio-" + self.job["id"]) / "post.json"
        self.write(
            file,
            {
                "status": "posted",
                "source": "sstorytool",
                "story_id": "story_999",
                "verified": True,
                "digest": self.job["digest"],
            },
        )
        self.assertFalse(jobs.reconcile(self.db, self.root, self.job))

    def test_slots(self):
        from datetime import datetime

        from studio_catalog import slots

        pages = [self.meta, dict(self.meta, slug="books")]
        times = list(slots(datetime(2026, 1, 1, 10, tzinfo=jobs.VN), 1, pages, 4, 1, 3, []))
        self.assertEqual([k for k, _ in times], ["travel", "books"] * 2)
        self.assertEqual(times[1][1] - times[0][1], 180)
        self.assertEqual(times[2][1] - times[0][1], 86400)

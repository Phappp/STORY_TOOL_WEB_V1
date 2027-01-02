import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import studio_data as data
import studio_cta as cta
import studio_daily as daily
import studio_cleanup as cleanup
import studio_jobs as jobs
import stories
import workspace_country as country


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for store in (patch.dict("os.environ", FB_TOOL_HOME=str(self.base / "home")), patch("paths._home", None)):
            store.start()
            self.addCleanup(store.stop)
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
        self.assign_pages([self.meta])
        self.job = jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", 2400, True)

    def assign_pages(self, pages, active=True):
        return country.configure(self.ws, "Poland", "PL", "Polski", active, pages, country.registry()["revision"])

    def test_transfer_needs_fresh_approval_and_invalidates_existing_slots(self):
        from studio_planning import profiles

        second = self.base / "Germany"
        second.mkdir()
        old = country.get(self.ws)
        dest = daily.targets(data.snapshot(self.root), ["travel"])
        at = datetime(2026, 1, 1, 10, tzinfo=jobs.VN).timestamp()
        with patch("studio_daily.time.time", return_value=at - 120):
            daily.configure(self.db, self.root, self.ws, dest, ["10:00"], False)
        alias = dict(self.meta, slug="another-slug", fb_uid="2")
        args = second, "Germany", "DE", "Deutsch", True, [alias], country.registry()["revision"]
        with self.assertRaisesRegex(ValueError, "xác nhận"):
            country.configure(*args)
        self.assertTrue(country.allowed(country.get(self.ws), alias))
        target = country.configure(*args, transfers={country.page_key(alias): old["workspace_id"]})
        self.assertFalse(profiles(data.snapshot(self.root), country.get(self.ws)))
        self.assertTrue(country.allowed(target, self.meta))
        with self.assertRaises(ValueError):
            jobs.check(self.root, self.job)
        with self.assertRaises(ValueError):
            jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", at, False)
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            country.configure(*args)
        country.configure(self.ws, "PL", "PL", "Polski", True, [alias], country.registry()["revision"],
                          transfers={country.page_key(alias): target["workspace_id"]})
        with self.assertRaisesRegex(ValueError, "Liên kết"):
            jobs.check(self.root, self.job)
        self.assertFalse(country.post_allowed(self.job, self.meta))
        self.assertIsNone(daily.claim_due(self.db, self.root, at))
        self.assertIn("Liên kết", daily.current(self.db, self.root, self.ws)["last"]["note"])

    def test_country_on_generated_assets_and_copied_story(self):
        import io
        import shutil
        import steps
        from studio_planning import catalog
        sid = stories.create_story(self.ws, input_text="Script")["id"]
        stories.save_step_text(self.ws, sid, "b1", "Caption")
        stories.save_step_text(self.ws, sid, "b3", "Article")
        stories.save_image(self.ws, sid, self.video.parent / "image.png")
        stories.save_video(self.ws, sid, io.BytesIO(b"new reel"))
        stories.update_story(self.ws, sid, web_publish={"state": "done"})
        story = stories.load_story(self.ws, sid)
        for k in ("b1", "b2", "b3", "b4", "web_publish"):
            self.assertEqual(story[k]["origin"], story["origin"])
        self.assertEqual(story["origin"]["country"], "PL")
        self.assertIn("Polski", steps.step_prompt("b1", {"caption_prompt": "Test"}, stories.post_view(self.ws, sid)))
        self.assertEqual(stories.step_text(self.ws, sid, "b1"), "Caption")
        second = self.base / "same_country"
        shutil.copytree(self.ws, second)
        self.assign_pages([])
        country.configure(second, "Poland 2", "PL", "Polski", True, [self.meta], country.registry()["revision"])
        self.assertFalse(any(i["state"] == "ready" for i in catalog(second, [])))
        with self.assertRaisesRegex(ValueError, "không thuộc"):
            jobs.prepare(self.root, second, sid, "travel", "reel", "Caption", 100, False)

    def test_daily_only_uses_remaining_linked_pages(self):
        other = dict(self.meta, slug="sea", page_id="42", url="https://facebook.com/42")
        self.write(self.root / "pages/sea/page.json", other)
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "sea": "1"})
        self.assign_pages([self.meta, other])
        pages = daily.targets(data.snapshot(self.root), ["travel", "sea"])
        stamp = datetime(2026, 1, 1, 9, tzinfo=jobs.VN).timestamp()
        with patch("studio_daily.time.time", return_value=stamp - 120):
            daily.configure(self.db, self.root, self.ws, pages, ["09:00"], False)
        remaining = pages[1]
        self.assign_pages([remaining])
        job = daily.claim_due(self.db, self.root, stamp)
        self.assertEqual(job["slug"], remaining["slug"])
        self.assertEqual(job["origin"]["country"], "PL")
        self.assertFalse(country.post_allowed(job, pages[0]))

    def test_page_id_aliases_and_rejected_mixed_media(self):
        for alias in ("https://www.facebook.com/profile.php?id=23", "https://facebook.com/23/"):
            self.assertEqual(country.page_key({"url": alias}), country.page_key(self.meta))
        file = self.video.parent / "story.json"
        story = data.read(file)
        story["b4"] = {"origin": dict(story["origin"], country="DE")}
        self.write(file, story)
        with self.assertRaisesRegex(ValueError, "B4"):
            jobs.check(self.root, self.job)

    def test_paused_unlinked_and_unconfigured_never_post(self):
        self.assign_pages([self.meta], active=False)
        with self.assertRaises(ValueError):
            jobs.check(self.root, self.job)
        self.assign_pages([])
        with self.assertRaises(ValueError):
            jobs.check(self.root, self.job)
        with self.assertRaises(ValueError):
            country.authorization(self.base / "unconfigured", self.meta)
        with self.assertRaises(ValueError):
            country.configure(self.ws, "USA", "US", "English", True, [], country.registry()["revision"])
        self.assertEqual(country.get(self.ws)["country"], "PL")

    @staticmethod
    def write(file, obj):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(obj), encoding="utf8")

    def test_missing(self):
        self.assertFalse(data.snapshot(self.ws).pages)
        self.assertTrue(data.snapshot(self.ws).warnings)

    def cleanup_fixture(self):
        now = datetime.now(jobs.VN).replace(microsecond=0)
        self.write(self.root / "config/settings.json",
                   {"repost_threshold": {"views": 20000, "comments": 10, "mode": "any"}})
        rules = patch.object(jobs, "repost_rules")
        fake = rules.start().return_value
        self.addCleanup(rules.stop)
        fake.parse_time.side_effect = lambda v: datetime.fromisoformat(v) if v else None
        fake.metrics.side_effect = lambda p: (p["followup"].get("views"),
                                             fake.parse_time(p["followup"].get("last_check")), "views")
        fake.page_settings.return_value = ("WAREHOUSE", {"min_views": 10000, "metrics_max_age_minutes": 60})
        post = dict(self.job, story_id="story_001", type="reel", status="posted", verified=True,
                    text="caption", posted_at=(now - cleanup.AGE).isoformat(),
                    followup=dict(last_check=now.isoformat(), views=12000, comments=2))
        file = self.page / "posts" / ("studio-" + self.job["id"]) / "post.json"
        self.write(file, post)
        return now, file, post

    def test_cleanup_time_threshold_and_freshness(self):
        now, file, p = self.cleanup_fixture()
        def reason(at=now):
            self.write(file, p)
            return cleanup.preview(self.db, self.root, self.ws, at)[1][0]["reason"]
        self.assertTrue(reason(now - timedelta(seconds=1)))
        self.assertFalse(reason())
        self.assertTrue(reason(now + timedelta(minutes=61)))
        for change in (dict(views=None), dict(comments=None), dict(comments=10), dict(views=20000),
                       dict(last_check=None), dict(last_check=(now - timedelta(seconds=1)).isoformat())):
            with self.subTest(change=change), patch.dict(p["followup"], change):
                self.assertTrue(reason())
        self.write(self.root / "config/settings.json",
                   {"repost_threshold": {"views": 20000, "comments": 10, "mode": "all"}})
        p["followup"]["comments"] = 10
        self.assertFalse(reason())
        p["followup"]["views"] = 20000
        self.assertTrue(reason())
        self.assertTrue(self.video.exists())

    def test_cleanup_prior_peak_and_other_posts(self):
        import studio_views
        from contextlib import closing
        now, file, post = self.cleanup_fixture()
        other = file.parents[1] / "second/post.json"
        def held():
            return cleanup.preview(self.db, self.root, self.ws, now)[1][0]["reason"]
        self.write(other, dict(post, verified=False))
        self.assertTrue(held())
        self.write(other, dict(post, posted_at=now.isoformat()))
        self.assertTrue(held())
        self.write(other, dict(post, workspace=str(self.base / "elsewhere")))
        self.assertFalse(held())
        with closing(studio_views.connect()) as db:
            with db:
                db.execute("INSERT INTO samples VALUES(?,?,?,?,?)",
                           ("travel", file.parent.name, studio_views.stamp(now), 30000, 0))
        self.assertTrue(held())

    def test_cleanup_rechecks_before_deleting(self):
        now, file, post = self.cleanup_fixture()
        args = self.db, self.root, self.ws
        cleanup.configure(*args, True)
        rule = cleanup.current(*args)
        item = cleanup.preview(*args, now)[1][0]
        self.assertFalse(item["reason"])
        self.write(file, dict(post, verified=False))
        self.assertFalse(cleanup._remove(*args, rule, item))
        self.write(file, post)
        self.video.write_bytes(b"edit")
        self.assertFalse(cleanup._remove(*args, rule, item))
        self.video.write_bytes(b"test")
        jobs.save(self.db, self.job)
        self.assertFalse(cleanup._remove(*args, rule, item))
        jobs.cancel(self.db, self.job["id"])
        cleanup.configure(*args, False)
        self.assertFalse(cleanup._remove(*args, rule, item))
        self.assertTrue(self.video.exists())

    def test_cleanup_scheduler_opt_in_permanent_and_id_not_reused(self):
        now, file, post = self.cleanup_fixture()
        args = self.db, self.root, self.ws
        cleanup.preview(*args)
        jobs.tick(self.db, self.root)
        self.assertTrue(self.video.exists())
        cleanup.configure(*args, True)
        jobs.tick(self.db, self.root)
        self.assertTrue(self.video.exists())
        due = cleanup.current(*args)["due"]
        with patch("studio_cleanup.time.time", return_value=due):
            jobs.tick(self.db, self.root)
        self.assertFalse(self.video.parent.exists())
        self.assertFalse((self.ws / ".trash").exists())
        self.assertTrue(file.exists())
        self.assertIn("Đã xóa 1", cleanup.current(*args)["result"])
        self.assertEqual(stories.create_story(self.ws)["id"], "story_002")

    def test_cleanup_protects_unknown_files_and_unresolved_schedules(self):
        now, file, post = self.cleanup_fixture()
        def held():
            return cleanup.preview(self.db, self.root, self.ws, now)[1][0]["reason"]
        note = self.video.parent / "my-notes.txt"
        note.write_text("keep")
        self.assertTrue(held())
        note.unlink()
        jobs._insert(self.db, self.job, "missed")
        self.assertTrue(held())
        jobs._insert(self.db, dict(self.job, id="retry", at=self.job["at"] + 600), "sent")
        self.assertFalse(held())
        jobs._insert(self.db, dict(self.job, id="unknown"), "review")
        self.assertTrue(held())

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
    assert params["first_comment"]=="Read more\\nhttps://example.org/blog"
    return {"verified":True,"url":"https://example.org/post","first_comment_done":True}
""",
            encoding="utf8",
        )
        mark = self.root / "block"
        mark.touch()
        with self.assertRaises(data.Blocked):
            jobs.validate_source(self.root, self.job)
        mark.unlink()
        cta.save(self.ws, "Read more")
        stories.update_story(self.ws, "story_001", link="https://example.org/blog")
        self.job = jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", 2400, True)
        now = int(time.time())
        self.job["at"] = now
        jobs.approve(self.db, self.root, self.job, now - 1)
        self.assertFalse((self.page / "posts").exists())
        jobs.tick(self.db, self.root)
        self.assertEqual(jobs.list_jobs(self.db)[0]["state"], "sent")
        self.assertEqual((self.video.parent / "tap2.txt").read_text(encoding="utf8"), self.job["comment"])
        saved = data.read(self.page / "posts" / ("studio-" + self.job["id"]) / "post.json")
        self.assertEqual(saved["followup"]["status"], "metrics")
        self.assertEqual(saved["origin"]["country"], "PL")
        self.assertEqual(saved["followup"]["origin"], saved["origin"])
        self.assertFalse(saved["followup"]["full_url"])

    def test_workspace_cta_and_stock(self):
        from studio_catalog import catalog

        def state(schedule=()):
            return catalog(self.ws, schedule)[0]["state"]

        self.assertEqual(state(), "ready")
        for status in ("planned", "running", "review", "sent"):
            self.assertEqual(state([dict(self.job, state=status)]), status)
        self.assertEqual(state([dict(self.job, state="cancelled")]), "ready")
        cta.save(self.ws, "Læs mere 👇\nLæs her\nLæs mere 👇")
        self.assertEqual(cta.choices(self.ws), ["Læs mere 👇", "Læs her"])
        self.assertEqual(cta.choices(self.root), [])
        self.assertEqual(state(), "incomplete")
        stories.update_story(self.ws, "story_001", link="https://example.org/one")
        self.assertEqual(state(), "ready")
        pool = []
        draws = [cta.comment(self.ws, "story_001", remaining=pool).splitlines()[0] for _ in range(4)]
        self.assertCountEqual(draws[:2], cta.choices(self.ws))
        self.assertCountEqual(draws[2:], cta.choices(self.ws))
        with patch("studio_cta.random.choice", return_value="Læs her"):
            job = jobs.prepare(self.root, self.ws, "story_001", "travel", "reel", "caption", 2400, True)
        self.assertEqual(job["comment"], "Læs her\nhttps://example.org/one")
        self.assertFalse((self.video.parent / "tap2.txt").exists())
        cta.persist(self.ws, "story_001", job["comment"])
        self.assertEqual(cta.comment(self.ws, "story_001"), job["comment"])
        stories.update_story(self.ws, "story_001", link="https://example.org/changed")
        with self.assertRaisesRegex(ValueError, "đổi link"):
            jobs.check(self.root, job)
        stories.update_story(self.ws, "story_001", status="posted")
        self.assertEqual(state(), "sent")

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
        stories.create_story(self.ws)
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

    def test_slots_rotate_profiles_and_skip_full_pages(self):
        from datetime import datetime
        from studio_catalog import slots

        start = datetime(2026, 2, 15, 10, tzinfo=jobs.VN)
        pages = [dict(self.meta, slug=slug, fb_uid=uid, chrome_profile={"ixbrowser_id": uid})
                 for slug, uid in [("a", "1"), ("b", "1"), ("c", "2"), ("d", "2")]]
        plan = list(slots(start, 1, pages, 4, 1, 4, []))
        self.assertEqual([slug for slug, _ in plan], ["a", "c", "b", "d"])
        self.assertEqual([int(at - start.timestamp()) for _, at in plan], [0, 60, 240, 300])
        prior = dict(slug="a", state="planned", owner="1", at=int(start.timestamp()) - 3600)
        plan = list(slots(start, 15, pages, 4, 1, 4, [prior]))
        self.assertEqual([slug for slug, _ in plan], ["b", "c", "d", "a"])
        self.assertEqual(plan[-1][1] - start.timestamp(), 86400)

    def test_daily_times_and_midnight(self):
        now = datetime(2026, 1, 1, 21, 15, tzinfo=jobs.VN)
        times = daily.times(["8:25", "23:00", "08:25", "00:00"])
        self.assertEqual(times, ["00:00", "08:25", "23:00"])
        self.assertEqual([d.strftime("%d %H:%M") for d in daily.upcoming(times, now)],
                         ["01 23:00", "02 00:00", "02 08:25"])
        for bad in ("24:00", "19:60", "9am", "8:1"):
            with self.assertRaises(ValueError):
                daily.times([bad])

    def test_daily_dispatch_once_and_rotate(self):
        import shutil
        shutil.copytree(self.video.parent, self.ws / "story_002")
        (self.ws / "story_002/video.mp4").write_bytes(b"second")
        other = dict(self.meta, slug="sea", fb_uid="2", page_id="42", url="https://example.org/42")
        self.assign_pages([self.meta, other])
        self.write(self.root / "pages/sea/page.json", other)
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "sea": "2"})
        self.write(self.root / "config/profiles.json", {"accounts": [{"fb_uid": "1"}, {"fb_uid": "2"}]})
        pages = daily.targets(data.snapshot(self.root), ["travel", "sea"])
        start = datetime(2026, 1, 1, 8, 30, tzinfo=jobs.VN).timestamp()
        with patch("studio_daily.time.time", return_value=start - 70):
            daily.configure(self.db, self.root, self.ws, pages, ["08:30", "16:00"], False)
        dispatched = []

        def manager(root, args, *, payload, **kwargs):
            if args[0] == "post":
                dispatched.append((payload["slug"], payload["sid"], payload["ai"],
                                   jobs.approved(self.db, payload)))
                self.write(root / "pages" / payload["slug"] / "posts" / ("studio-" + payload["id"]) / "post.json",
                           dict(source="sstorytool", story_id=payload["sid"], digest=payload["digest"],
                                status="posted", verified=True))

        with patch("studio_data.run", side_effect=manager):
            for delta in (60, 86400 + 5, 86400 + 15, 86400 + 27000, 172800):
                with patch("studio_jobs.time.time", return_value=start + delta):
                    jobs.tick(self.db, self.root)
        self.assertEqual(dispatched, [(pages[0]["slug"], "story_001", False, True),
                                      (pages[1]["slug"], "story_002", False, True)])
        self.assertEqual([j["state"] for j in jobs.list_jobs(self.db)], ["sent", "sent"])
        self.assertIn("Không còn Reel", daily.current(self.db, self.root, self.ws)["last"]["note"])

    def test_daily_slot_fans_out_to_every_selected_page(self):
        import shutil
        shutil.copytree(self.video.parent, self.ws / "story_002")
        (self.ws / "story_002/video.mp4").write_bytes(b"second")
        other = dict(self.meta, slug="sea", name="Sea", fb_uid="2", page_id="42", url="https://example.org/42")
        self.write(self.root / "pages/sea/page.json", other)
        self.write(self.root / "config/page-allowlist.json", {"travel": "1", "sea": "2"})
        self.write(self.root / "config/profiles.json", {"accounts": [{"fb_uid": "1"}, {"fb_uid": "2"}]})
        self.assign_pages([self.meta, other])
        pages = daily.targets(data.snapshot(self.root), ["travel", "sea"])
        start = datetime(2026, 1, 1, 8, 30, tzinfo=jobs.VN).timestamp()
        with patch("studio_daily.time.time", return_value=start - 70):
            daily.configure(self.db, self.root, self.ws, pages, ["08:30"], False)
        first = daily.claim_due(self.db, self.root, start + 86400 + 5)
        scheduled = jobs.list_jobs(self.db)
        self.assertEqual(first["sid"], "story_001")
        self.assertEqual({j["slug"] for j in scheduled}, {"travel", "sea"})
        self.assertEqual({j["sid"] for j in scheduled}, {"story_001", "story_002"})
        self.assertEqual({j["state"] for j in scheduled}, {"running", "planned"})
        self.assertEqual(daily.current(self.db, self.root, self.ws)["last"]["count"], 2)

    def test_daily_progress_counts_recovery_once(self):
        first = dict(id="a", at=100, state="sent", daily_batch="slot")
        late = dict(id="b", at=160, state="missed", daily_batch="slot")
        retry = dict(id="c", at=600, state="running", daily_batch="retry", retry_of="b")
        self.assertEqual(daily.batch_progress([retry, late, first], "a"), [first, retry])

    def test_daily_serial_uploads_keep_all_ten_pages_in_window(self):
        start = int(datetime(2026, 12, 31, 18, tzinfo=jobs.VN).timestamp())
        batch = [dict(owner="1", at=start + 60*i) for i in range(10)]
        settings = dict(account_gap_minutes=1)
        end = daily.batch_deadline(start, ["18:00", "23:00"], batch, settings)
        self.assertEqual(end, start + 59*60)
        for i, item in enumerate(batch):
            job = dict(self.job, id=str(i), **item, sid=f"story_{i}", slug=f"page{i}",
                       digest=str(i), daily_deadline=end, daily_slot=True)
            jobs._insert(self.db, job, "planned")
        for i in range(10):
            claimed = jobs.claim(self.db, start + i*210, self.root)
            self.assertEqual(claimed["id"], str(i))
            jobs.finish(self.db, str(i), "sent")
        self.assertEqual(daily.batch_deadline(start, ["18:25"], batch, settings), start + 1499)
        self.assertEqual(daily.slot_end(start + 5*3600, ["18:00", "23:00"]), start + 6*3600)

    def test_daily_respects_page_quota_and_account_rest(self):
        snap = data.snapshot(self.root)
        snap.settings.update(daily_quota=1, account_gap_minutes=5)
        rule = dict(destinations=daily.targets(snap, ["travel"]))
        now = datetime(2026, 1, 1, 9, tzinfo=jobs.VN).timestamp()
        busy = dict(state="sent", at=now - 240, owner="1", slug="elsewhere")
        self.assertIsNone(daily.pick_page(rule, snap, [busy], now))
        self.assertIsNotNone(daily.pick_page(rule, snap, [busy], now + 60))
        busy["slug"] = "travel"
        self.assertIsNone(daily.pick_page(rule, snap, [busy], now + 60))
        self.assertIsNotNone(daily.pick_page(rule, snap, [busy], now + 86400))

    def test_daily_waits_for_blog_when_cta_enabled(self):
        pages = daily.targets(data.snapshot(self.root), ["travel"])
        stamp = datetime(2026, 1, 1, 9, tzinfo=jobs.VN).timestamp()
        cta.save(self.ws, "Læs mere")
        with patch("studio_daily.time.time", return_value=stamp - 120):
            daily.configure(self.db, self.root, self.ws, pages, ["09:00", "11:00"], False)
        self.assertIsNone(daily.claim_due(self.db, self.root, stamp))
        stories.update_story(self.ws, "story_001", link="https://example.org/article")
        job = daily.claim_due(self.db, self.root, stamp + 7200)
        self.assertEqual(job["comment"], "Læs mere\nhttps://example.org/article")
        self.assertFalse(job["ai"])

    def test_daily_pause_binding_and_race(self):
        from concurrent.futures import ThreadPoolExecutor
        pages = daily.targets(data.snapshot(self.root), ["travel"])
        stamp = datetime(2026, 1, 1, 9, tzinfo=jobs.VN).timestamp()
        args = self.db, self.root, self.ws, pages, ["09:00"], True
        with patch("studio_daily.time.time", return_value=stamp):
            daily.configure(*args)
        self.assertIsNone(daily.claim_due(self.db, self.root, stamp))
        self.write(self.page / "page.json", dict(self.meta, page_id="999"))
        self.assertIsNone(daily.claim_due(self.db, self.root, stamp + 86400))
        self.write(self.page / "page.json", self.meta)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: daily.claim_due(self.db, self.root, stamp + 172800), range(2)))
        self.assertEqual(sum(bool(j) for j in results), 1)
        self.assertTrue(next(j for j in results if j)["ai"])
        rule = daily.current(self.db, self.root, self.ws)
        daily.configure(*args, version=rule["version"], enabled=False)
        with self.assertRaises(ValueError):
            daily.configure(*args, version=rule["version"])
        self.assertIsNone(daily.claim_due(self.db, self.root, stamp + 259200))
        self.assertFalse(daily.current(self.db, self.root, self.ws)["enabled"])

    def test_stock_read_during_windows_replace(self):
        import os
        target = self.base / "preview.json"
        locked = PermissionError("file busy")
        locked.winerror = 5
        replace = os.replace
        calls = []

        def replace_after_read(src, dst):
            calls.append(dst)
            if len(calls) == 1:
                raise locked
            return replace(src, dst)

        with patch("stories.os.replace", side_effect=replace_after_read):
            stories._write_json(target, {"value": 1})
        self.assertEqual(calls, [target, target])
        self.assertEqual(data.read(target), {"value": 1})
        with patch("stories.os.replace", side_effect=PermissionError("read only")) as failed:
            with self.assertRaises(PermissionError):
                stories._write_json(target, {"value": 2})
            failed.assert_called_once()
        self.assertEqual(data.read(target), {"value": 1})

    def test_reel_list_keeps_workspace_and_excludes_incomplete(self):
        import studio_reels as reels
        snap = data.snapshot(self.root)
        ready = dict(sid="story_003", state="ready", caption="Ready")
        items = [dict(ready, sid="story_001"), dict(ready, state="incomplete", sid="story_004"), ready]
        schedule = [dict(self.job, state="planned"), dict(self.job, state="planned", workspace="elsewhere")]
        post = dict(slug="travel", story_id="story_002", live_text="Live", folder="post")
        rows = reels.post_items(self.ws, items, schedule, [(datetime.now(jobs.VN), post)], snap, country.get(self.ws))
        self.assertEqual([(r["sid"], r["state"]) for r in rows],
                         [("story_001", "planned"), ("story_002", "posted"), ("story_003", "ready")])
        self.assertEqual(rows[1]["caption"], "Live")
        self.assertIn("reel-empty", reels.cover(self.ws, "story_001"))

    def test_week_only_local_published_posts(self):
        from studio_catalog import week_posts
        now = datetime(2026, 1, 10, 9, tzinfo=jobs.VN)
        snapshot = data.snapshot(self.root)
        base = dict(workspace=str(self.ws.resolve()), source="sstorytool", status="posted", posted_at=str(now))
        snapshot.posts.extend([dict(base, posted_at=str(now - timedelta(seconds=seconds)))
                               for seconds in (604800, 604801, -1, 0)])
        snapshot.posts.extend([dict(base, status="failed"), dict(base, workspace="elsewhere"),
                               dict(base, source="other"), dict(base, posted_at=None)])
        self.assertEqual([t for t, _ in week_posts(snapshot, self.ws, now)], [now, now - timedelta(days=7)])

    def test_multi_profile_batch_dispatch_once(self):
        import shutil
        from datetime import datetime
        from studio_catalog import slots

        pages = []
        for uid in ("1", "2"):
            slug = "page-" + uid
            page = dict(self.meta, slug=slug, fb_uid=uid, page_id=uid, url="https://example.org/" + uid,
                        chrome_profile={"ixbrowser_id": int(uid)})
            pages.append(page)
            self.write(self.root / "pages" / slug / "page.json", page)
        self.write(self.root / "config/page-allowlist.json", {p["slug"]: p["fb_uid"] for p in pages})
        self.assign_pages(pages)
        self.write(self.root / "config/profiles.json", {"accounts": [
            dict(fb_uid=uid, browser="ixbrowser", ixbrowser_id=int(uid)) for uid in ("1", "2")
        ]})
        shutil.copytree(self.video.parent, self.ws / "story_002")
        (self.ws / "story_002/video.mp4").write_bytes(b"second")
        start = datetime(2026, 1, 1, 10, tzinfo=jobs.VN)
        batch = []
        for n, (slug, at) in enumerate(slots(start, 15, pages, 2, 3, 1, []), 1):
            job = jobs.prepare(self.root, self.ws, f"story_{n:03}", slug, "reel", "caption", at, True)
            job["batch_profile"] = jobs.profile_key(pages[n - 1])
            batch.append(job)
        dispatched = []

        def fake_manager(root, args, *, gate, payload, timeout=1800):
            self.assertTrue(gate)
            if args[0] == "check":
                return
            self.assertEqual(args[0], "post")
            self.assertTrue(jobs.approved(self.db, payload))
            dispatched.append((payload["sid"], payload["slug"], payload["batch_profile"]))
            self.write(root / "pages" / payload["slug"] / "posts" / ("studio-" + payload["id"]) / "post.json",
                       dict(source="sstorytool", story_id=payload["sid"], digest=payload["digest"],
                            status="posted", verified=True))

        with patch("studio_data.run", side_effect=fake_manager):
            jobs.approve_many(self.db, self.root, batch, start.timestamp() - 60)
            for job in batch:
                with patch("studio_jobs.time.time", return_value=job["at"]):
                    jobs.tick(self.db, self.root)
                    jobs.tick(self.db, self.root)
        self.assertEqual(dispatched, [
            ("story_001", "page-1", "ixbrowser:1"), ("story_002", "page-2", "ixbrowser:2"),
        ])
        self.assertEqual([j["state"] for j in jobs.list_jobs(self.db)], ["sent", "sent"])

    def test_page_profile_mapping_and_approval_binding(self):
        from studio_catalog import profiles

        original = dict(self.meta, chrome_profile={"ixbrowser_id": 7})
        self.write(self.page / "page.json", original)
        snap = data.snapshot(self.root)
        snap.accounts["1"].update(browser="ixbrowser", ixbrowser_id="7")
        snap.pages["disabled"] = dict(snap.pages["travel"], autopost=False)
        snap.pages["other"] = dict(snap.pages["travel"], chrome_profile={"ixbrowser_id": 8})
        self.assertEqual(profiles(snap)["ixbrowser:7"]["pages"], ["travel"])
        job = dict(self.job, batch_profile="ixbrowser:7")
        jobs.check(self.root, job)
        for change in ({"autopost": False}, {"chrome_profile": {"ixbrowser_id": 11}}):
            self.write(self.page / "page.json", dict(original, **change))
            with self.assertRaisesRegex(ValueError, "Autopost"):
                jobs.check(self.root, job)

    def test_real_post_replaces_planned_time_for_quota(self):
        from studio_catalog import reservations

        snap = data.snapshot(self.root)
        snap.posts.append(dict(slug="travel", folder="studio-" + self.job["id"], status="posted",
                               posted_at="2026-02-15 10:05:00"))
        reserved = reservations(snap, [dict(self.job, state="sent")])
        self.assertEqual(len(reserved), 1)
        self.assertNotEqual(reserved[0]["at"], self.job["at"])

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import db
import grid_actions as ga
import grid_b5
import grid_pipeline as pipeline
import grid_runner as gr
import grid_utilities
import news_runner as news
import stories


class PipelineTest(unittest.TestCase):
    site = "https://mock.invalid"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []
        self.setup = {
            "ffmpeg": {"found": True},
            "collection": "demo",
            "files": ["track.wav"],
            "missing": False,
        }
        self.publisher = news.NewsRunner(self.publish)
        self.addCleanup(self.publisher.stop)
        for mock in (
            patch.object(db, "DATA_DIR", self.root),
            patch.object(db, "DB_PATH", self.root / "test.db"),
            patch.object(stories, "current", return_value=self.root),
            patch.object(ga, "audio_setup", return_value=self.setup),
            patch.object(news, "RUNNER", self.publisher),
            patch("news_sites.load", return_value=[{"url": self.site}]),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        conn = db.connect()
        db.add_provider(conn, "demo", "codex_cli", "", "", "")
        db.save_preset(conn, None, "demo", "", "caption", "picture", "", "article", "", None)
        conn.close()
        self.prefs = {"providers": {s: ["demo"] for s in stories.STEPS}}
        ga.save_prefs(self.root, self.prefs)
        self.sid = stories.create_story(self.root, input_text="Original")["id"]
        self.runner = gr.Runner(self.execute)
        self.addCleanup(self.runner.stop)
        self.worker = grid_utilities.Utilities(self.runner)

    def publish(self, root, sid, site, kind, on_stage, headed, image_source):
        self.calls.append("published")
        url = site + "/" + sid
        stories.update_story(root, sid, link=url, web_publish={"state": "done", "url": url})
        return url

    def execute(self, event, root):
        sid = event["id"]
        if event.get("auto_source"):
            self.calls.append("b0")
            stories.save_input(root, sid, "Original")
            return []
        if not pipeline.claim(root, event):
            return []
        step = event["auto_run"][1]
        self.calls.append(step)
        if step in ("b1", "b3"):
            stories.save_step_text(root, sid, step, "AI text")
        elif step == "b2":
            (root / sid / "image.png").write_bytes(b"image")
        elif step == "b4":
            (root / sid / "video.mp4").write_bytes(b"video")
        else:
            self.publisher.publish_b5(root, sid, event["ticket"])
        return []

    def tick(self):
        self.worker.tick(self.root)
        result = pipeline.tick(self.root, self.worker.auto_ids, self.runner)
        end = time.monotonic() + 4
        while self.runner.snapshot()["busy"] and time.monotonic() < end:
            time.sleep(0.01)
        self.assertFalse(self.runner.snapshot()["busy"])
        return result

    def test_automatic_from_source_through_publish_once(self):
        stories.save_input(self.root, self.sid, "")
        stories.update_story(self.root, self.sid, source="https://www.facebook.com/test/posts/123")
        pipeline.enroll(self.root, self.sid)
        grid_b5.configure(self.root, self.site, "")
        for _ in range(8):
            self.tick()
        self.assertEqual(self.calls, ["b0", "b1", "b2", "b3", "b4", "b5", "published"])
        self.assertTrue(stories.load_story(self.root, self.sid)["link"])

    def test_b0_done_without_refs_gets_one_repair_candidate(self):
        url = "https://www.facebook.com/test/posts/repair"
        caption = "Caption đã trích trước đó"
        stories.save_input(self.root, self.sid, caption)
        stories.update_story(
            self.root,
            self.sid,
            source=url,
            b0={
                "state": stories.DONE,
                "url": url,
                "input_hash": ga.steps.text_hash(caption),
                "refs": 0,
            },
        )
        story = stories.load_story(self.root, self.sid)
        self.assertEqual(grid_utilities.source_for(self.root, self.sid, story), url)
        self.assertTrue(grid_utilities.one_time_b0_repair(self.root, self.sid, story))
        grid_utilities.mark_b0_repair(self.root, self.sid)
        story = stories.load_story(self.root, self.sid)
        self.assertFalse(grid_utilities.one_time_b0_repair(self.root, self.sid, story))

    def test_create_during_pause_resume_after_restart_and_skip_finished_steps(self):
        grid_b5.configure(self.root, self.site, "")
        prefs = ga.load_prefs(self.root)
        self.assertFalse(ga.save_prefs(self.root, dict(prefs, auto_tools=False)))
        new = stories.create_story(self.root, input_text="During pause")["id"]
        pipeline.enroll(self.root, new)
        self.tick()
        self.assertEqual(self.calls, [])
        # A failed resume write must leave the previous pause and B5 settings intact.
        with patch("stories.os.replace", side_effect=PermissionError("busy")):
            self.assertTrue(ga.save_prefs(self.root, prefs))
        self.assertFalse(pipeline.enabled(self.root))
        self.assertEqual(grid_b5.config(self.root), prefs["b5"])
        self.assertFalse(ga.save_prefs(self.root, prefs))
        self.tick()
        self.assertEqual(self.calls, ["b1"])
        ga.save_prefs(self.root, dict(prefs, auto_tools=False))
        self.worker = grid_utilities.Utilities(self.runner)
        self.tick()
        self.assertEqual(self.calls, ["b1"])
        ga.save_prefs(self.root, prefs)
        for _ in range(6):
            self.tick()
        self.assertEqual(self.calls, ["b1", "b2", "b3", "b4", "b5", "published"])
        self.assertFalse(stories.load_story(self.root, self.sid).get("auto_run"))
        self.assertTrue(stories.load_story(self.root, new).get("link"))

    def test_backfill_current_workspace_only(self):
        skipped = []
        for fields in (dict(link="https://mock.invalid/already"), dict(web_publish={"state":"saving"}),
                       dict(status="posted"), dict(queued=False), dict(auto_attempts={"b1": 1}),
                       dict(origin={"workspace_id": "another", "country": "PL", "language": "pl"})):
            sid = stories.create_story(self.root, input_text="Skip")["id"]
            stories.update_story(self.root, sid, **fields)
            skipped.append(sid)
        self.worker.tick(self.root)
        self.assertTrue(pipeline.enable_drafts(self.root, "old"))
        self.assertFalse(pipeline.enable_drafts(self.root, ""))
        settings = ga.load_prefs(self.root)
        ga.save_prefs(self.root, dict(settings, auto_tools=False))
        self.tick()
        self.assertEqual(self.calls, [])
        ga.save_prefs(self.root, settings)
        self.assertEqual(self.tick()["remaining"], 1)
        self.assertEqual(self.calls, ["b1"])
        self.assertFalse(any(stories.load_story(self.root, x).get("auto_run") for x in skipped))
        self.worker = grid_utilities.Utilities(self.runner)
        self.tick()
        self.assertEqual(self.calls, ["b1", "b2", "b3"])

    def test_quota_pauses_provider_only_then_resumes_once(self):
        pipeline.enroll(self.root, self.sid)
        story = stories.load_story(self.root, self.sid)
        event = {"id": self.sid, "auto_run": (story["auto_run"], "b1")}
        self.assertTrue(pipeline.claim(self.root, event))
        stories.set_step_state(self.root, self.sid, "b1", stories.ERROR,
                               detail="Codex CLI đã hết hạn mức.", provider="demo", updated_at=time.time()-120)
        another = stories.create_story(self.root, input_text="Other")["id"]
        pipeline.enroll(self.root, another)
        live = {"source": "LIVE", "windows": [{"used": 100, "resets_at": time.time()+500}]}
        with patch.object(pipeline, "_quota_checks", {}), patch.object(
                pipeline.providers, "codex_usage", return_value=live) as usage:
            status = self.tick()
            self.assertIn("hạn mức", str(status["waiting"]))
            self.assertEqual(status["retries"], {self.sid: {"b1": live["windows"][0]["resets_at"] + 10}})
            self.tick()
            self.assertEqual(self.calls, [])
            usage.assert_called_once()
            pipeline._quota_checks.clear()
            usage.return_value = {"source":"CACHED", "windows":[{"used":5}]}
            self.tick()
            self.assertEqual(self.calls, [])
            checked, due = pipeline._quota_checks["demo"]
            pipeline._quota_checks["demo"] = (checked-601, due)
            usage.return_value = {"source":"LIVE", "windows":[{"used":5}]}
            self.tick()
            self.assertEqual(self.calls, ["b1", "b1"])
            self.tick()
            self.assertEqual(self.calls.count("b1"), 2)

    def test_logout_blocks_new_ai_dispatch(self):
        pipeline.enroll(self.root, self.sid)
        stories.set_step_state(self.root, self.sid, "b1", stories.ERROR,
                               detail="Codex CLI exit 1: Not logged in", provider="demo")
        other = stories.create_story(self.root, input_text="Other")["id"]
        pipeline.enroll(self.root, other)
        with patch.object(pipeline, "_login_checks", {}), patch.object(
                pipeline, "_logged_in", return_value=False) as check:
            self.assertIn("Đăng nhập lại demo", self.tick()["waiting"])
            self.tick()
            check.assert_called_once()
            self.assertFalse(self.calls)

    def test_error_scan_rechecks_before_releasing_only_failed_steps(self):
        pipeline.enroll(self.root, self.sid)
        self.tick()
        for step in ("b2", "b3"):
            stories.set_step_state(self.root, self.sid, step, stories.ERROR, detail="Not logged in")
        stories.update_story(self.root, self.sid, auto_attempts={"b1": 1, "b2": 2, "b3": 3})
        plan = pipeline.scan_errors(self.root, self.runner)
        self.assertEqual(plan[self.sid][1], ["b2", "b3"])
        self.assertEqual(stories.states(self.root, self.sid)["b2"], stories.ERROR)
        with patch.object(pipeline.providers, "_codex_login_state", return_value=(False, "")):
            conn = db.connect()
            self.assertIn("đăng nhập", pipeline.login_problem(ga.build_ctx(conn, self.root), plan))
            conn.close()
        stories.save_step_text(self.root, self.sid, "b3", "Saved SEO")
        self.assertEqual(pipeline.release_errors(self.root, self.runner, plan), 0)
        plan = pipeline.scan_errors(self.root, self.runner)
        self.assertEqual(pipeline.release_errors(self.root, self.runner, plan), 1)
        self.assertEqual(pipeline.release_errors(self.root, self.runner, plan), 0)
        self.tick()
        self.assertEqual(self.calls, ["b1", "b2"])
        self.assertEqual(stories.step_text(self.root, self.sid, "b3"), "Saved SEO")

    def test_error_scan_releases_stale_pending_step(self):
        pipeline.enroll(self.root, self.sid)
        stories.save_step_text(self.root, self.sid, "b1", "Caption")
        stories.save_step_text(self.root, self.sid, "b3", "SEO")
        stale = time.time() - pipeline.STALE_RETRY_SECONDS - 1
        stories.set_step_state(self.root, self.sid, "b2", stories.PENDING, updated_at=stale)
        stories.update_story(self.root, self.sid, auto_attempts={"b2": stale})

        plan = pipeline.scan_errors(self.root, self.runner)

        self.assertEqual(plan[self.sid][1], ["b2"])
        self.assertEqual(pipeline.release_errors(self.root, self.runner, plan), 1)
        self.assertNotIn("b2", stories.load_story(self.root, self.sid).get("auto_attempts", {}))

    def test_error_scan_releases_recent_pending_attempt(self):
        pipeline.enroll(self.root, self.sid)
        stories.save_step_text(self.root, self.sid, "b1", "Caption")
        stories.save_step_text(self.root, self.sid, "b3", "SEO")
        recent = time.time()
        stories.set_step_state(self.root, self.sid, "b2", stories.PENDING, updated_at=recent)
        stories.update_story(
            self.root,
            self.sid,
            auto_attempts={"b2": recent},
            b2={"state": stories.PENDING, "detail": "", "blocked": {
                "provider": "demo", "kind": "codex_cli", "reason": "old failure"
            }},
        )

        plan = pipeline.scan_errors(self.root, self.runner)

        self.assertEqual(plan[self.sid][1], ["b2"])
        self.assertEqual(pipeline.release_errors(self.root, self.runner, plan), 1)
        self.assertNotIn("blocked", stories.load_story(self.root, self.sid)["b2"])

    def test_one_click_retry_respects_pause_and_website(self):
        pipeline.enroll(self.root, self.sid)
        stories.update_story(self.root, self.sid, auto_attempts={"b1": 1})
        stories.set_step_state(self.root, self.sid, "b1", stories.ERROR, detail="Not logged in")
        conn = db.connect()
        ctx = ga.build_ctx(conn, self.root)
        conn.close()
        with patch.object(pipeline, "_logged_in", return_value=True):
            self.assertIn("đã đổi", pipeline.scan_and_retry(ctx, self.runner, "old"))
            ga.set_pipeline_enabled(self.root, False)
            self.assertIn("tạm dừng", pipeline.scan_and_retry(ctx, self.runner, ""))
            ga.set_pipeline_enabled(self.root, True)
            self.assertIn("1/1", pipeline.scan_and_retry(ctx, self.runner, ""))
            self.assertIn("Không có", pipeline.scan_and_retry(ctx, self.runner, ""))
        self.tick()
        self.assertEqual(self.calls, ["b1"])

    def test_resume_uses_one_scheduler_including_b5(self):
        pipeline.enroll(self.root, self.sid)
        grid_b5.configure(self.root, self.site, "")
        self.assertFalse(ga.set_pipeline_enabled(self.root, False))
        self.tick()
        self.assertFalse(self.worker.status(self.root)["enabled"])
        self.assertEqual(self.calls, [])
        self.assertFalse(ga.set_pipeline_enabled(self.root, True))
        self.assertTrue(self.worker.status(self.root)["enabled"])
        self.assertFalse(ga.load_prefs(self.root)["auto_tools"])
        for _ in range(6):
            self.tick()
        self.assertEqual(self.calls, ["b1", "b2", "b3", "b4", "b5", "published"])

    def test_old_drafts_and_removed_rows(self):
        self.tick()
        self.assertFalse(pipeline.enroll(self.root, self.sid, 1))
        self.assertTrue(pipeline.enroll(self.root, self.sid))
        stories.update_story(self.root, self.sid, queued=False, queued_at=None)
        self.assertFalse(pipeline.enroll(self.root, self.sid))
        self.tick()
        stories.update_story(self.root, self.sid, queued=True, queued_at=time.time())
        self.tick()
        self.assertEqual(self.calls, [])

    def test_pause_configuration_recovery_and_legacy_website(self):
        pipeline.enroll(self.root, self.sid)
        ga.save_prefs(self.root, {"auto_tools": False})
        self.tick()
        ga.save_prefs(self.root, {})
        self.assertIn("b1", self.tick()["needs"])
        self.assertEqual(self.calls, [])
        self.prefs["b5"] = {"site": self.site, "version": "old"}
        ga.save_prefs(self.root, self.prefs)
        self.setup["files"] = []
        for _ in range(3):
            self.tick()
        self.assertEqual(self.calls, ["b1", "b2", "b3"])
        self.setup["files"] = ["track.wav"]
        self.tick()
        self.assertIn("b5", self.tick()["needs"])
        self.assertEqual(self.calls[-1], "b4")
        grid_b5.configure(self.root, self.site, "old")
        self.tick()
        self.assertEqual(self.calls[-1], "published")

    def test_no_retry_after_interruption_or_duplicate_claim(self):
        pipeline.enroll(self.root, self.sid)
        token = stories.load_story(self.root, self.sid)["auto_run"]
        event = {"id": self.sid, "auto_run": (token, "b1")}
        with patch.object(stories, "current", return_value=self.root / "other"):
            self.assertFalse(pipeline.claim(self.root, event))
        self.assertTrue(pipeline.claim(self.root, event))
        self.assertFalse(pipeline.claim(self.root, event))
        self.worker = grid_utilities.Utilities(self.runner)
        self.assertIn("Kiểm tra B1", self.tick()["waiting"])
        self.assertEqual(self.calls, [])

    def test_video_removed_before_publish(self):
        pipeline.enroll(self.root, self.sid)
        for _ in range(3):
            self.tick()
        grid_b5.configure(self.root, self.site, "")
        version = grid_b5.config(self.root)["version"]
        ticket = grid_b5.plan(self.root, [self.sid], version, automatic=True)[self.sid]
        (self.root / self.sid / "video.mp4").unlink()
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertNotIn("published", self.calls)

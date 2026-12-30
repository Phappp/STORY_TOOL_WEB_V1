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

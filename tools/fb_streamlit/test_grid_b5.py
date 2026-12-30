import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import grid_b5 as b5
import grid_runner as gr
import news_runner as news
import stories


class B5Test(unittest.TestCase):
    site = "https://news.invalid"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.published = []
        self.publisher = news.NewsRunner(self.publish)
        self.addCleanup(self.publisher.stop)
        for p in (
            patch.object(news, "RUNNER", self.publisher),
            patch("news_sites.load", return_value=[{"url": self.site}]),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.sid = self.new()
        self.assertFalse(b5.plan(self.root, [self.sid], ""))
        b5.configure(self.root, self.site, "")
        self.version = b5.config(self.root)["version"]

    def new(self):
        sid = stories.create_story(self.root)["id"]
        stories.update_story(self.root, sid, queued=True, queued_at=time.time())
        stories.save_step_text(self.root, sid, "b1", "Sample caption")
        stories.save_step_text(self.root, sid, "b3", "Sample article")
        (self.root / sid / "image.png").write_bytes(b"demo")
        return sid

    def publish(self, root, sid, site, kind, on_stage, headed, image_source):
        self.published.append((sid, site, kind, image_source))
        url = site + "/" + sid
        stories.update_story(root, sid, link=url, web_publish={"state": "done", "url": url})
        return url

    def plan(self, *ids):
        return b5.plan(self.root, list(ids or [self.sid]), self.version)

    def test_only_queued_unpublished_and_current_config(self):
        ids = [self.new() for _ in range(7)]
        stories.update_story(self.root, ids[0], queued=False)
        stories.update_story(self.root, ids[1], link=self.site)
        for sid, state in zip(ids[2:], ["done", "saving", "needs_review", "error", "ready"]):
            stories.update_story(self.root, sid, web_publish={"state": state})
        self.assertEqual(list(self.plan(*ids, self.sid)), [self.sid])
        self.assertEqual(b5.plan(self.root, [self.sid], "wrong"), {})
        self.assertEqual(
            gr.job_for({"source": "run_step", "step": "b5", "id": self.sid}, self.root)[0], []
        )

    def test_recheck_before_publish(self):
        for changes in (
            {"queued": False},
            {"queued_at": 2},
            {"created_at": 1},
            {"link": self.site},
            {"web_publish": {"state": "needs_review"}},
        ):
            sid = self.new()
            ticket = self.plan(sid)[sid]
            stories.update_story(self.root, sid, **changes)
            self.publisher.publish_b5(self.root, sid, ticket)
        ticket = self.plan()[self.sid]
        with patch("news_sites.load", return_value=[]):
            self.publisher.publish_b5(self.root, self.sid, ticket)
        b5.configure(self.root, "", self.version)
        b5.configure(self.root, self.site, "")
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertEqual(self.published, [])

    def test_bad_materials_skip(self):
        ticket = self.plan()[self.sid]
        for step in ("b1", "b3"):
            stories.save_step_text(self.root, self.sid, step, "I cannot write that.")
            self.publisher.publish_b5(self.root, self.sid, ticket)
            stories.save_step_text(self.root, self.sid, step, "Sample")
        (self.root / self.sid / "image.png").unlink()
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertEqual(self.published, [])

    def test_stop_cancels_waiting_tickets(self):
        self.publisher.cancel()
        old = self.plan()[self.sid]
        self.publisher.cancel()
        self.publisher.publish_b5(self.root, self.sid, old)
        self.assertEqual(self.published, [])
        self.publisher.publish_b5(self.root, self.sid, self.plan()[self.sid])
        self.assertEqual(len(self.published), 1)

    def test_pipeline_waits_then_publishes_once_including_already_ready_rows(self):
        sid = self.sid
        second = self.new()
        third = self.new()
        tickets = self.plan(sid, second, third)
        (self.root / sid / "seo.md").unlink()
        (self.root / sid / "image.png").unlink()
        log = []
        release = threading.Event()

        def execute(event, root):
            key = event["id"]
            action = event.get("step", event["source"])
            if action == "b2":
                release.wait(2)
                (root / key / "image.png").write_bytes(b"demo")
            if action == "b3":
                stories.save_step_text(root, key, "b3", "Ready")
                release.set()
            log.append((key, action))
            if action == "b5_publish":
                self.publisher.publish_b5(root, key, event["ticket"])
            return []

        runner = gr.Runner(
            execute, claim=lambda root, key, step, busy: ("" if step in busy else step, "")
        )
        self.addCleanup(runner.stop)
        job = gr.Job(
            {"source": "batch_run"},
            self.root,
            list(tickets),
            list(gr.ALL_STEPS),
            b4={sid: "", third: ""},
            b5=tickets,
        )
        runner.submit(job)
        deadline = time.monotonic() + 6
        while runner.snapshot()["busy"] and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(runner.snapshot()["busy"])
        for step in ("b2", "b3"):
            self.assertLess(log.index((sid, step)), log.index((sid, "b4_merge")))
        for key in (sid, third):
            self.assertLess(log.index((key, "b4_merge")), log.index((key, "b5_publish")))
        self.assertCountEqual(self.published, [(i, self.site, "publish", "b2") for i in tickets])
        self.assertFalse(self.plan(*tickets))
        self.publisher.publish_b5(self.root, sid, tickets[sid])
        self.assertEqual(len(self.published), 3)

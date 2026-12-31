import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import grid_actions as ga
import grid_runner as gr
import steps
import stories


class UtilityTest(unittest.TestCase):
    def setUp(self):
        from grid_utilities import Utilities

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runner = gr.Runner(lambda event, root: [])
        self.addCleanup(self.runner.stop)
        self.worker = Utilities(self.runner)
        self.ctx = ga.Ctx(self.root, {}, {})
        self.sid = stories.create_story(self.root)["id"]
        self.url = "https://www.facebook.com/example/posts/123"

    def test_new_content_without_open_dialog(self):
        self.worker.tick(self.root)
        other = stories.create_story(self.root)["id"]
        src = self.root / "photo.jpg"
        src.write_bytes(b"same image")
        stories.save_ref(self.root, other, src, url="https://example.org/img")
        stories.save_ref(self.root, self.sid, src)
        for step in ("b1", "b3"):
            stories.save_step_text(self.root, self.sid, step, "I cannot write that.")
        caption = self.root / self.sid / "caption.txt"
        mtime = caption.stat().st_mtime_ns
        self.worker.tick(self.root)
        self.assertEqual(stories.ref_manifest(self.root, self.sid)[0]["url"], "https://example.org/img")
        self.assertEqual(caption.stat().st_mtime_ns, mtime)
        for step in ("b1", "b3"):
            self.assertEqual(stories.load_story(self.root, self.sid)[step]["state"], stories.REFUSED)
        with patch.object(ga, "scan_ref_urls", wraps=ga.scan_ref_urls) as scan:
            self.worker.tick(self.root)
            self.worker.tick(self.root)
            self.assertLessEqual(scan.call_count, 1)

    def test_b0_retries_are_bounded_and_manual_input_is_safe(self):
        stories.update_story(self.root, self.sid, source=self.url)
        manual = stories.create_story(self.root, input_text="keep")["id"]
        stories.update_story(self.root, manual, source=self.url)
        with patch.object(self.runner, "submit", return_value="ok") as submit:
            self.worker.tick(self.root, now=100)
            self.assertEqual(submit.call_args.args[0].ids, [self.sid])
            steps.set_b0(self.root, self.sid, state=stories.ERROR, url=self.url)
            self.worker.tick(self.root, now=101)
            self.assertEqual(submit.call_count, 1)
            for now in (200, 700, 1800, 5000):
                self.worker.tick(self.root, now=now)
            self.assertEqual(submit.call_count, 3)
            stories.update_story(self.root, self.sid, source=self.url + "4")
            self.worker.tick(self.root, now=5100)
            self.assertEqual(submit.call_count, 4)

    def test_pause_and_workspace_switch(self):
        stories.update_story(self.root, self.sid, source=self.url)
        with patch.object(self.runner, "submit", return_value="ok") as submit:
            self.runner.pause()
            self.worker.tick(self.root)
            self.runner.resume()
            ga.save_prefs(self.root, {"auto_tools": False})
            self.worker.tick(self.root)
            submit.assert_not_called()
            with tempfile.TemporaryDirectory() as other:
                root = Path(other)
                sid = stories.create_story(root)["id"]
                stories.update_story(root, sid, source=self.url)
                self.worker.tick(root)
                self.assertEqual(submit.call_args.args[0].root, root)

    def test_completed_caption_without_photo_gets_one_repair(self):
        stories.update_story(self.root, self.sid, source=self.url)
        stories.save_input(self.root, self.sid, "existing")
        steps.set_b0(
            self.root, self.sid, state=stories.DONE, url=self.url, input_hash=steps.text_hash("existing")
        )
        with patch.object(self.runner, "submit", return_value="ok") as submit:
            self.worker.tick(self.root)
            submit.assert_called_once()
            self.assertTrue(stories.load_story(self.root, self.sid)["b0"]["auto_repair_once"])
            self.worker.tick(self.root)
            submit.assert_called_once()
            stories.save_input(self.root, self.sid, "")
            self.worker.tick(self.root)
            submit.assert_called_once()

    def test_edit_during_extraction_wins(self):
        def extract(url):
            ga.save_b0_caption(self.ctx, self.sid, "My edit")
            return {"caption": "stale"}

        steps.run_b0(self.root, self.sid, self.url, extract=extract)
        self.assertEqual(stories.input_text(self.root, self.sid), "My edit")

    def test_missing_download_retries_only_when_image_was_expected(self):
        stories.update_story(self.root, self.sid, source=self.url)
        steps.run_b0(
            self.root,
            self.sid,
            self.url,
            extract=lambda _: {"caption": "downloaded", "images": [{"url": "photo"}]},
            download=lambda _: self.root / "missing.jpg",
        )
        with patch.object(self.runner, "submit", return_value="ok") as submit:
            self.worker.tick(self.root)
            submit.assert_called_once()

    def test_bad_text_file_does_not_block_other_stories(self):
        stories.save_step_text(self.root, self.sid, "b1", "Text")
        (self.root / self.sid / "caption.txt").write_bytes(b"\xff")
        other = stories.create_story(self.root)["id"]
        stories.save_step_text(self.root, other, "b3", "I cannot write that.")
        self.worker.tick(self.root)
        self.assertEqual(stories.load_story(self.root, other)["b3"]["state"], stories.REFUSED)

    def test_partial_image_retry_only_downloads_failures_and_keeps_metadata(self):
        src = self.root / "image.jpg"
        src.write_bytes(b"ok")
        result = {
            "caption": "post",
            "title": "title",
            "method": "og",
            "images": [{"url": "one"}, {"url": "two"}],
        }
        steps.run_b0(
            self.root,
            self.sid,
            self.url,
            extract=lambda _: result,
            download=lambda url: src if url == "one" else self.root / "missing",
        )
        calls = []
        steps.run_b0(
            self.root,
            self.sid,
            self.url,
            extract=lambda _: self.fail("unexpected extract"),
            download=lambda url: calls.append(url) or src,
        )
        self.assertEqual(calls, ["two"])
        block = stories.load_story(self.root, self.sid)["b0"]
        self.assertEqual(block["title"], "title")
        self.assertEqual(block["refs"], 2)
        self.assertNotIn("pending", block)

    def test_stale_running_b0_recovers_without_another_file_change(self):
        stories.update_story(self.root, self.sid, source=self.url)
        steps.set_b0(self.root, self.sid, state=stories.RUNNING)
        with patch.object(self.runner, "submit", return_value="ok") as submit:
            self.worker.tick(self.root)
            submit.assert_not_called()
            with patch("grid_actions.time.time", return_value=9000000000):
                self.worker.tick(self.root)
            submit.assert_called_once()

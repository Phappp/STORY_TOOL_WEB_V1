import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import grid_actions as ga
import stories


class QueueAudioTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ctx = ga.Ctx(self.root, {}, {})
        self.files = [self.root / "a.mp3", self.root / "b.mp3"]
        self.enterContext(patch.object(ga.audio, "files", return_value=self.files))
        self.enterContext(patch.object(ga.audio, "ffmpeg_info", return_value={"found": True}))
        ga.set_pref_audio(self.root, collection="Music", seconds=10)
        self.ids = [stories.create_story(self.root)["id"] for _ in range(6)]
        for sid in self.ids[:5]:
            stories.update_story(self.root, sid, queued=True)
        self.event = dict(source="b4_queue_audio", ids=self.ids[:5], workspace=str(self.root),
                          collection="Music", mode="shuffle", seconds=23)

    def audio(self, sid):
        return stories.load_story(self.root, sid).get("b4") or {}

    def test_shuffle_assigns_one_of_each_per_cycle_and_keeps_defaults(self):
        ga.apply_event(self.ctx, self.event)
        tracks = [self.audio(sid)["audio"] for sid in self.ids[:5]]
        for n in (0, 2):
            self.assertCountEqual(tracks[n:n+2], ["a.mp3", "b.mp3"])
        self.assertFalse(self.audio(self.ids[-1]))
        self.assertEqual(ga.pref_audio(self.root), {"collection": "Music", "seconds": 10})
        ga.apply_event(self.ctx, dict(self.event, mode="fixed", audio="a.mp3"))
        self.assertTrue(all(self.audio(i)["audio"] == "a.mp3" for i in self.ids[:5]))

    def test_shuffle_default_and_id_reset(self):
        ga.apply_event(self.ctx, dict(self.event, remember=True))
        setup = ga.audio_setup(self.root)
        self.assertTrue(setup["shuffle"])
        self.assertEqual(ga.audio_label(setup, "demo", True), ("Ngẫu nhiên · 23 s", True))
        ga.apply_event(self.ctx, dict(self.event, remember=True, mode="id"))
        self.assertFalse(ga.audio_setup(self.root)["shuffle"])
        for sid in self.ids[:5]:
            self.assertEqual(self.audio(sid)["audio"], ga.audio.pick("Music", sid, self.files).name)

    def test_new_story_draws_once_and_reuses_track_when_rebuilt(self):
        ga.apply_event(self.ctx, dict(self.event, remember=True))
        sid = stories.create_story(self.root)["id"]
        self.enterContext(patch.object(stories, "image_of", return_value=self.root / "image.png"))
        self.enterContext(patch.object(ga.audio, "merge_tmp_dir", return_value=self.root))
        draw = self.enterContext(patch.object(ga.random, "choice", return_value=self.files[1]))
        clips = []

        def merge(image, clip, tmp, seconds):
            clips.append((clip.name, seconds))
            tmp.write_bytes(b"mock video")
            return 0.1

        with patch.object(ga.audio, "merge", side_effect=merge):
            for _ in range(2):
                ga.merge_b4(self.ctx, sid)
                self.assertEqual(self.audio(sid)["audio"], "b.mp3")
        draw.assert_called_once_with(self.files)
        self.assertEqual(clips, [("b.mp3", 23), ("b.mp3", 23)])

    def test_stale_queue_cannot_change_defaults_or_tracks(self):
        stories.update_story(self.root, self.ids[0], queued=False)
        ga.apply_event(self.ctx, dict(self.event, remember=True))
        self.assertFalse(ga.audio_setup(self.root)["shuffle"])
        self.assertTrue(all(not self.audio(i) for i in self.ids))

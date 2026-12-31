import json
import subprocess
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import studio_data as data
import studio_follow as follow
import studio_ops
import studio_worker as worker


def page(slug, profile):
    return dict(slug=slug, active=True, fb_uid=str(profile), url="https://example.org/" + slug,
                chrome_profile={"ixbrowser_id": profile})


class FollowSchedule(unittest.TestCase):
    def test_limits(self):
        for minutes, workers in [(0, 4), (1441, 4), (1, 0), (60, 17)]:
            with self.assertRaises(ValueError):
                follow.make_plan(follow.GROUP, minutes, workers, [page("a", 1)])
        with self.assertRaises(ValueError):
            follow.make_plan(follow.GROUP, 60, 4, [])

    def test_parallel_bound_and_serial_profiles(self):
        pages = {str(i): page(str(i), i // 2 + 1) for i in range(12)}
        plan = follow.make_plan(follow.GROUP, 60, 4, pages.values())
        lock = threading.Lock()
        first_four = threading.Barrier(4, timeout=5)
        busy, seen = set(), []

        def scan(root, args, payload):
            slug = args[1]
            self.assertEqual(args, ["studio-follow", slug, "--scheduled"])
            self.assertEqual(payload["binding"], follow.binding(pages[slug]))
            profile = follow.profile(pages[slug])
            with lock:
                self.assertNotIn(profile, busy)
                busy.add(profile)
                seen.append(slug)
                self.assertLessEqual(len(busy), 4)
                wait = len(seen) <= 4
            if wait:
                first_four.wait()
            with lock:
                busy.remove(profile)

        with patch.object(data, "snapshot", return_value=data.Snapshot(pages=pages)), \
                patch.object(data, "run", side_effect=scan):
            worker.run(Path("."), Path("fake"), follow.GROUP, follow.encode(plan))
        self.assertCountEqual(seen, pages.keys())
        for i in range(0, 12, 2):
            self.assertLess(seen.index(str(i)), seen.index(str(i + 1)))

    def test_bad_page_does_not_block_others(self):
        pages = {k: page(k, 1) for k in "abcdef"}
        plan = follow.make_plan(follow.GROUP, 10, 2, pages.values())
        pages["a"]["active"] = False
        pages["b"]["fb_uid"] = "other"
        pages["c"]["chrome_profile"]["ixbrowser_id"] = 99
        del pages["d"]
        with patch.object(data, "snapshot", return_value=data.Snapshot(pages=pages)), \
                patch.object(data, "run", side_effect=[ValueError("timeout"), "OK"]) as scan:
            with self.assertRaisesRegex(ValueError, "a, b, c, d, e"):
                follow.run_batch(Path("."), plan)
            self.assertEqual([c.args[1][1] for c in scan.call_args_list], ["e", "f"])

    def test_recheck_after_lock(self):
        old, new = page("demo", 1), page("demo", 1)
        new["page_id"] = "different"
        fbpm = MagicMock()
        with patch.object(data, "page", side_effect=[old, new]):
            with self.assertRaises(ValueError):
                studio_ops.follow(fbpm, MagicMock(), Path("."), "demo", False, follow.binding(old))
        fbpm.harness.assert_not_called()

    def test_windows_upgrade_uses_same_task_and_actual_interval(self):
        root, db = Path("fake manager"), Path("test db")
        plan = follow.make_plan("demo", 35, 3, [page("demo", 1), page("travel", 2)])
        with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"")) as run:
            worker.task("start", root, db, "demo", "1")
            old = run.call_args.kwargs["env"]
            worker.task("update", root, db, "demo", plan=plan, previous=old["SST_ARGS"])
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["SST_TASK_NAME"], old["SST_TASK_NAME"])
            self.assertEqual(env["SST_MINUTES"], "35")
            self.assertEqual(env["SST_PREVIOUS"], old["SST_ARGS"])
            for args, expected in [(old, 1), (env, 3)]:
                task = dict(name=args["SST_TASK_NAME"], marker=args["SST_MARKER"],
                            args=args["SST_ARGS"], minutes=42)
                run.return_value.stdout = json.dumps([task, dict(task, marker="foreign")]).encode()
                schedule, = worker.schedules(root, db)
                self.assertEqual(schedule["workers"], expected)
                self.assertEqual(schedule["minutes"], 42)
                self.assertEqual(schedule["anchor"], "demo")

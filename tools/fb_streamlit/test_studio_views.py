import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import studio_follow
import studio_views as v


class ViewReports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        directory = patch.object(v.paths, "data_dir", return_value=self.root)
        directory.start()
        self.addCleanup(directory.stop)
        self.now = datetime(2027, 1, 3, 21, 45, tzinfo=v.VN)
        self.page = dict(name="Demo", slug="p", active=True, fb_uid="1")
        self.post = dict(slug="p", folder="x", type="reel", source="sstorytool",
                         verified=True, status="posted", posted_at="2026-12-01 12:00:00",
                         followup=dict(last_check="2027-01-03 21:43:00", views=250))

    def test_growth(self):
        with v.closing(v.connect()) as db:
            v.record(db, [self.post, self.post])
            def row():
                return v.summary(db, [self.post], {"p": self.page}, self.now)[0]
            self.assertEqual(row()["partial"], [True, True])
            for at, views in [("2026-12-27 21:30:00", 100), ("2027-01-02 23:55:00", 220)]:
                v.record(db, [dict(self.post, followup=dict(last_check=at, views=views))])
            self.assertEqual(row()["gains"], [30, 150])
            self.assertEqual(row()["partial"], [False, False])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 3)

    def test_daily_delivery(self):
        snap = v.data.Snapshot(pages={"p": self.page}, posts=[self.post])
        plan = studio_follow.make_plan("p", 60, 1, [self.page])
        self.post["posted_at"] = "2027-01-03 10:00:00"
        with patch.object(v.data, "snapshot", return_value=snap), patch.object(v.data, "run") as send:
            def run(hour):
                v.scheduled(self.root, plan, self.now.replace(minute=40), self.now.replace(hour=hour))
            run(20)
            send.assert_not_called()
            send.side_effect = ValueError("Offline")
            with self.assertRaises(ValueError):
                run(21)
            send.side_effect = None
            run(22)
            run(23)
            self.assertEqual(send.call_count, 2)
            msg = send.call_args.kwargs["payload"]["message"]
            self.assertIn("Tổng kết tuần", msg)
            self.assertIn("250  |  +250  |  +250", msg)

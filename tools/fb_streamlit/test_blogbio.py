import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import requests
from PIL import Image

import blogbio_publisher as bb
import blogbio_sites as sites
import grid_b5
import news_runner
import stories
import web_publisher as wp


class BlogBioTest(unittest.TestCase):
    site = "https://demo.blogbio.app"
    custom = "https://example.danhngon.pro"
    special = "https://dailyneweveryday.danhngon.pro"
    secret = "dummy-blogbio-secret"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.calls = []
        self.status = 201
        self.wrong_link = False
        self.timeout = False
        self.bad_storage = False
        self.publisher = news_runner.NewsRunner()
        self.addCleanup(self.publisher.stop)
        for mock in (
            patch.object(sites, "_path", return_value=self.root / "profiles.json"),
            patch.object(stories, "current", return_value=self.root),
            patch.object(news_runner, "RUNNER", self.publisher),
            patch.object(requests.Session, "send", self.send),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        if os.name != "nt":
            mock = patch.object(sites, "_crypt", side_effect=lambda data, encrypt: data[::-1])
            mock.start()
            self.addCleanup(mock.stop)
        sites.save_many((site, self.secret) for site in (self.site, self.custom, self.special))
        self.key = sites.catalog()[0]["id"]
        self.sid = stories.create_story(self.root, input_text="Original")["id"]
        stories.update_story(self.root, self.sid, queued=True, queued_at=1, auto_run=1)
        stories.save_step_text(self.root, self.sid, "b1", "News caption")
        stories.save_step_text(self.root, self.sid, "b3", "# News\n\nBody")
        Image.new("RGB", (40, 50)).save(self.root / self.sid / "image.png")
        (self.root / self.sid / "video.mp4").write_bytes(b"demo")
        grid_b5.configure(self.root, self.site, "", "blogbio", self.key)

    def send(self, req, **kwargs):
        self.calls.append(req)
        res = requests.Response()
        res.status_code = 200
        if req.method == "GET":
            if ".blogbio.app/" in req.url:
                res.status_code = 301
                res.headers["Location"] = req.url.replace(".blogbio.app/", ".popnexa.com/")
                res._content = b""
            else:
                title = getattr(self, "public_title", "Unrelated post")
                res._content = (
                    f'<link rel="canonical" href="{req.url}">'
                    f'<meta property="og:title" content="{title}">'
                ).encode()
            return res
        if req.method == "PUT":
            res._content = b""
            return res
        if req.url.endswith("/api/uploads/presigned-image-url"):
            host = "wrong.invalid" if self.bad_storage else "bucket.r2.cloudflarestorage.com"
            res._content = json.dumps(
                {
                    "data": {
                        "upload": {"url": "https://" + host + "/cover?private=abc"},
                        "fileUrl": "https://img.example/cover.png",
                    }
                }
            ).encode()
            return res
        if self.timeout:
            raise requests.Timeout("never log private=abc")
        res.status_code = self.status
        if req.url.endswith(".danhngon.pro/api/posts"):
            res._content = b'{"slug":"story-demo"}'
            return res
        url = "https://wrong.invalid/post" if self.wrong_link else "https://demo.popnexa.com/blog/news"
        res._content = json.dumps({"data": {"link": url, "postId": 15}}).encode()
        return res

    def ticket(self):
        cfg = grid_b5.config(self.root)
        return grid_b5.plan(self.root, [self.sid], cfg["version"], automatic=True)[self.sid]

    def story(self):
        return stories.load_story(self.root, self.sid)

    def test_automatic_and_storage_isolation(self):
        ticket = self.ticket()
        for _ in range(2):
            self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertEqual(len(self.calls), 3)
        upload, storage, create = self.calls
        self.assertEqual(upload.headers["Authorization"], "Bearer " + self.secret)
        self.assertNotIn("Authorization", storage.headers)
        self.assertEqual(storage.headers["Content-Type"], "image/png")
        self.assertEqual(create.url, self.site + "/api/posts")
        self.assertEqual(json.loads(create.body)["feature_image"], "https://img.example/cover.png")
        self.assertEqual(self.story()["link"], "https://demo.popnexa.com/blog/news")
        self.assertEqual(self.story()["web_publish"]["article_id"], "15")
        for obj in (
            self.story(),
            sites.catalog(),
            sites._load(),
            self.publisher.snapshot(),
            grid_b5.config(self.root),
        ):
            self.assertNotIn(self.secret, str(obj))
            self.assertNotIn("private=abc", str(obj))

    def test_rotation_invalidates_queued_ticket(self):
        ticket = self.ticket()
        sites.save_many([(self.site, "new-secret")], replace=True)
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertFalse(self.calls)
        self.assertTrue(grid_b5.unavailable(grid_b5.config(self.root)))

    def test_timeout_requires_reconciliation(self):
        self.timeout = True
        ticket = self.ticket()
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.story()["web_publish"]["state"], "needs_review")
        self.assertNotIn("private=abc", str(self.story()))
        with self.assertRaises(wp.PublishError):
            wp.reconcile(self.root, self.sid, "https://other.blogbio.app/blog/news")
        wp.reconcile(self.root, self.sid, "https://demo.popnexa.com/blog/news")
        self.assertEqual(self.story()["web_publish"]["state"], "done")

    def test_verified_permalink_after_ambiguous_success(self):
        self.wrong_link = True
        self.public_title = "News caption"
        ticket = self.ticket()
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.publisher.publish_b5(self.root, self.sid, ticket)
        story = self.story()
        self.assertEqual(story["web_publish"]["state"], "done")
        self.assertEqual(story["link"], "https://demo.popnexa.com/blog/" + story["web_publish"]["slug"])
        self.assertEqual([req.method for req in self.calls], ["POST", "PUT", "POST", "GET", "GET"])
        for req in self.calls[3:]:
            self.assertNotIn("Authorization", req.headers)
            self.assertNotIn("wrong.invalid", req.url)

    def test_wrong_public_host(self):
        self.wrong_link = True
        self.publisher.publish_b5(self.root, self.sid, self.ticket())
        self.assertFalse(self.story()["link"])
        self.assertEqual(self.story()["web_publish"]["state"], "needs_review")

    def test_western_europe_public_redirect_is_site_specific(self):
        site = "https://ctwesterneu.blogbio.app"
        public = "https://ctwesterneu.flazora.com/blog/test"
        self.assertEqual(bb.public_url(site, public), public)
        with self.assertRaises(wp.PublishError):
            bb.public_url(self.site, public)
        with self.assertRaises(wp.PublishError):
            bb.public_url(site, "https://other.flazora.com/blog/test")

    def test_forbidden_holds_just_this_site(self):
        self.status = 403
        ticket = self.ticket()
        self.publisher.publish_b5(self.root, self.sid, ticket)
        self.assertEqual(self.story()["web_publish"]["state"], "error")
        self.assertIn("403", sites.unavailable(self.site, self.key))
        self.assertFalse(sites.catalog()[1]["hold"])
        sites.hold(self.site, self.key, "")
        self.assertFalse(sites.unavailable(self.site, self.key))

    def test_bad_upload_destination(self):
        self.bad_storage = True
        self.publisher.publish_b5(self.root, self.sid, self.ticket())
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.story()["web_publish"]["state"], "error")

    def test_form_and_json_modes(self):
        for profile in sites.catalog()[1:]:
            self.calls = []
            stories.update_story(self.root, self.sid, web_publish={}, link="")
            link = bb.publish(
                self.root,
                self.sid,
                profile["value"],
                profile["id"],
                "publish",
                lambda *args: None,
                "b2",
            )
            self.assertEqual(link, profile["value"] + "/blog/story-demo")
            self.assertEqual(len(self.calls), 3)
            self.assertEqual(
                self.calls[0].headers["Content-Type"] == "application/json",
                profile["value"] == self.special,
            )
            self.assertEqual(parse_qs(self.calls[-1].body)["title"], ["News caption"])

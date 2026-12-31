"""Explicit, workspace-scoped consent for the last step of a grid run."""

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import blogbio_publisher
import blogbio_sites
import grid_actions as ga
import news_runner as news
import news_sites
import steps
import stories
import web_publisher as wp


def config(root: Path) -> dict:
    cfg = ga.load_prefs(root).get("b5")
    if isinstance(cfg, dict) and cfg.get("version") and cfg.get("site"):
        return cfg
    return {}


def unavailable(cfg):
    if cfg.get("method") == "blogbio":
        return blogbio_sites.unavailable(cfg["site"], cfg.get("site_id"))
    if cfg.get("method", "browser") != "browser" or cfg["site"] not in {
        s["url"] for s in news_sites.load()
    }:
        return "Website đã bị gỡ."
    return ""


def configure(root: Path, site: str, version: str, method="browser", site_id="") -> str:
    prefs = ga.load_prefs(root)
    if version != config(root).get("version", ""):
        return "Cấu hình B5 đã thay đổi. Kiểm tra lại website."
    if site:
        cfg = {"site": site, "version": uuid4().hex, "automatic": True, "method": method}
        if method == "blogbio":
            cfg["site_id"] = site_id
        if reason := unavailable(cfg):
            return reason
        try:
            wp.normalized_site(site)
        except (wp.PublishError, ValueError) as exc:
            return str(exc)
        prefs["b5"] = cfg
    else:
        prefs.pop("b5", None)
    return ga.save_prefs(root, prefs) or (
        "B5 sẽ tự đăng sau B4." if site else "Đã tắt B5. Bài đang đăng sẽ hoàn tất."
    )


def eligible(story: dict) -> bool:
    # Even a 'ready' record can be an interrupted republish. Never retry it automatically.
    return bool(story.get("queued") and not story.get("link") and not story.get("web_publish"))


COVER_DELAYS = (60, 300, 900)


def series_upload_rejected(pub):
    return (pub.get("site") == blogbio_publisher.SERIES_SITE
            and pub.get("reason") == "Xin URL ảnh · HTTP 400 · Kiểm tra nội dung và ảnh.")


def cover_failure(story, *, scanning=False):
    """Only an upload failure before the post reservation can be replayed."""
    pub = story.get("web_publish") or {}
    return (story.get("queued") and not story.get("link") and pub.get("state") == "error"
            and pub.get("method") == "blogbio" and pub.get("site_id")
            and (pub.get("reason") == blogbio_publisher.COVER_NOT_SENT
                 or (series_upload_rejected(pub) and (scanning or pub.get("retry_approved"))))
            and not any(pub.get(k) for k in ("attempt", "url", "post_id", "slug"))
            and isinstance(pub.get("at"), (int, float)) and pub["at"] > 0)


def retry_due(story):
    if not cover_failure(story):
        return None
    attempt = (story.get("auto_attempts") or {}).get("b5")
    count = story.get("cover_retries", 0)
    at = story["web_publish"]["at"]
    if (isinstance(attempt, (int, float)) and 0 < attempt <= at
            and type(count) is int and 0 <= count < len(COVER_DELAYS)):
        return at + COVER_DELAYS[count]


@dataclass(frozen=True)
class Ticket:
    site: str
    version: str
    created_at: float | None
    queued_at: float | None
    image_source: str
    epoch: int
    automatic: bool = False
    method: str = "browser"
    site_id: str = ""
    retry_at: float = 0

    def check(self, root, sid, story):
        cfg = config(root)
        if cfg.get("version") != self.version or cfg.get("site") != self.site:
            return "Đã tắt hoặc đổi cấu hình B5."
        if (self.method, self.site_id) != (cfg.get("method", "browser"), cfg.get("site_id", "")):
            return "Phương thức đăng đã thay đổi."
        if reason := unavailable(cfg):
            return reason
        if self.retry_at:
            pub = story.get("web_publish") or {}
            if (not self.automatic or not cover_failure(story) or pub["at"] != self.retry_at
                    or pub.get("site") != self.site or pub.get("site_id") != self.site_id):
                return "Lượt tải ảnh đã thay đổi."
        elif not eligible(story):
            return "Đã có lượt đăng."
        if (
            story.get("created_at") != self.created_at
            or story.get("queued_at") != self.queued_at
        ):
            return "Bài đã thay đổi hoặc đã có lượt đăng."
        if ga.image_source_for(root) != self.image_source:
            return "Đã đổi nguồn ảnh."
        states = stories.states(root, sid)
        if self.automatic:
            if (
                not cfg.get("automatic")
                or stories.current() != root
                or not ga.pipeline_enabled(ga.load_prefs(root))
                or story.get("auto_run") != self.queued_at
                or story.get("status") != "draft"
            ):
                return "Đã dừng tự động."
            if states["b2"] != stories.DONE or stories.video_state(story, root / sid) != stories.DONE:
                return "Thiếu ảnh B2 hoặc video B4."
        if any(states[k] != stories.DONE for k in ("b1", "b3")):
            return "B1 hoặc B3 chưa sẵn sàng."
        if states["b2"] != stories.DONE and not (
            self.image_source == "auto"
            and not stories.image_of(root, sid)
            and states["b2"] != stories.RUNNING
        ):
            return "Ảnh B2 chưa sẵn sàng."
        item = wp.materials(root, sid, image_source=self.image_source)
        if steps.is_refusal(item.title) or steps.is_refusal(item.article):
            return "Nội dung có lời từ chối của AI."
        return ""


def plan(root: Path, ids: list[str], version: str, *, automatic=False) -> dict[str, Ticket]:
    cfg = config(root)
    if not version or cfg.get("version") != version or (automatic and not cfg.get("automatic")):
        return {}
    site = cfg["site"]
    if unavailable(cfg):
        return {}
    result = {}
    source = ga.image_source_for(root)
    epoch = news.RUNNER.cancel_epoch
    for sid in ids:
        try:
            story = stories.load_story(root, sid)
        except (stories.WorkspaceError, ValueError, OSError):
            continue
        # The watcher owns B5 for automatic drafts. A manual batch must not bypass B4 or pause.
        managed = story.get("auto_run") and story["auto_run"] == story.get("queued_at")
        pub = story.get("web_publish") or {}
        retry = (automatic and retry_due(story) and cfg.get("method") == "blogbio"
                 and pub.get("site") == site and pub.get("site_id") == cfg.get("site_id"))
        if (eligible(story) or retry) and bool(managed) == automatic:
            result[sid] = Ticket(
                site,
                version,
                story.get("created_at"),
                story.get("queued_at"),
                source,
                epoch,
                automatic,
                cfg.get("method", "browser"),
                cfg.get("site_id", ""),
                pub["at"] if retry else 0,
            )
    return result

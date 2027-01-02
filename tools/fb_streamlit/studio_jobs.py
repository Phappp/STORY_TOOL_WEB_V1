"""A separate local calendar. Approval snapshots never change the story or the existing DB."""

import hashlib
import importlib.util
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from datetime import timedelta, timezone
from functools import lru_cache
from pathlib import Path

import stories
import workspace_country as country
import studio_cta as cta
import studio_data as data

VN = timezone(timedelta(hours=7))
STATES = {
    "draft": "Nháp",
    "planned": "Đã lên lịch",
    "running": "Đang giao",
    "missed": "Quá giờ",
    "blocked": "Bị chặn",
    "review": "Cần đối soát",
    "sent": "Đã xác minh",
    "failed": "Lỗi",
    "cancelled": "Đã hủy",
}


def reel_readiness(workspace, sid: str, *, story=None, require_blog=None) -> tuple[bool, str]:
    """Kiểm tra gói nội dung tối thiểu mà Facebook Reel nhận được.

    B3 không được gửi vào payload Facebook, nhưng vẫn là một phần bắt buộc của gói
    StoryTool hoàn tất. Nhờ vậy trạng thái hoàn tất trong Studio đồng nhất với pipeline.
    """
    try:
        workspace = Path(workspace)
        folder = stories.story_dir(workspace, sid)
        if story is None:
            story = stories.load_story(workspace, sid)
        if story.get("_corrupt"):
            return False, "Không đọc được story.json."
        for step in ("b1", "b2", "b3"):
            if stories.step_state(story, folder, step) != stories.DONE:
                return False, f"{step.upper()} chưa hoàn tất."
            if step != "b2" and not stories.step_text(workspace, sid, step).strip():
                return False, f"Thiếu {step.upper()}."
        for label, media in (("B2", stories.image_of(workspace, sid)), ("B4", stories.video_of(workspace, sid))):
            if not media or not data.visible(media, folder) or not media.stat().st_size:
                return False, f"Thiếu {label}."
        if require_blog is None:
            require_blog = bool(cta.choices(workspace))
        if require_blog and not cta.blog_link(story):
            return False, "Thiếu link blog B5 cho bình luận CTA."
    except (OSError, ValueError, stories.WorkspaceError):
        return False, "Không đọc được story."
    return True, ""


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def content(ws, sid, kind, caption):
    folder = stories.story_dir(ws, sid)
    if kind != "reel":
        raise ValueError("StoryTool chỉ đăng Facebook bằng B4 dưới dạng Reel.")
    if not folder.is_dir() or not caption.strip():
        raise ValueError("Cần story và caption B1.")
    file = {"feed": None, "photo": stories.image_of, "reel": stories.video_of}[kind]
    if file is None:
        return "", hashlib.sha256(caption.strip().encode()).hexdigest()
    media = file(ws, sid)
    if not media or not data.visible(media, folder) or not media.stat().st_size:
        raise ValueError("Story chưa có tệp phù hợp.")
    return str(media), digest(media)


def prepare(root, ws, sid, slug, kind, caption, at, ai, *, comment=None, link="", repost="", cta_pool=None):
    p = data.page(root, slug)
    media, fingerprint = content(ws, sid, kind, caption)
    origin = country.post_scope(ws, sid, p)
    automatic = comment is None
    if automatic:
        comment = cta.comment(ws, sid, remaining=cta_pool)
    if link and not comment.strip():
        raise ValueError("Nhập bình luận đầu tiên để theo dõi và gắn link.")
    if len(comment.split()) > 1000:
        raise ValueError("Bình luận tối đa 1.000 từ.")
    if link and not re.fullmatch(r"https?://[^\s]+", link):
        raise ValueError("Link bài đầy đủ cần bắt đầu bằng https:// hoặc http://.")
    return {
        "id": uuid.uuid4().hex,
        "state": "draft",
        "manager": str(root.resolve()),
        "origin": origin,
        "workspace": str(ws.resolve()),
        "sid": sid,
        "slug": slug,
        "owner": p["fb_uid"],
        "page_id": p.get("page_id"),
        "url": p["url"],
        "name": p["name"],
        "kind": kind,
        "caption": caption.strip(),
        "at": int(at) // 60 * 60,
        "ai": bool(ai),
        "media": media,
        "source": "sstorytool",
        "comment": comment.strip(),
        "auto_cta": automatic and bool(comment),
        "link": link,
        "repost": repost,
        "digest": fingerprint,
    }


@lru_cache(maxsize=4)
def repost_rules(root):
    spec = importlib.util.spec_from_file_location("studio_rules", root / "tools/auto_repost.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def repost_threshold(settings):
    return settings.get("repost_threshold") or {"views": 20000, "comments": 10, "mode": "any"}


def meets_threshold(threshold, stats):
    checks = [(stats.get(k) or 0) >= threshold[k] for k in ("views", "comments") if threshold.get(k)]
    return not checks or (all if threshold.get("mode") == "all" else any)(checks)


def repost_reason(s, p, root=None):
    rules = repost_rules(root or data.manager())
    page = s.pages[p["slug"]]
    copies = [
        x
        for x in s.posts
        if x["slug"] == p["slug"]
        and x.get("repost_root") == p["folder"]
        and x.get("status") in ("posted", "deleted")
    ]
    last = max((x.get("posted_at", "") for x in copies), default="")
    cfg = rules.page_settings(page)[1]
    result = rules.evaluate(
        p,
        str(page.get("page_id") or p["slug"]),
        cfg,
        repost_count=len(copies),
        last_repost_at=rules.parse_time(last) if last else None,
    )
    if not result["eligible"]:
        return result["message"]
    if not meets_threshold(repost_threshold(s.settings), p.get("followup") or {}):
        return "Chưa đạt ngưỡng chung"
    return ""


def profile_key(page):
    """Bind batch slots to the browser profile as well as the Facebook owner."""
    browser = page.get("chrome_profile") or {}
    for provider in ("ixbrowser", "gpm"):
        if browser.get(provider + "_id"):
            return provider + ":" + str(browser[provider + "_id"])
    return "account:" + str(page["fb_uid"])


def check(root, job):
    if not re.fullmatch("[0-9a-f]{32}", job["id"]):
        raise ValueError("Mã lịch không hợp lệ.")
    p = data.page(root, job["slug"])
    if job.get("batch_profile") and (
        job["batch_profile"] != profile_key(p)
        or p.get("autopost") is False
        or p.get("publish_block_reason")
    ):
        raise ValueError("Hồ sơ hoặc quyền Autopost của Trang đã thay đổi. Hãy lập lại lịch.")
    if (str(root.resolve()), p["fb_uid"], p.get("page_id"), p["url"]) != (
        job["manager"],
        job["owner"],
        job["page_id"],
        job["url"],
    ):
        raise ValueError("Định danh Trang hoặc máy quản lý đã thay đổi.")
    if job.get("source") != "sstorytool":
        raise ValueError("Lịch cũ cần duyệt lại với nguồn StoryTool.")
    if job.get("kind") != "reel":
        raise ValueError("StoryTool chỉ cho AutoPost nhận B4 dưới dạng Reel.")
    ws = Path(job["workspace"])
    if job.get("origin") != country.post_scope(ws, job["sid"], p):
        raise ValueError("Liên kết workspace đã thay đổi. Vui lòng lập lịch mới.")
    ready, reason = reel_readiness(ws, job["sid"], require_blog=bool(job.get("auto_cta")))
    if not ready:
        raise ValueError(f"Story chưa đủ gói Reel để AutoPost: {reason}")
    if job.get("auto_cta"):
        cta.validate(ws, job["sid"], job["comment"])
    if content(ws, job["sid"], job["kind"], job["caption"]) != (job["media"], job["digest"]):
        raise ValueError("Nội dung đã thay đổi. Cần duyệt lại.")
    if job["kind"] != "reel":
        from studio_graph import credentials

        credentials(job["page_id"])
    if job.get("repost"):
        original = data.story_post(root, job["slug"], job["repost"])
        if (
            original.get("status") != "posted"
            or not country.post_allowed(original, p)
            or not original.get("verified")
            or original.get("story_id") != job["sid"]
            or original.get("workspace") != job["workspace"]
            or original.get("digest") != job["digest"]
            or original.get("repost_root")
        ):
            raise ValueError("Bản gốc không còn khớp với story được chọn.")
        original.update(slug=job["slug"], folder=job["repost"])
        if reason := repost_reason(data.snapshot(root), original, root):
            raise ValueError(reason)


def validate_source(root, job):
    data.run(root, ["check"], gate=True, payload=job, timeout=60)


@contextmanager
def store(path):
    with closing(sqlite3.connect(path, timeout=10)) as c, c:
        c.row_factory = sqlite3.Row
        c.execute("""CREATE TABLE IF NOT EXISTS schedule (
            id TEXT PRIMARY KEY, at INTEGER, state TEXT, body TEXT, note TEXT DEFAULT '')""")
        yield c


def list_jobs(path):
    if not path.is_file():
        return []
    with store(path) as c:
        return [
            dict(json.loads(r["body"]), state=r["state"], note=r["note"])
            for r in c.execute("SELECT * FROM schedule ORDER BY at DESC")
        ]


def save(path, job):
    _insert(path, job, "draft")


def _insert(path, job, state):
    with store(path) as c:
        c.execute("BEGIN IMMEDIATE")
        _write(c, job, state)


def _write(c, job, state):
    if state == "planned":
        for row in c.execute(
            "SELECT * FROM schedule WHERE state IN ('planned','running','review','sent')"
        ):
            old = json.loads(row["body"])
            if old["manager"] != job["manager"]:
                continue
            same = old["slug"] == job["slug"]
            if same and old["at"] // 60 == job["at"] // 60:
                raise ValueError("Trang đã có lịch cho khung giờ này.")
            if old["digest"] == job["digest"] or (old["workspace"], old["sid"]) == (
                job["workspace"],
                job["sid"],
            ):
                if same and job.get("repost") and row["state"] == "sent":
                    continue
                raise ValueError("Story hoặc nội dung đã được giao hay đang chờ đăng.")
    exists = c.execute("SELECT state FROM schedule WHERE id=?", (job["id"],)).fetchone()
    if exists and exists["state"] != "draft":
        raise ValueError("Lịch đã thay đổi.")
    c.execute(
        "INSERT OR REPLACE INTO schedule(id,at,state,body) VALUES (?,?,?,?)",
        (job["id"], job["at"], state, json.dumps(job)),
    )


def approve_many(path, root, batch, now):
    if not batch:
        raise ValueError("Chọn ít nhất một story.")
    for job in batch:
        if job["at"] <= now:
            raise ValueError("Chọn giờ đăng trong tương lai.")
        check(root, job)
        validate_source(root, job)
    with store(path) as c:
        c.execute("BEGIN IMMEDIATE")
        for job in batch:
            _write(c, job, "planned")


def approve(path, root, job, now):
    approve_many(path, root, [job], now)


def cancel(path, key):
    with store(path) as c:
        if not c.execute(
            "UPDATE schedule SET state='cancelled' WHERE id=? AND state IN ('draft','planned','missed','blocked')",
            (key,),
        ).rowcount:
            raise ValueError("Lịch đã được giao hoặc đã hủy.")


def claim(path, now, root=None):
    with store(path) as c:
        c.execute("BEGIN IMMEDIATE")
        args = () if root is None else (str(root.resolve()),)
        scope = "" if root is None else " AND json_extract(body,'$.manager')=?"
        c.execute(
            "UPDATE schedule SET state='missed', note='Đã hết thời gian đăng của lượt này.' "
            "WHERE state='planned' "
            "AND COALESCE(json_extract(body,'$.daily_deadline'), at + 60) < ?" + scope,
            (now, *args),
        )
        r = c.execute(
            "SELECT * FROM schedule WHERE state='planned' AND at<=?" + scope + " ORDER BY at LIMIT 1",
            (now, *args),
        ).fetchone()
        if r:
            c.execute("UPDATE schedule SET state='running' WHERE id=?", (r["id"],))
            return json.loads(r["body"])


def approved(path, job):
    if not path.is_file():
        return False
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as c:
        row = c.execute(
            "SELECT at,body FROM schedule WHERE id=? AND state='running'", (job["id"],)
        ).fetchone()
        return bool(row and row[0] == job["at"] and json.loads(row[1]) == job)


def finish(path, key, state, note=""):
    with store(path) as c:
        c.execute(
            "UPDATE schedule SET state=?, note=? WHERE id=? AND state IN ('running','review')",
            (state, note, key),
        )


def reconcile(path, root, job):
    result = data.read(root / "pages" / job["slug"] / "posts" / ("studio-" + job["id"]) / "post.json")
    if (
        result.get("source") == "sstorytool"
        and result.get("story_id") == job["sid"]
        and result.get("digest") == job["digest"]
        and result.get("status") == "posted"
        and result.get("verified") is True
    ):
        finish(path, job["id"], "sent")
        return True
    return False


def tick(path, root):
    if not path.exists():
        return
    job = claim(path, time.time(), root)
    if not job:
        from studio_daily import claim_due
        job = claim_due(path, root, time.time())
        if not job:
            from studio_cleanup import tick as cleanup_tick
            cleanup_tick(path, root)
            return
    state = "blocked"
    try:
        check(root, job)
        validate_source(root, job)
        deadline = float(job.get("daily_deadline", job["at"] + 60))
        if time.time() > deadline:
            return finish(path, job["id"], "missed", "Đã hết thời gian đăng của lượt này.")
        if job.get("auto_cta"):
            cta.persist(Path(job["workspace"]), job["sid"], job["comment"])
        state = "review"
        data.run(root, ["post", str(path.resolve())], gate=True, payload=job)
        if not reconcile(path, root, job):
            finish(path, job["id"], "review", "Chưa xác minh đăng thành công.")
    except data.Expired as e:
        finish(path, job["id"], "missed", str(e))
    except data.Blocked as e:
        finish(path, job["id"], "blocked", str(e))
    except Exception as e:  # noqa: BLE001 - any unexpected dispatch outcome must stay locked for review
        finish(
            path,
            job["id"],
            state,
            str(e) if isinstance(e, ValueError) else "Kiểm tra tệp và nhật ký trước khi tiếp tục.",
        )

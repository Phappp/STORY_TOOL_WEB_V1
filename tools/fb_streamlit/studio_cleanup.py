"""Opt-in local retention for verified Facebook Reels. Never calls a publishing API."""

import json
import logging
import sqlite3
import stat
import time
import uuid
from collections import defaultdict
from contextlib import closing, nullcontext
from datetime import datetime, timedelta
from pathlib import Path

import paths
import stories
import studio_data as data
import studio_jobs as jobs
import workspace_country as country

INTERVAL = 15 * 60
AGE = timedelta(days=3)


def _scope(root, ws):
    return country.key(root), country.key(ws)


def current(path, root, ws):
    if path.exists():
        with jobs.store(path) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='story_cleanup'").fetchone():
                row = db.execute("SELECT * FROM story_cleanup WHERE manager=? AND workspace=?",
                                 _scope(root, ws)).fetchone()
                if row:
                    return dict(row)
    return {}


def configure(path, root, ws, enabled):
    with jobs.store(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS story_cleanup(
            manager TEXT, workspace TEXT, identity TEXT, version TEXT, due INTEGER,
            result TEXT DEFAULT '', PRIMARY KEY(manager,workspace))""")
        scope = _scope(root, ws)
        if not enabled:
            db.execute("DELETE FROM story_cleanup WHERE manager=? AND workspace=?", scope)
            return
        cfg = country.get(ws)
        if not ws.is_dir() or not cfg.get("active"):
            raise ValueError("Cần workspace đang hoạt động.")
        db.execute("""INSERT OR REPLACE INTO story_cleanup(manager,workspace,identity,version,due)
                      VALUES (?,?,?,?,?)""",
                   (*scope, cfg["workspace_id"], uuid.uuid4().hex, int(time.time()) + INTERVAL))


def _reserved(db, ws):
    busy = set()
    sent = set()
    for row in db.execute("SELECT state,body FROM schedule WHERE state!='cancelled' ORDER BY at DESC"):
        job = json.loads(row["body"])
        if Path(job["workspace"]) != ws:
            continue
        key = job["sid"], job["slug"], job["digest"]
        if row["state"] == "sent":
            sent.add(key)
        elif row["state"] not in ("missed", "blocked", "failed") or key not in sent:
            busy.add(job["sid"])
    return busy


def _package(ws, sid, cfg, posts):
    folder = stories.story_dir(ws, sid)
    if folder != ws / sid:
        raise ValueError("Thư mục liên kết")
    video = stories.video_of(ws, sid)
    known = {"story.json", stories.INPUT_FILE, stories.CAPTION_FILE, stories.SEO_FILE, "tap2.txt"}
    image = stories.image_of(ws, sid)
    size = 0
    for base in (folder, folder / "refs"):
        if base != folder and not base.exists():
            continue
        for item in base.iterdir():
            info = item.lstat()
            if (stat.S_ISLNK(info.st_mode) or
                    getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError("Có tệp liên kết")
            if item == folder / "refs" and stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode) or item.name.endswith(".tmp"):
                raise ValueError("Có tệp đang ghi hoặc thư mục khác")
            if base == folder and item.name not in known and item not in (video, image):
                raise ValueError("Có tệp ngoài gói")
            if base != folder and item.name != "ref.json" and not item.name.startswith("ref_"):
                raise ValueError("Có tệp ngoài gói")
            size += info.st_size
    story = stories.load_story(ws, sid)
    if story.get("id") != sid or not country.matches(cfg, story):
        raise ValueError("Khác nguồn story")
    if (any((story.get(k) or {}).get("state") == "running" for k in ("b0", "b1", "b2", "b3", "b4"))
            or (story.get("b0") or {}).get("pending")
            or (story.get("web_publish") or {}).get("state") not in (None, "done")):
        raise ValueError("Gói đang xử lý")
    caption = stories.step_text(ws, sid, "b1").strip()
    if not video or not caption or not data.visible(video, folder):
        raise ValueError("Không xác định được gói gốc")
    digest = jobs.digest(video)
    if any(p.get("digest") != digest or (p.get("text") or "").strip() != caption for p in posts):
        raise ValueError("Video hoặc caption đã đổi")
    return size


def _reason(s, rules, cfg, p, policy, now, history):
    page = s.pages[p["slug"]]
    if (not page["active"] or p.get("status") != "posted" or p.get("verified") is not True or p.get("type") != "reel"
            or p.get("deleted_at") or not country.matches(cfg, p) or not country.post_allowed(p, page)):
        return "Cần đối soát bài đăng hoặc Fanpage"
    posted = rules.parse_time(p.get("posted_at"))
    if not posted or posted > now:
        return "Thiếu thời điểm đăng hợp lệ"
    f = p.get("followup") or {}
    views, checked, _ = rules.metrics(p)
    threshold = jobs.repost_threshold(s.settings)

    def reached(v, c):
        return v >= policy["min_views"] and jobs.meets_threshold(threshold, {"views": v, "comments": c})

    valid = (type(views) is int and views >= 0 and views == f.get("views")
             and type(f.get("comments")) is int and f["comments"] >= 0)
    if valid and reached(views, f["comments"]):
        return "Đạt ngưỡng đăng lại"
    if history and any(reached(v, c) for v, c in history.execute(
            "SELECT views,comments FROM samples WHERE page=? AND reel=?", (p["slug"], p["folder"]))):
        return "Đã từng đạt ngưỡng đăng lại"
    if now < posted + AGE:
        return "Chưa đủ 72 giờ"
    if (not valid or not checked or checked != rules.parse_time(f.get("last_check"))
            or not posted + AGE <= checked <= now
            or now - checked > timedelta(minutes=policy["metrics_max_age_minutes"])):
        return "Chờ số liệu Follow-up mới sau 72 giờ"
    return ""


def _groups(s, ws):
    groups = defaultdict(list)
    for p in s.posts:
        sid = p.get("story_id")
        if (p.get("source") == "sstorytool" and p.get("workspace") and Path(p["workspace"]) == ws
                and isinstance(sid, str) and stories.STORY_ID_RE.fullmatch(sid)
                and p.get("status") not in ("failed", "cancelled")):
            groups[sid].append(p)
    return groups


def _inspect(s, rules, cfg, ws, sid, posts, busy, now, history):
    reason = "Đang giữ lịch hoặc cần đối soát" if sid in busy else ""
    size = 0
    pages = {p["slug"]: s.pages[p["slug"]]["name"] for p in posts}
    minimum = {}
    try:
        for p in posts:
            policy = rules.page_settings(s.pages[p["slug"]])[1]
            minimum[p["slug"]] = policy["min_views"]
            reason = reason or _reason(s, rules, cfg, p, policy, now, history)
        if not reason:
            size = _package(ws, sid, cfg, posts)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        reason = "Cần kiểm tra dữ liệu hoặc gói đã thay đổi"
    return dict(sid=sid, posts=posts, reason=reason, size=size, pages=pages, minimum=minimum)


def preview(path, root, ws, now=None):
    with jobs.store(path) as db:
        return _scan(db, root, ws, now)


def _scan(db, root, ws, now=None, only=None):
    ws = ws.resolve(strict=True)
    cfg = country.get(ws)
    s = data.snapshot(root)
    if not cfg.get("active") or s.warnings or not s.settings:
        raise ValueError("Kiểm tra workspace, cấu hình và dữ liệu Facebook trước khi dọn.")
    threshold = jobs.repost_threshold(s.settings)
    if (not isinstance(threshold, dict) or threshold.get("mode") not in ("any", "all")
            or any(type(threshold.get(k)) is not int or threshold[k] < 0 for k in ("views", "comments"))):
        raise ValueError("Cần kiểm tra ngưỡng đăng lại.")
    rules = jobs.repost_rules(root)
    now = now or datetime.now(jobs.VN)
    samples = paths.data_dir() / "reel_views.sqlite3"
    source = closing(sqlite3.connect(samples.as_uri() + "?mode=ro", uri=True)) if samples.exists() else nullcontext()
    with source as history:
        busy = _reserved(db, ws)
        items = [_inspect(s, rules, cfg, ws, sid, posts, busy, now, history)
                 for sid, posts in _groups(s, ws).items()
                 if (not only or sid == only) and (ws / sid).is_dir()
                 and any(p.get("status") == "posted" for p in posts)]
    return threshold, items


@stories.serialized
def _remove(path, root, ws, rule, item):
    # Serialize against calendar changes and re-read the actual post(s) before destruction.
    with jobs.store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM story_cleanup WHERE version=?", (rule["version"],)).fetchone():
            return False
        cfg = country.get(ws)
        sid = item["sid"]
        if not cfg.get("active") or cfg["workspace_id"] != rule["identity"]:
            return False
        _, fresh = _scan(db, root, ws, only=sid)
        if item["reason"] or fresh != [item]:
            return False
        stories.purge_story(ws, sid)
        return True


def tick(path, root):
    """Claim once across the Windows task and Streamlit. Disabled unless explicitly configured."""
    now = int(time.time())
    with jobs.store(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='story_cleanup'").fetchone():
            return
        rule = db.execute("SELECT * FROM story_cleanup WHERE manager=? AND due<=? ORDER BY due LIMIT 1",
                          (country.key(root), now)).fetchone()
        if not rule or not db.execute("UPDATE story_cleanup SET due=? WHERE version=? AND due<=?",
                                     (now + INTERVAL, rule["version"], now)).rowcount:
            return
    ws = Path(rule["workspace"])
    count = size = skipped = 0
    try:
        if ws.resolve(strict=True) != ws or country.get(ws).get("workspace_id") != rule["identity"]:
            raise ValueError("Workspace đã thay đổi.")
        # Leave time for the calendar to claim posting slots even with a large backlog.
        _, items = preview(path, root, ws)
        deadline = time.monotonic() + 8
        deferred = 0
        for item in items:
            if item["reason"]:
                continue
            if time.monotonic() >= deadline:
                deferred += 1
                continue
            try:
                if _remove(path, root, ws, rule, item):
                    count += 1
                    size += item["size"]
                else:
                    skipped += 1
            except (OSError, ValueError):
                logging.exception("Cleanup failed for %s", item["sid"])
                skipped += 1
        result = f"Đã xóa {count} gói · {size / 1048576:.1f} MB · Bỏ qua {skipped} gói thay đổi hoặc lỗi"
        if deferred:
            result += f" · Còn {deferred} gói cho lần sau"
    except Exception:
        logging.exception("Story cleanup stopped")
        result = f"Đã xóa {count} gói. Dừng dọn do lỗi dữ liệu, xem nhật ký."
    with jobs.store(path) as db:
        stamp = datetime.now(jobs.VN).strftime("%d/%m %H:%M")
        db.execute("UPDATE story_cleanup SET result=? WHERE version=?", (stamp + " · " + result, rule["version"]))

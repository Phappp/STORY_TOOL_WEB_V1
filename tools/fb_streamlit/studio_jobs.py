"""A separate local calendar. Approval snapshots never change the story or the existing DB."""

import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from datetime import timedelta, timezone
from pathlib import Path

import stories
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
    "cancelled": "Đã hủy",
}


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def prepare(root, ws, sid, slug, kind, caption, at, ai, original=""):
    if kind not in ("feed", "photo", "reel") or not caption.strip():
        raise ValueError("Cần caption và định dạng hợp lệ.")
    p = data.page(root, slug)
    folder = stories.story_dir(ws, sid)
    file = {"feed": None, "photo": stories.image_of, "reel": stories.video_of}[kind]
    media = file(ws, sid) if file else None
    if file and (not media or not data.visible(media, folder)):
        raise ValueError("Story chưa có tệp phù hợp.")
    fingerprint = digest(media) if media else ""
    source = media
    if kind == "reel" and original:
        source = Path(original).resolve()
        settings = data.read(root / "config/settings.json")
        roots = [root / "library"]
        if settings.get("local_sources_dir"):
            roots.append(Path(settings["local_sources_dir"]).expanduser())
        if not any(data.visible(source, r) for r in roots) or source.suffix.lower() != ".mp4":
            raise ValueError("Chọn MP4 gốc trong kho đã cấu hình.")
        if digest(source) != fingerprint:
            raise ValueError("Video kho khác nội dung B4.")
    return {
        "id": uuid.uuid4().hex,
        "state": "draft",
        "manager": str(root.resolve()),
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
        "media": str(media or ""),
        "source": str(source or ""),
        "digest": fingerprint,
    }


def check(root, job):
    if not re.fullmatch("[0-9a-f]{32}", job["id"]):
        raise ValueError("Mã lịch không hợp lệ.")
    p = data.page(root, job["slug"])
    if (str(root.resolve()), p["fb_uid"], p.get("page_id"), p["url"]) != (
        job["manager"],
        job["owner"],
        job["page_id"],
        job["url"],
    ):
        raise ValueError("Định danh Trang hoặc máy quản lý đã thay đổi.")
    if job["kind"] != "reel":
        raise ValueError("Facebook hiện chỉ hỗ trợ Reel. Feed lưu dưới dạng nháp.")
    media = stories.video_of(Path(job["workspace"]), job["sid"])
    if (
        not media
        or str(media) != job["media"]
        or not data.visible(media, media.parent)
        or digest(media) != job["digest"]
    ):
        raise ValueError("Video B4 đã thay đổi. Cần duyệt lại.")
    if job["source"] != job["media"] and digest(Path(job["source"])) != job["digest"]:
        raise ValueError("Video gốc đã thay đổi.")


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
        if state == "planned":
            for row in c.execute(
                "SELECT * FROM schedule WHERE state IN ('planned','running','review','sent')"
            ):
                old = json.loads(row["body"])
                if old["manager"] != job["manager"]:
                    continue
                if old["digest"] == job["digest"]:
                    raise ValueError("Video đã được giao hoặc đang chờ đăng.")
                if old["slug"] == job["slug"] and (
                    old["at"] == job["at"]
                    or (old["workspace"], old["sid"]) == (job["workspace"], job["sid"])
                ):
                    raise ValueError("Trang đã có lịch cho story hoặc khung giờ này.")
        exists = c.execute("SELECT state FROM schedule WHERE id=?", (job["id"],)).fetchone()
        if exists and exists["state"] != "draft":
            raise ValueError("Lịch đã thay đổi.")
        c.execute(
            "INSERT OR REPLACE INTO schedule(id,at,state,body) VALUES (?,?,?,?)",
            (job["id"], job["at"], state, json.dumps(job)),
        )


def approve(path, root, job, now):
    if job["at"] <= now:
        raise ValueError("Chọn giờ đăng trong tương lai.")
    check(root, job)
    validate_source(root, job)
    _insert(path, job, "planned")


def cancel(path, key):
    with store(path) as c:
        if not c.execute(
            "UPDATE schedule SET state='cancelled' WHERE id=? AND state IN ('draft','planned','missed','blocked')",
            (key,),
        ).rowcount:
            raise ValueError("Lịch đã được giao hoặc đã hủy.")


def claim(path, now):
    with store(path) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE schedule SET state='missed' WHERE state='planned' AND at<?", (now - 60,))
        r = c.execute(
            "SELECT * FROM schedule WHERE state='planned' AND at<=? ORDER BY at LIMIT 1", (now,)
        ).fetchone()
        if r:
            c.execute("UPDATE schedule SET state='running' WHERE id=?", (r["id"],))
            return json.loads(r["body"])


def finish(path, key, state, note=""):
    with store(path) as c:
        c.execute(
            "UPDATE schedule SET state=?, note=? WHERE id=? AND state IN ('running','review')",
            (state, note, key),
        )


def reconcile(path, root, job):
    result = data.read(root / "pages" / job["slug"] / "posts" / ("studio-" + job["id"]) / "post.json")
    if result.get("status") == "posted" and result.get("verified") is True:
        finish(path, job["id"], "sent")
        return True
    return False


def tick(path, root):
    if not path.exists():
        return
    job = claim(path, time.time())
    if not job:
        return
    state = "blocked"
    try:
        check(root, job)
        validate_source(root, job)
        if time.time() > job["at"] + 60:
            return finish(path, job["id"], "missed")
        state = "review"
        data.run(root, ["post"], gate=True, payload=job)
        if not reconcile(path, root, job):
            finish(path, job["id"], "review", "Chưa xác minh đăng thành công.")
    except data.Blocked as e:
        finish(path, job["id"], "blocked", str(e))
    except Exception as e:  # noqa: BLE001 - any unexpected dispatch outcome must stay locked for review
        finish(
            path,
            job["id"],
            state,
            str(e) if isinstance(e, ValueError) else "Kiểm tra tệp và nhật ký trước khi tiếp tục.",
        )

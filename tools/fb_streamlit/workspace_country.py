"""Local workspace identities and exclusive Facebook Page assignments.

The authority lives outside portable story directories. A copied story can carry
its provenance, but can never assign a Page or authorize publishing.
"""
import json
import os
import sqlite3
import uuid
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import paths
import stories


@lru_cache
def _resource(name):
    return json.loads((Path(__file__).parent / "countries" / name).read_text(encoding="utf8"))


def locales():
    return _resource("locales.json")


def flag(code):
    return "".join(chr(ord(c) + 127397) for c in code) if code in locales() else ""


def icon(code):
    raw = _resource("flags.json").get(code)
    return "data:image/svg+xml;base64," + raw if raw else ""


def label(config, fallback=""):
    if not config:
        return fallback
    return f'{flag(config["country"])} {config["name"]}'


def registry_path():
    return paths.data_dir() / "workspace-countries.sqlite3"


def key(ws):
    return os.path.normcase(str(Path(ws).resolve()))


def _read(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='registry'").fetchone():
        return {"revision": 0, "items": {}}
    row = db.execute("SELECT body FROM registry WHERE id=1").fetchone()
    return json.loads(row[0]) if row else {"revision": 0, "items": {}}


def registry():
    path = registry_path()
    if not path.exists():
        return {"revision": 0, "items": {}}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return _read(db)


def get(ws, doc=None):
    return (doc or registry())["items"].get(key(ws), {}) if ws else {}


def origin(cfg):
    if not cfg:
        return {}
    return {k: cfg[k] for k in ("workspace_id", "country", "language")}


def page_key(page):
    # Slugs and owning browser profiles can change during a scan.
    url = urlsplit(str(page.get("url") or "").strip())
    pid = str(page.get("page_id") or "").strip() or parse_qs(url.query).get("id", [""])[0]
    if not pid and url.path.strip("/").isdigit():
        pid = url.path.strip("/")
    if pid:
        return "id:" + pid
    if not url.hostname or not url.path.strip("/") or url.path.lower() == "/profile.php":
        raise ValueError("Fanpage thiếu mã Trang hoặc đường dẫn định danh.")
    return "url:" + url.hostname.lower().removeprefix("www.") + url.path.rstrip("/").casefold()


def owner(doc, page):
    ident = page_key(page)
    return next((cfg for cfg in doc["items"].values() if ident in cfg["pages"]), {})


def allowed(cfg, page):
    try:
        return bool(cfg and cfg["active"] and page_key(page) in cfg["pages"])
    except ValueError:
        return False


def matches(cfg, story):
    recorded = story.get("origin") or {}
    if not cfg:
        return not recorded
    return (isinstance(recorded, dict) and bool(recorded.get("language"))
            and (recorded.get("workspace_id"), recorded.get("country")) == (cfg["workspace_id"], cfg["country"]))


def check_story(ws, story, cfg=None):
    cfg = get(ws) if cfg is None else cfg
    if cfg and not cfg["active"]:
        raise ValueError("Workspace đang tạm dừng.")
    if not matches(cfg, story):
        raise ValueError("Story không thuộc workspace và quốc gia này.")


def authorization(ws, page, cfg=None):
    cfg = get(ws) if cfg is None else cfg
    if not cfg:
        raise ValueError("Hãy chọn quốc gia và liên kết Fanpage trong Cấu hình → Workspace.")
    if not allowed(cfg, page):
        raise ValueError("Workspace đã tạm dừng hoặc Fanpage không còn liên kết.")
    return {"workspace_id": cfg["workspace_id"], "country": cfg["country"],
            "binding": cfg["pages"][page_key(page)]}


def post_scope(ws, sid, page):
    cfg = get(ws)
    scope = authorization(ws, page, cfg)
    story = stories.load_story(ws, sid)
    check_story(ws, story, cfg)
    folder = story["folder"]
    if any((folder / name).is_symlink() for name in ("story.json", stories.CAPTION_FILE, stories.SEO_FILE)):
        raise ValueError("Không dùng tệp liên kết cho nội dung đăng.")
    for step in ("b1", "b2", "b3", "b4"):
        block = story.get(step) or {}
        if "origin" in block and not matches(cfg, block):
            raise ValueError(f"Nội dung {step.upper()} thuộc workspace khác.")
    return {**scope, "language": story["origin"]["language"]}


def post_allowed(post, page):
    """A previous Page owner must not send comments or schedule a repost after a move."""
    ws = post.get("workspace")
    if not ws:
        return False
    try:
        expected = authorization(ws, page)
    except (ValueError, OSError):
        return False
    return all((post.get("origin") or {}).get(k) == v for k, v in expected.items())


@stories.serialized
def configure(ws, name, code, language, active, pages, revision, *, transfers=None):
    """Compare and swap the full Page selection. A transfer must name its old owner."""
    ws = Path(ws).resolve()
    name, language = name.strip(), language.strip()
    if not ws.is_dir() or not name or code not in locales() or not language:
        raise ValueError("Chọn thư mục, tên, quốc gia và ngôn ngữ hợp lệ.")
    if len(name) > 80 or len(language) > 60:
        raise ValueError("Tên hoặc ngôn ngữ quá dài.")
    selected = {page_key(p) for p in pages}
    if len(selected) != len(pages):
        raise ValueError("Có hai hồ sơ cùng quản lý một Fanpage. Chỉ chọn một lần.")
    path = registry_path()
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS registry(id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        doc = _read(db)
        if revision != doc["revision"]:
            raise ValueError("Liên kết đã thay đổi. Tải lại trang trước khi lưu.")
        old = get(ws, doc)
        if old and old["country"] != code:
            raise ValueError("Dùng workspace mới cho quốc gia khác để tránh gắn nhầm bài cũ.")
        previous = old.get("pages", {})
        bindings = {k: previous.get(k) or uuid.uuid4().hex for k in sorted(selected)}
        for cfg in doc["items"].values():
            if cfg is old:
                continue
            for ident in selected.intersection(cfg["pages"]):
                if (transfers or {}).get(ident) != cfg["workspace_id"]:
                    raise ValueError("Cần xác nhận chuyển Fanpage từ " + cfg["name"])
                del cfg["pages"][ident]
        cfg = dict(workspace_id=old.get("workspace_id") or uuid.uuid4().hex,
                   path=str(ws), name=name, country=code, language=language,
                   active=bool(active), pages=bindings)
        doc["items"][key(ws)] = cfg
        doc["revision"] += 1
        db.execute("INSERT OR REPLACE INTO registry VALUES(1,?)", (json.dumps(doc),))
    if not old:
        # First-time adoption only. Never replace provenance on copied stories.
        for sid in stories.list_story_ids(ws):
            story = stories.load_story(ws, sid)
            if not story.get("_corrupt") and "origin" not in story:
                stories.save_story(ws, sid, dict(story, origin=origin(cfg)), preserve_time=True)
    return cfg

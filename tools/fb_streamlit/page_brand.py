"""Versioned local Page drafts, scoped to a specific workspace binding."""
import hashlib
import io
import json
import os
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image, UnidentifiedImageError
import paths
import studio_data as data
import workspace_country as country


def target(ws, snapshot, slug):
    page = snapshot.pages[slug]
    scope = country.authorization(ws, page)
    pid = str(page.get("page_id") or "")
    account = snapshot.accounts.get(page["fb_uid"], {})
    if not page["active"] or not pid.isdigit() or not account.get("ixbrowser_id"):
        raise ValueError("Cần Trang đang hoạt động có Page ID và hồ sơ ixBrowser.")
    return dict(scope, pid=pid, slug=slug, uid=page["fb_uid"],
                profile=str(account["ixbrowser_id"]), current=page["name"])


def folder(t):
    key = hashlib.sha256(json.dumps([t[k] for k in (
        "workspace_id", "country", "binding", "pid")]).encode()).hexdigest()
    return paths.data_dir() / "page-branding" / key


def history(t):
    return sorted(folder(t).glob("*.json"), reverse=True)


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def avatar(t, record):
    return folder(t) / (record["image"] + ".png")


def save(t, name, raw, expected):
    name = name.strip()
    if not name or len(name) > 100 or not name.isprintable():
        raise ValueError("Tên Trang cần từ 1 đến 100 ký tự trên một dòng.")
    if not raw or len(raw) > 10 * 1024**2:
        raise ValueError("Chọn ảnh PNG, JPEG hoặc WebP tối đa 10 MB.")
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width != im.height or not 180 <= im.width <= 4096:
                raise ValueError("Chọn ảnh vuông từ 180 đến 4096 px.")
            buf = io.BytesIO()
            im.convert("RGBA" if "A" in im.getbands() else "RGB").save(buf, "PNG")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise ValueError("Ảnh bị lỗi hoặc sai định dạng.") from None
    png = buf.getvalue()
    record = dict(t, name=name, image=hashlib.sha256(png).hexdigest())
    directory = folder(t)
    directory.mkdir(parents=True, exist_ok=True)
    versions = history(t)
    if next(iter(versions), None) != expected:
        raise ValueError("Bản nháp đã thay đổi. Hãy tải lại.")
    if expected and read(expected) == record:
        return expected
    image = avatar(t, record)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp) / "stage"
        stage.write_bytes(png)
        os.replace(stage, image)
        stage.write_text(json.dumps(record, ensure_ascii=False), encoding="utf8")
        dest = directory / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".json")
        os.replace(stage, dest)
    return dest


def audit(t, message):
    with (folder(t) / "activity.log").open("a", encoding="utf8") as log:
        log.write(f"{datetime.now():%d/%m %H:%M:%S} · {message}\n")


def check(ws, t, version):
    fresh = target(ws, data.snapshot(data.manager(), posts=False), t["slug"])
    if fresh != t or history(t)[:1] != [version]:
        raise ValueError("Liên kết hoặc bản nháp đã thay đổi.")
    rec = read(version)
    if any(rec.get(k) != v for k, v in t.items()):
        raise ValueError("Thông tin Trang đã đổi. Hãy lưu lại bản nháp.")
    image = avatar(t, rec)
    if hashlib.sha256(image.read_bytes()).hexdigest() != rec["image"]:
        raise ValueError("Ảnh đã thay đổi.")
    return rec


def apply(ws, t, version, field):
    if field not in ("avatar", "name"):
        raise ValueError("Thao tác không hợp lệ.")
    rec = check(ws, t, version)
    label = "Avatar" if field == "avatar" else "Tên"
    audit(t, f"{label} · bắt đầu · {version.stem}")
    try:
        output = data.run(data.manager(), ["brand", t["slug"], field],
                          payload=dict(ws=str(ws), target=t, version=version.name), timeout=330)
        result = json.loads(output.splitlines()[-1])
        status = result["status"]
    except (ValueError, OSError, subprocess.TimeoutExpired, IndexError, KeyError):
        status = "Chưa xác minh. Kiểm tra Facebook trước khi thử lại."
    audit(t, f"{label} · {rec['name']} · {status}")
    return status


def execute(fbpm, ws, slug, field, payload):
    t = payload["target"]
    if slug != t["slug"] or field not in ("avatar", "name"):
        raise ValueError("Sai Trang hoặc thao tác.")
    version = folder(t) / payload["version"]
    with fbpm.queue_lock("profiles", "brand"):
        rec = check(ws, t, version)
        profile = fbpm.profile_of(slug)
        if profile != fbpm.Profile("ixbrowser", t["profile"]):
            raise ValueError("Hồ sơ đã đổi.")
        params = dict(action="look", fb_uid=t["uid"], page_id=t["pid"],
                      page_url="https://www.facebook.com/profile.php?id=" + t["pid"],
                      file=str(Path(__file__).with_name("brand_browser.py")),
                      field=field, name=rec["name"], current=t["current"],
                      image=str(avatar(t, rec)))
        if field == "name":
            os.environ[fbpm.KEEP_ENV] = str(os.getpid())
        result = {}
        try:
            result = fbpm.harness(params, timeout=240, profile=profile)["out"]
        finally:
            if field == "name" and not result.get("keep") and profile in fbpm._KEPT:
                fbpm._close_profile(profile, fbpm._KEPT.pop(profile)[0])
        print(json.dumps(result))

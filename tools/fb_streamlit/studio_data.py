"""Read the sibling FBPageManager install without importing or starting its workers."""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


def manager():
    return Path(
        os.environ.get("FBPM_ROOT") or Path(__file__).resolve().parents[3] / "FBPageManager"
    ).resolve()


@dataclass
class Snapshot:
    pages: dict = field(default_factory=dict)
    accounts: dict = field(default_factory=dict)
    posts: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


def read(file, warnings=None):
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    if warnings is not None:
        warnings.append("Không đọc được " + "/".join(file.parts[-3:]))
    return {}


def visible(path, root):
    try:
        return path.resolve().is_relative_to(root.resolve()) and path.is_file()
    except OSError:
        return False


def snapshot(root, posts=True):
    data = Snapshot()
    cfg = root / "config"
    if not (root / "pages").is_dir():
        data.warnings.append("Chưa tìm thấy FBPageManager. Kiểm tra FBPM_ROOT trong Cấu hình.")
        return data
    allowed = read(cfg / "page-allowlist.json", data.warnings)
    profiles = read(cfg / "profiles.json", data.warnings)
    data.settings = read(cfg / "settings.json")
    for acc in profiles.get("accounts") or []:
        if isinstance(acc, dict) and acc.get("fb_uid"):
            data.accounts[acc["fb_uid"]] = {
                k: acc.get(k)
                for k in (
                    "fb_uid",
                    "fb_name",
                    "browser",
                    "checkpoint",
                    "scanned_at",
                    "gpm_name",
                    "profile_name",
                )
            }
    for file in sorted((root / "pages").glob("*/page.json")):
        if not visible(file, root / "pages"):
            continue
        m = read(file, data.warnings)
        slug, uid = file.parent.name, m.get("fb_uid")
        if m.get("slug", slug) != slug or not isinstance(uid, (str, int)):
            data.warnings.append("Sai định danh Trang " + slug)
            continue
        acc = data.accounts.get(uid)
        reason = ""
        scope = m.get("scope") or {}
        if not uid or allowed.get(slug) != uid:
            reason = "Ngoài phạm vi"
        elif not isinstance(scope, dict) or scope.get("status", "active") != "active":
            reason = "Tạm dừng"
        elif not acc or acc.get("checkpoint"):
            reason = "Cần xác minh tài khoản"
        elif not m.get("url"):
            reason = "Thiếu URL Trang"
        m.update(slug=slug, name=m.get("name") or slug, active=not reason, reason=reason)
        data.pages[slug] = m
        if posts:
            for p in (file.parent / "posts").glob("*/post.json"):
                if visible(p, file.parent) and (post := read(p, data.warnings)):
                    post.update(slug=slug, folder=p.parent.name)
                    data.posts.append(post)
    data.posts.sort(key=post_time, reverse=True)
    return data


def post_time(post):
    history = post.get("history")
    last = history[-1] if isinstance(history, list) and history else {}
    return str(
        post.get("posted_at") or (last.get("at") if isinstance(last, dict) else "") or post["folder"]
    )


def page(root, slug):
    m = snapshot(root, posts=False).pages.get(slug)
    if not m or not m["active"] or not slug or slug.startswith("-"):
        raise ValueError("Trang ngoài phạm vi hoặc tài khoản chưa sẵn sàng.")
    return m


class Blocked(ValueError):
    """Known pre-submission rejection, before a ready folder was created."""


def run(root, args, *, timeout=1800, gate=False, payload=None):
    script = Path(__file__).with_name("studio_gate.py") if gate else root / "tools/fbpm.py"
    if not gate and args[0] in (
        "dashboard_sync",
        "sync_ren_muse",
        "sync_followup_assets",
        "catchup_worker",
    ):
        script = root / "tools" / (args[0] + ".py")
        args = args[1:]
    env = os.environ.copy()
    env.pop("FBPM_ALLOW_REUP_STUDIO", None)
    env.pop("PYTHONPATH", None)
    # Never route a user-supplied command string through a shell.
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        cwd=root,
        env=env,
        input=json.dumps(payload) if gate else "",
        capture_output=True,
        check=False,
        encoding="utf8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        if gate and "STUDIO_BLOCKED" in result.stderr:
            raise Blocked(
                "Chưa giao bài. Kiểm tra giờ đăng, hạn mức, việc dùng trùng và nguồn Reel trong kho gốc."
            )
        raise ValueError(
            f"FBPageManager báo lỗi {result.returncode}. Kiểm tra nhật ký trước khi thử lại."
        )
    output = re.sub(r"(?i)(token|password|api[_-]?key|bearer)\s*[:= ]\s*\S+", r"\1 ***", result.stdout)
    return output[-5000:]


def archives(ws):
    trash = ws / ".trash"
    if not trash.is_dir() or trash.resolve() != ws.resolve() / ".trash":
        return []
    return sorted(
        [
            d.name
            for d in trash.iterdir()
            if d.is_dir()
            and d.resolve().parent == trash.resolve()
            and not d.is_symlink()
            and re.fullmatch(r"story_\d{3,}__\d{8}-\d{6}(-\d+)?", d.name)
        ],
        reverse=True,
    )


def restore(ws, name):
    if name not in archives(ws):
        raise ValueError("Không tìm thấy bản lưu trữ.")
    dest = ws / name.split("__")[0]
    if dest.exists() or dest.is_symlink():
        raise ValueError("Mã story đã được sử dụng. Không ghi đè thư mục hiện tại.")
    (ws / ".trash" / name).rename(dest)


def import_series(ws, base, file):
    import stories

    if not visible(file, base) or file.name != "series.json":
        raise ValueError("Không tìm thấy series trong kho đã chọn.")
    folder = file.parent
    meta = read(file)
    video = folder / (meta.get("video") or "tap-1.mp4")
    text = folder / (meta.get("ep1") or "tap-1.txt")
    if (
        not visible(text, folder)
        or not visible(video, folder)
        or text.suffix.lower() != ".txt"
        or video.suffix.lower() != ".mp4"
    ):
        raise ValueError("Thiếu MP4 hoặc caption của tập 1.")
    caption = text.read_text(encoding="utf-8-sig").strip()
    if not caption:
        raise ValueError("Caption trống.")
    with video.open("rb") as stream:
        sid = stories.create_story(ws, topic=str(meta.get("title") or folder.name), input_text=caption)[
            "id"
        ]
        try:
            stories.save_step_text(ws, sid, "b1", caption)
            stories.save_video(ws, sid, stream, method="Ren Muse")
        except OSError as e:
            raise ValueError(
                f"Đã tạo {sid} nhưng chưa chép đủ dữ liệu. Kiểm tra dung lượng ổ đĩa."
            ) from e
    return sid, str(video.resolve())

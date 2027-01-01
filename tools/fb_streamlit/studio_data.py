"""Read the sibling FBPageManager install without importing or starting its workers."""

import hashlib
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
                    "ixbrowser_id",
                    "ixbrowser_name",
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


def scan_report(before, after):
    """Compare persisted data, not the CLI listing of every Page in the workspace."""
    added = [uid for uid in after.accounts if uid not in before.accounts]
    updated = [
        uid
        for uid, acc in after.accounts.items()
        if uid in before.accounts and acc != before.accounts[uid]
    ]
    affected = set(added + updated)
    pages = [k for k, p in after.pages.items() if p["fb_uid"] in affected and p["active"]]
    return {
        "added": added,
        "updated": updated,
        "removed": len(before.accounts.keys() - after.accounts.keys()),
        "pages": pages,
    }


def account_version(root):
    files = (root / "config/profiles.json", root / "config/page-allowlist.json")
    return [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]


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


class Expired(ValueError):
    """The posting window closed before submission."""


class Blocked(ValueError):
    """Known pre-submission rejection, before a ready folder was created."""


def run(root, args, *, timeout=1800, gate=False, payload=None):
    script = Path(__file__).with_name("studio_gate.py") if gate else root / "tools/fbpm.py"
    if not gate and args[0] in (
        "brand",
        "remove-account",
        "remove-fanpage",
        "remove-fanpages",
        "ix-profiles",
        "telegram",
        "tg",
        "studio-follow",
        "page-verify",
        "page-delete",
        "page-edit",
    ):
        script = Path(__file__).with_name("studio_ops.py")
    env = os.environ.copy()
    env.pop("FBPM_ALLOW_REUP_STUDIO", None)
    env.pop("PYTHONPATH", None)
    # Never route a user-supplied command string through a shell.
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        cwd=root,
        env=env,
        input=json.dumps(payload) if payload is not None else "",
        capture_output=True,
        check=False,
        encoding="utf8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        if args[0] in ("remove-account", "remove-fanpage", "remove-fanpages"):
            subject = "Fanpage" if args[0] in ("remove-fanpage", "remove-fanpages") else "Tài khoản"
            if "ACCOUNT_CHANGED" in result.stderr:
                raise ValueError("Dữ liệu đã thay đổi. Tải lại danh sách rồi thử lại.")
            if "ACCOUNT_BUSY" in result.stderr:
                raise ValueError(
                    f"{subject} còn lịch chờ hoặc đang chạy. Kiểm tra Lịch đăng trước khi gỡ."
                )
            raise ValueError("Không thể gỡ mục đã chọn. Kiểm tra cấu hình FBPageManager.")
        if gate and "STUDIO_REST_EXPIRED" in result.stderr:
            raise Expired("Hết khung giờ trước khi tài khoản nghỉ đủ.")
        if gate and "STUDIO_EXPIRED" in result.stderr:
            raise Expired("Đã hết thời gian đăng của lượt này.")
        if gate and "STUDIO_BLOCKED" in result.stderr:
            raise Blocked("Chưa giao bài. Kiểm tra giờ đăng, quyền Trang, hạn mức và nội dung trùng.")
        if args[0].startswith("ix-") or "--ixbrowser" in args:
            # Map known failures without exposing raw browser output or credentials.
            details = result.stderr
            if "Không quét thành công profile ixBrowser nào" in details:
                # In bulk mode the manager reports per-profile failures on stdout.
                details += "\n" + result.stdout
            network = re.search(r"FB_NETWORK: (ERR_[A-Z0-9_]{1,64})\b", details)
            if network:
                code = network.group(1)
                reason = (
                    "Kết nối tới Facebook bị ngắt"
                    if code == "ERR_CONNECTION_RESET"
                    else "Không tải được Facebook"
                )
                raise ValueError(
                    f"{reason} ({code}). Kiểm tra mạng và proxy của hồ sơ ixBrowser, "
                    "rồi thử lại bằng nút Kiểm tra kết nối."
                )
            for marker, message in (
                ("IX_BUSY", "Hồ sơ đang mở. Đóng cửa sổ ixBrowser của hồ sơ rồi thử lại."),
                ("Dùng ix-link", "Tài khoản đã gắn hồ sơ khác. Dùng Liên kết hồ sơ để chuyển."),
                (
                    "Cần đúng một tài khoản",
                    "Kiểm tra tài khoản Facebook đăng nhập trong hồ sơ ixBrowser.",
                ),
                ("UID Facebook", "UID Facebook không khớp. Kiểm tra lại hồ sơ đã chọn."),
                ("CHECKPOINT", "Xác minh tài khoản Facebook trong ixBrowser trước khi quét lại."),
                ("Không đọc được Trang", "Không đọc được Fanpage. Dữ liệu cũ được giữ nguyên."),
                ("khớp tên/ID", "Không tìm thấy hồ sơ duy nhất. Quét lại danh sách và chọn theo ID."),
                ("Không có profile ixBrowser", "Không có hồ sơ phù hợp. Kiểm tra danh sách loại trừ."),
            ):
                if marker in details:
                    raise ValueError(message)
            if args[0] == "ix-profiles" or "IX_API:" in details:
                raise ValueError("Kiểm tra ixBrowser, trạng thái đăng nhập và Local API.")
            raise ValueError(
                "Thao tác ixBrowser thất bại. Kiểm tra đăng nhập Facebook và liên kết hồ sơ."
            )
        raise ValueError(
            f"FBPageManager báo lỗi {result.returncode}. Kiểm tra nhật ký trước khi thử lại."
        )
    if args[0] == "ix-profiles":
        # Structured ID/name data must not be truncated like a CLI log.
        return result.stdout
    if args[0] == "scan":
        # Keep scan warnings even when the trailing page listing exceeds the log limit.
        return "\n".join(
            line.strip() for line in result.stdout.splitlines() if line.lstrip().startswith("⚠")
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


def story_post(root, slug, name):
    page(root, slug)
    if not re.fullmatch(r"studio-[a-f0-9]{32}", name):
        raise ValueError("Mã bài không hợp lệ.")
    file = root / "pages" / slug / "posts" / name / "post.json"
    if not visible(file, root / "pages" / slug) or (post := read(file)).get("source") != "sstorytool":
        raise ValueError("Không tìm thấy bài StoryTool.")
    return post

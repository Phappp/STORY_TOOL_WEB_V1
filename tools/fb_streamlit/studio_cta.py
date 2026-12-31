"""Workspace CTA list and the first comment for a StoryTool Reel."""

import random
import re
from pathlib import Path
from urllib.parse import urlsplit

import stories


def lines(text):
    return list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))


def choices(ws):
    path = Path(ws) / "cta.txt"
    if path.is_symlink():
        raise ValueError("Không đọc CTA từ liên kết tệp.")
    return lines(path.read_text(encoding="utf-8-sig")) if path.is_file() else []


@stories.serialized
def save(ws, text):
    options = lines(text)
    if any(len(line) > 300 or re.search(r"https?://", line, re.I) for line in options):
        raise ValueError("Mỗi CTA tối đa 300 ký tự, không kèm link.")
    path = Path(ws) / "cta.txt"
    if path.is_symlink() or path.with_name("cta.txt.tmp").is_symlink():
        raise ValueError("Không thể lưu CTA vào liên kết tệp.")
    stories._write_text(path, "\n".join(options))


def blog_link(story):
    url = str(story.get("link") or "").strip()
    try:
        parsed = urlsplit(url)
        if parsed.scheme in ("https", "http") and parsed.hostname and not parsed.username and not re.search(r"\s", url):
            return url
    except ValueError:
        pass
    return ""


def comment(ws, sid, *, remaining=None):
    """Keep a previously selected CTA when re-opening the same Reel."""
    options = choices(ws)
    if not options:
        return ""
    url = blog_link(stories.load_story(ws, sid))
    if not url:
        raise ValueError(f"{sid} chưa có link blog B5.")
    path = stories.story_dir(ws, sid) / "tap2.txt"
    if path.is_symlink():
        raise ValueError("Không đọc bình luận từ liên kết tệp.")
    if path.is_file():
        saved = path.read_text(encoding="utf-8-sig").strip()
        if saved in {f"{cta}\n{url}" for cta in options}:
            return saved
    if remaining is None:
        return random.choice(options) + "\n" + url
    if not remaining:
        remaining.extend(options)
        random.shuffle(remaining)
    return remaining.pop() + "\n" + url


def validate(ws, sid, text):
    url = blog_link(stories.load_story(ws, sid))
    if not url or not text.endswith("\n" + url):
        raise ValueError(f"{sid} đã đổi link B5. Cần duyệt lại bình luận.")


@stories.serialized
def persist(ws, sid, text):
    """Save the exact approved comment. Never redraw during dispatch or verification."""
    validate(ws, sid, text)
    path = stories.story_dir(ws, sid) / "tap2.txt"
    if path.is_symlink() or path.with_name("tap2.txt.tmp").is_symlink():
        raise ValueError("Không ghi bình luận qua liên kết tệp.")
    stories._write_text(path, text)

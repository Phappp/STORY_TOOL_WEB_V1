"""Optional Page API for StoryTool text and photo posts. No tokens in jobs, URLs or CLI."""

import os
import re
from pathlib import Path

import httpx


def credentials(page_id):
    page = str(page_id)
    version = os.getenv("FB_GRAPH_VERSION", "")
    if not re.fullmatch(r"[0-9]+", page):
        raise ValueError("Trang chưa có Page ID.")
    token = os.getenv("FB_PAGE_TOKEN_" + page)
    if not token or not re.fullmatch(r"v[0-9]+\.[0-9]+", version):
        raise ValueError("Cần FB_GRAPH_VERSION và FB_PAGE_TOKEN_" + page + " để đăng bài chữ hoặc ảnh.")
    return version, token


def api(page_id, transport=None):
    version, token = credentials(page_id)
    return httpx.Client(
        base_url=f"https://graph.facebook.com/{version}/",
        headers={"Authorization": f"Bearer {token}"},
        timeout=90,
        transport=transport,
    )


def identity(client, page):
    me = client.get("me", params={"fields": "id"}).raise_for_status().json()
    if str(me.get("id")) != page:
        raise ValueError("Token không khớp Page ID.")


def verify(client, page, key):
    if not re.fullmatch(page + r"_[0-9]+", key):
        raise ValueError("Mã bài không khớp Page ID.")
    post = client.get(key, params={"fields": "id,permalink_url,from"}).raise_for_status().json()
    url = post.get("permalink_url")
    if post.get("id") != key or str((post.get("from") or {}).get("id")) != page or not url:
        raise ValueError("Chưa xác minh được bài.")
    return {"verified": True, "url": url}


def publish(job, persist, transport=None):
    page = str(job["page_id"])
    with api(page, transport) as client:
        identity(client, page)
        if job["kind"] == "photo":
            with Path(job["media"]).open("rb") as f:
                r = client.post(page + "/photos", data={"caption": job["caption"]}, files={"source": f})
            result = r.raise_for_status().json()
            key = result.get("post_id")
        else:
            result = (
                client.post(page + "/feed", data={"message": job["caption"]}).raise_for_status().json()
            )
            key = result.get("id")
        persist(result)
        return verify(client, page, str(key))

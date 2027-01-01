"""Read-only Reel previews and compact posting lists shared by Stock and Autopost."""
import base64
import io
from functools import lru_cache
from html import escape

import streamlit as st
from PIL import Image

import stories
import studio_data as data
import studio_jobs as jobs
from country_ui import flag_html
from studio_ui import normalize, when

LABELS = {**jobs.STATES, "ready": "Sẵn sàng", "posted": "Đã đăng", "sent": "Đã đăng"}


@lru_cache(maxsize=128)
def _thumbnail(path, mtime, size):
    # Only transfer a small local preview. The original image is opened in the dialog.
    with Image.open(path) as image:
        image.thumbnail((560, 560))
        output = io.BytesIO()
        image.convert("RGB").save(output, format="JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def cover(ws, sid):
    try:
        path = stories.image_of(ws, sid)
        if path and data.visible(path, stories.story_dir(ws, sid)):
            stat = path.stat()
            src = _thumbnail(path, stat.st_mtime_ns, stat.st_size)
            return f'<img src="{src}" alt="Ảnh B2 · {escape(sid)}" loading="lazy">'
    except (OSError, ValueError, Image.DecompressionBombError):
        pass
    return '<span class="reel-empty">B4</span>'


def paginate(items, key, size=12):
    if len(items) <= size:
        return items
    pages = (len(items) + size - 1) // size
    page = st.selectbox("Trang", range(1, pages + 1), key=key, label_visibility="collapsed",
                        format_func=lambda n: f"Trang {n}/{pages} · {len(items)} bài")
    return items[(page - 1) * size:page * size]


def schedule(sid):
    st.session_state.studio_story = sid
    st.session_state.pending_nav = "calendar"
    st.rerun()


def badge(state):
    tone = {"ready": "green", "posted": "blue", "sent": "blue", "running": "amber",
            "planned": "amber", "draft": "grey"}.get(state, "red")
    return f'<span class="reel-status {tone}">{escape(LABELS.get(state, state))}</span>'


def story_tag(item):
    code = item.get("origin", {}).get("country")
    return f'<strong class="ws-item">{flag_html(code)}{escape(item["sid"])}</strong>'


@st.dialog("Chi tiết Reel", width="large")
def detail(ws, item, may_schedule=False):
    sid = item["sid"]
    delete_key = "reel_delete_confirm_" + sid
    left, right = st.columns([1, 1.25], gap="medium")
    try:
        folder = stories.story_dir(ws, sid)
        video = stories.video_of(ws, sid)
        image = stories.image_of(ws, sid)
        if video and data.visible(video, folder):
            left.video(str(video))
        if image and data.visible(image, folder):
            with left.expander("Ảnh B2"):
                st.image(str(image), width="stretch")
    except (OSError, ValueError):
        left.caption("Không tìm thấy media trong workspace.")
    with right:
        st.html('<div class="reel-meta">' + story_tag(item) + badge(item["state"]) + '</div>')
        if item.get("page"):
            st.html('<div class="reel-by">' + escape(item["page"]) + ' · ' + escape(item["stamp"]) + '</div>')
        st.html('<div class="ap-copy">' + escape(item["caption"]) + '</div>')
        post = item.get("post")
        if post:
            follow = post.get("followup") or {}
            ai = "Bật" if post.get("ai_label", post.get("ai_generated")) else "Tắt"
            status = "Đã xác minh" if post.get("verified") else "Cần đối soát"
            st.caption(f'{status} · {item["profile"]} · Nhãn AI {ai}')
            st.caption(f'Lượt xem {follow.get("views", "—")} · Bình luận {follow.get("comments", "—")}')
            if follow.get("last_check"):
                st.caption("Cập nhật lần cuối · " + str(follow["last_check"]))
        if item.get("comment"):
            st.caption(item.get("comment_label", "Bình luận đầu tiên"))
            st.html('<div class="ap-comment">' + escape(item["comment"]) + '</div>')
        if item.get("note"):
            st.caption(item["note"])
        if item.get("blog"):
            st.link_button("Xem bài blog", item["blog"], icon=":material/open_in_new:")
        if post:
            if str(post.get("url", "")).startswith("https://"):
                st.link_button("Mở trên Facebook", post["url"])
            elif str(item.get("page_url", "")).startswith("https://"):
                st.link_button("Mở Fanpage", item["page_url"], help="Chưa có đường dẫn trực tiếp đến Reel.")
        if may_schedule and st.button("Lập lịch", type="primary", key="detail_plan"):
            schedule(sid)
        if may_schedule:
            if st.button("Xóa story", key="detail_delete", icon=":material/delete:"):
                st.session_state[delete_key] = True
                st.rerun()
            if st.session_state.get(delete_key):
                st.warning("Story sẽ được chuyển vào .trash và có thể khôi phục lại.")
                confirm, cancel = st.columns(2, gap="small")
                if confirm.button("Xóa và chuyển vào .trash", type="primary", key="detail_delete_confirm"):
                    try:
                        stories.archive_story(ws, sid)
                    except (OSError, ValueError) as exc:
                        st.error(f"Không thể xóa {sid}: {exc}")
                    else:
                        st.session_state.pop(delete_key, None)
                        st.success(f"Đã chuyển {sid} vào .trash.")
                        st.rerun()
                if cancel.button("Hủy", key="detail_delete_cancel"):
                    st.session_state.pop(delete_key, None)
                    st.rerun()


def gallery(ws, items, cfg):
    enabled = bool(cfg.get("active") and cfg.get("pages"))
    shown = paginate(items, "reel_gallery_page")
    with st.container(key="reel_gallery"):
        for item in shown:
            sid = item["sid"]
            with st.container(key="reel_card_" + sid, border=True):
                blog = (f'<a href="{escape(item["blog"])}" target="_blank" rel="noopener noreferrer">Blog ↗</a>'
                        if item["blog"] else "")
                st.html(f'<div class="reel-cover">{cover(ws, sid)}</div>'
                        f'<div class="reel-copy"><div class="reel-meta">{story_tag(item)}{blog}</div>'
                        f'<div class="reel-caption">{escape(item["caption"])}</div></div>')
                preview, plan = st.columns([1, 1], gap="small")
                if preview.button("Xem Reel", key="reel_open_" + sid, use_container_width=True):
                    detail(ws, item, enabled)
                if plan.button("Lập lịch", type="primary", key="stock_plan_" + sid, disabled=not enabled,
                               help=None if enabled else "Bật workspace và liên kết Fanpage để lập lịch.",
                               use_container_width=True):
                    schedule(sid)


def published(dt, post, snapshot, cfg):
    meta = snapshot.pages[post["slug"]]
    return dict(sid=post.get("story_id") or post["folder"], state="posted", post=post,
                origin=post.get("origin") or cfg, page=meta["name"], profile=jobs.profile_key(meta),
                page_url=meta.get("url"), stamp=dt.strftime("%d/%m · %H:%M"),
                caption=post.get("live_text") or post.get("text") or "")


def post_items(ws, items, schedule, recent, snapshot, cfg):
    if not ws:
        return []
    folder = str(ws.resolve())
    scheduled = [j for j in schedule if j["workspace"] == folder and j["state"] in
                 ("planned", "running", "review", "blocked", "missed")]
    results = [dict(sid=j["sid"], state=j["state"], origin=j.get("origin") or cfg,
                    caption=j["caption"], page=j["name"], profile=j.get("profile_label") or "",
                    stamp=when(j).strftime("%d/%m · %H:%M"), note=j.get("note"), comment=j.get("comment"))
               for j in sorted(scheduled, key=lambda j: j["at"])]
    results.extend(published(dt, p, snapshot, cfg) for dt, p in recent)
    used = {row["sid"] for row in results}
    results.extend(i for i in reversed(items) if i["state"] == "ready" and i["sid"] not in used)
    return results


def post_list(ws, rows, cfg, saved_comment, *, history=False):
    if not history:
        search, status = st.columns([2, 1], gap="small")
        query = normalize(search.text_input("Tìm bài", placeholder="Tìm mã story, caption hoặc Fanpage",
                                            key="reel_search", label_visibility="collapsed")).strip()
        states = list(dict.fromkeys(row["state"] for row in rows))
        choice = status.selectbox("Trạng thái", ["", *states], key="reel_state", label_visibility="collapsed",
                                  format_func=lambda k: LABELS.get(k, "Tất cả trạng thái"))
        rows = [row for row in rows if (not choice or row["state"] == choice)
                and query in normalize(" ".join((row["sid"], row["caption"], row.get("page", ""))))]
    if not rows:
        return st.info("Không có bài phù hợp.")
    shown = paginate(rows, "reel_week_page" if history else "reel_list_page", 20)
    with st.container(key="reel_feed"):
        for i, item in enumerate(shown):
            sid, state = item["sid"], item["state"]
            content, action = st.columns([10, 1], vertical_alignment="center", gap="small")
            caption = " ".join(item["caption"].split()) or "Chưa có caption"
            page = escape(item.get("page") or "Chưa chọn Trang")
            stamp = escape(item.get("stamp") or "Chưa lập lịch")
            info = escape(item.get("profile") or "")
            content.html(f'<div class="reel-line"><div class="reel-thumb">{cover(ws, sid)}</div>'
                         f'<div class="reel-text">{story_tag(item)}<div title="{escape(caption)}">'
                         f'{escape(caption)}</div></div><div class="reel-target" title="{info}">'
                         f'<b>{page}</b><small>{stamp}</small></div>{badge(state)}</div>')
            if action.button("Chi tiết", key=f"reel_detail_{history}_{i}_{sid}", use_container_width=True):
                if post := item.get("post"):
                    follow = post.get("followup") or {}
                    sent = follow.get("ep2_text") and follow.get("ep2_commented_at")
                    item = dict(item, comment=follow.get("ep2_text") or saved_comment(ws, post),
                                comment_label="Bình luận đầu tiên · " + ("Đã gửi" if sent else "Bản lưu · Chưa xác minh"))
                detail(ws, item, state == "ready" and bool(cfg.get("active") and cfg.get("pages")))

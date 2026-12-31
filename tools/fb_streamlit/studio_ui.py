"""Native Content Studio pages. Reruns only read files. Mutations require button events."""

import json
import logging
import sqlite3
import subprocess
import threading
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

import paths
import stories
import streamlit as st
import studio_cta as cta
import studio_data as data
import studio_jobs as jobs
import workspace_country as country
import ui_redesign as ui


def calendar_path():
    return paths.data_dir() / "content-studio.sqlite3"


def local_server():
    # Streamlit returns a null client IP for loopback. Check the configured bind instead.
    return not ui.MOCK_UI and st.get_option("server.address") in ("127.0.0.1", "::1", "localhost")


@st.cache_resource
def start_calendar(file, root):
    def loop():
        while True:
            try:
                # Follow module reloads while Streamlit keeps this worker cached.
                import studio_jobs as scheduler
                scheduler.tick(file, root)
            except Exception:
                logging.getLogger(__name__).exception("Content Studio calendar")
            time.sleep(10)

    worker = threading.Thread(target=loop, name="content-studio", daemon=True)
    worker.start()
    return worker


@st.cache_data(ttl=20, show_spinner=False)
def read_manager(root):
    return data.snapshot(root)


def normalize(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
        if not unicodedata.combining(c)
    )


@st.dialog("Khám phá tính năng", width="large")
def explore():
    items = json.loads(Path(__file__).with_name("studio_features.json").read_text(encoding="utf8"))
    query = normalize(
        st.text_input("Tìm tính năng hoặc lệnh", placeholder="Ví dụ: Stories, verify, Kho story")
    )
    mode = st.radio(
        "Công cụ",
        ["Tất cả", "SStoryTool", "FBPageManager"],
        horizontal=True,
        label_visibility="collapsed",
    )
    with st.container(height=385, border=False):
        for i, (title, key, target) in enumerate(items):
            if mode != "Tất cả" and (mode == "SStoryTool") != (i < 19):
                continue
            if query not in normalize(title + " " + key + " " + ui.VIEW_LABELS[target]):
                continue
            a, b = st.columns([3, 1], vertical_alignment="center")
            a.markdown("**" + title + "**")
            if key:
                a.caption(key)
            if b.button(ui.VIEW_LABELS[target], key=f"discover_{i}", use_container_width=True):
                if target == "settings":
                    st.session_state["studio_settings_tab"] = {
                        "Providers": "Providers",
                        "Thiết lập website": "Website",
                        "CTA bình luận": "CTA",
                    }.get(title, "Workspace")
                if title in ("Khởi tạo bài nháp", "Hẹn giờ từng story", "Bài chữ và bài ảnh"):
                    st.session_state["studio_compose"] = True
                ui._set_nav_from_sidebar(target)
                st.rerun()


def number(x):
    try:
        return int(x or 0)
    except (ValueError, TypeError):
        return 0


def views(p):
    return number((p.get("followup") or {}).get("views"))


def when(job):
    return datetime.fromtimestamp(job["at"], jobs.VN)


def metric(items):
    blocks = []
    for (label, total, text), color in zip(items, ("#96bfff", "#83dcba", "#ffb968", "#79d8dd")):
        blocks.append(
            f'<div style="--tone:{color}"><span>{escape(label)}</span>'
            f"<b>{escape(str(total))}</b><small>{escape(str(text))}</small></div>"
        )
    st.html('<div class="cs-metrics">' + "".join(blocks) + "</div>")


def rows(items, empty="Chưa có dữ liệu"):
    result = []
    for name, desc, status, color in items:
        result.append(
            f"<div><section><b>{escape(str(name))}</b><small>{escape(str(desc))}</small></section>"
            f"<em class='{color}'>{escape(str(status))}</em></div>"
        )
    st.html('<div class="cs-list">' + ("".join(result) or "<p>" + escape(empty) + "</p>") + "</div>")


def graph(posts):
    days = [(datetime.now(jobs.VN).date() - timedelta(days=i)).isoformat() for i in reversed(range(7))]
    count = Counter()
    for p in posts:
        if p.get("status") == "posted":
            count[data.post_time(p)[:10]] += views(p)
    largest = max([1] + [count[d] for d in days])
    chart = "".join(
        f'<div title="{count[d]:,}"><i style="height:{max(2, 94 * count[d] / largest)}px"></i>'
        f"<small>{d[-2:]}</small></div>"
        for d in days
    )
    st.html(
        f'<div class="cs-total">{sum(count[d] for d in days):,} <small>lượt xem theo ngày đăng</small></div>'
        f'<div class="cs-bars">{chart}</div>'
    )


def overview(s, schedule):
    ws = stories.current()
    current = stories.list_stories(ws) if ws else []
    now = datetime.now(jobs.VN)
    day = [j for j in reversed(schedule) if when(j).date() == now.date() and j["state"] != "cancelled"]
    posted = [p for p in s.posts if p.get("status") == "posted" and p.get("source") == "sstorytool"]
    a, b = ui.heading(
        "WORKSPACE", "Tổng quan", now.strftime("Hoạt động trong ngày · %d/%m · Giờ Việt Nam"), actions=2
    )
    ui.nav_button(a, "Lịch đăng", "calendar", "dash_schedule")
    ui.nav_button(b, "Tạo story", "create", "sst-new", True)
    metric(
        [
            (
                "Stories",
                len(current),
                "Workspace hiện tại",
            ),
            ("Fanpage", f"{sum(p['active'] for p in s.pages.values())}/{len(s.pages)}", "Trong phạm vi"),
            ("Lịch hôm nay", len(day), "Lịch từng story"),
            ("Lượt xem", f"{sum(map(views, posted)):,}", f"{len(posted)} bài đã đăng"),
        ]
    )
    a, b = st.columns([1.22, 1])
    with a:
        with st.container(border=True):
            st.markdown("**Lịch hôm nay**")
            rows(
                [
                    (
                        (country.flag(j.get("origin", {}).get("country")) + " " + j["caption"].splitlines()[0]).strip(),
                        f"{when(j):%H:%M} · {j['name']}",
                        jobs.STATES[j["state"]],
                        "blue",
                    )
                    for j in day[:8]
                ],
                "Chưa có lịch cho hôm nay.",
            )
            if st.button("Lập lịch từ story", key="dash_new", use_container_width=True):
                st.session_state["studio_compose"] = True
                st.session_state["pending_nav"] = "calendar"
                st.rerun()
        with st.container(border=True):
            st.markdown("**Bài đăng gần đây**")
            rows(
                [
                    (
                        (country.flag(p.get("origin", {}).get("country")) + " " + (p.get("story_id") or p["folder"])).strip(),
                        s.pages[p["slug"]]["name"],
                        f"{views(p):,} xem",
                        "green",
                    )
                    for p in posted[:5]
                ]
            )
    with b:
        with st.container(border=True):
            st.markdown("**Hiệu suất 7 ngày**")
            graph(posted)
        with st.container(border=True):
            st.markdown("**Cần xử lý**")
            alerts = [
                (p["name"], p["reason"], "Kiểm tra", "red") for p in s.pages.values() if not p["active"]
            ]
            alerts += [
                (j["name"], j["sid"], jobs.STATES[j["state"]], "red")
                for j in schedule
                if j["state"] in ("review", "missed", "blocked")
            ]
            alerts += [
                (s.pages[p["slug"]]["name"], p["folder"], "Đối soát", "red")
                for p in s.posts
                if p.get("status") in ("posting", "failed") and p.get("source") == "sstorytool"
            ]
            rows(alerts[:5], "Không có cảnh báo.")
            ui.nav_button(st, "Xem lịch sử", "history", "dash_history")
    with st.expander("Tiến độ sản xuất"):
        ui.render_overview(details=True)


def page_select(s, key, active=True, *, workspace=None):
    options = [k for k, p in s.pages.items() if (p["active"] or not active)
               and (workspace is None or country.allowed(workspace, p))]
    if not options:
        st.info("Kiểm tra quốc gia, trạng thái và Fanpage trong Cấu hình → Workspace."
                if workspace is not None else "Chưa có Trang phù hợp. Kiểm tra Tài khoản và Fanpage.")
        return None
    return st.selectbox(
        "Fanpage", options, key=key, format_func=lambda k: s.pages[k]["name"] + " · " + k
    )


@st.dialog("Lập lịch Facebook", width="large")
def compose(s, old=None, selected=None):
    ws = stories.current()
    cfg = country.get(ws)
    if old and not country.allowed(cfg, s.pages.get(old["slug"], {})):
        return st.warning("Trang cũ không thuộc workspace đang hoạt động. Hãy lập lịch mới.")
    ids = stories.list_story_ids(ws) if ws else []
    if ws and (not cfg.get("active") or not cfg.get("pages")):
        return st.info("Để đăng Facebook, hãy bật workspace và liên kết Fanpage trong Cấu hình → Workspace.")
    if cfg:
        ids = [sid for sid in ids if country.matches(cfg, stories.load_story(ws, sid))]
    if selected and selected not in ids:
        return st.warning("Story đã chọn không thuộc workspace này.")
    if not ids:
        st.info("Workspace chưa có story. Hãy tạo story và hoàn tất caption trước.")
        return
    if old and (str(ws.resolve()) != old["workspace"] or old["sid"] not in ids):
        st.warning("Hãy mở workspace gốc của bản nháp.")
        return
    a, b = st.columns(2)
    with a:
        start_id = old["sid"] if old else selected
        sid = st.selectbox(
            "Story",
            ids,
            index=ids.index(start_id) if start_id in ids else 0,
            disabled=bool(old),
            format_func=lambda k: k + " · " + stories.step_text(ws, k, "b1")[:42],
        )
    with b:
        if old and s.pages.get(old["slug"], {}).get("active"):
            st.session_state.setdefault("target_" + old["id"], old["slug"])
        slug = page_select(s, "target_" + (old["id"] if old else "new"), workspace=cfg)
    if not slug:
        return
    kind = "reel"
    st.info("Facebook StoryTool luôn lấy video B4 và đăng dưới dạng Reel.")
    caption = st.text_area(
        "Caption Facebook",
        value=old["caption"] if old else stories.step_text(ws, sid, "b1"),
        key="caption_" + (old["id"] if old else str(ws) + "/" + sid),
        height=130,
    )
    ai = False
    comment = link = ""
    use_cta = False
    if kind == "reel":
        video = stories.video_of(ws, sid)
        st.caption("B4 · " + video.name if video else "Chưa có video B4")
        ai = st.checkbox("Nội dung do AI tạo", value=old["ai"] if old else False)
        if cta.choices(ws):
            use_cta = st.checkbox(
                "Bình luận CTA ngẫu nhiên + link blog B5",
                value=bool(old.get("auto_cta")) if old else True,
                key=f"auto_cta_{ws}_{sid}_{(old or {}).get('id', '')}",
            )
        if use_cta:
            st.caption("Kiểm tra bình luận trong bản xem trước. Chỉnh danh sách CTA tại Autopost.")
        else:
            with st.expander("Bình luận và link theo dõi"):
                comment = st.text_area(
                    "Bình luận đầu tiên", value=(old or {}).get("comment", ""), key=f"comment_{ws}_{sid}"
                )
                link = st.text_input(
                    "Link khi đạt ngưỡng",
                    value=(old or {}).get("link", ""),
                    placeholder=stories.load_story(ws, sid).get("link") or "https://",
                    key=f"link_{ws}_{sid}",
                )
    dt = when(old) if old and old["at"] > time.time() else datetime.now(jobs.VN) + timedelta(minutes=15)
    immediate = st.toggle("Đăng ngay sau khi duyệt", value=bool(old and old.get("immediate")))
    a, b = st.columns(2)
    date = a.date_input("Ngày đăng", dt.date(), disabled=immediate)
    hour = b.time_input(
        "Giờ Việt Nam", dt.time().replace(second=0, microsecond=0), step=60, disabled=immediate
    )
    save, review = st.columns(2)
    draft = save.button("Lưu nháp", use_container_width=True)
    preview = review.button("Xem trước", type="primary", use_container_width=True)
    if not (draft or preview):
        return
    try:
        stamp = datetime.combine(date, hour, tzinfo=jobs.VN).timestamp()
        j = jobs.prepare(
            data.manager(),
            ws,
            sid,
            slug,
            kind,
            caption,
            stamp,
            ai,
            comment=None if use_cta else comment,
            link=link.strip(),
            repost=(old or {}).get("repost", ""),
        )
        j["immediate"] = immediate
        if old and old["state"] == "draft":
            j["id"] = old["id"]
        if draft:
            jobs.save(calendar_path(), j)
        else:
            st.session_state.studio_review = j
        st.rerun()
    except (OSError, ValueError, sqlite3.Error) as e:
        st.error(str(e))


def connection(page_id):
    from studio_graph import credentials

    try:
        credentials(page_id)
    except ValueError as e:
        return str(e)
    return ""


def preview_content(j):
    st.subheader((country.flag(j.get("origin", {}).get("country")) + " " + j["name"]).strip())
    stamp = "Đăng ngay" if j.get("immediate") else f"{when(j):%d/%m/%Y %H:%M} · UTC+7"
    st.caption(f"{j['sid']} · {j['kind']} · {stamp}" + (" · Nhãn AI" if j["ai"] else ""))
    st.text(j["caption"])
    if j.get("comment"):
        st.text("Bình luận · " + j["comment"])
    if j.get("link"):
        st.text("Link theo dõi · " + j["link"])
    if j.get("repost"):
        st.caption("Đăng lại · " + j["repost"])
    if j["media"]:
        if j["kind"] == "photo":
            st.image(j["media"], width=200)
        else:
            st.video(j["media"])


@st.dialog("Duyệt nội dung", width="large")
def review(j):
    preview_content(j)
    reason = ""
    try:
        jobs.check(data.manager(), j)
    except (OSError, ValueError, sqlite3.Error) as exc:
        reason = str(exc)
    if reason:
        st.info(reason)
    else:
        st.warning("Đăng thật lên Facebook. Giữ máy và Studio hoạt động. Quá 1 phút sẽ bỏ lượt.")
    a, b, c = st.columns(3)
    try:
        if a.button("Chỉnh sửa"):
            st.session_state.studio_edit = j
            st.rerun()
        if b.button("Lưu nháp"):
            jobs.save(calendar_path(), j)
            st.rerun()
        if not local_server():
            st.warning("Chỉ duyệt lịch khi máy chủ chạy trên 127.0.0.1.")
        if c.button(
            "Xác nhận đăng ngay" if j.get("immediate") else "Xác nhận lịch",
            type="primary",
            disabled=bool(reason) or not local_server(),
        ):
            now = time.time()
            if j.get("immediate"):
                j = dict(j, at=int(now) + 1)
            jobs.approve(calendar_path(), data.manager(), j, now)
            st.rerun()
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as e:
        st.error(str(e))


def calendar(s, schedule):
    from country_ui import list_flags
    reload_view, a = ui.heading(
        "FACEBOOK", "Lịch đăng", "Lịch theo từng story · Giờ Việt Nam", actions=2
    )
    reload_view.button("Làm mới", on_click=read_manager.clear, use_container_width=True)
    new = a.button("Lập lịch", type="primary", use_container_width=True)
    if job := st.session_state.pop("studio_review", None):
        review(job)
    elif job := st.session_state.pop("studio_edit", None):
        compose(s, job)
    elif selected := st.session_state.pop("studio_story", None):
        compose(s, selected=selected)
    elif st.session_state.pop("studio_compose", False) or new:
        compose(s)
    a, b, c = st.columns([1, 1, 1])
    state = a.selectbox(
        "Trạng thái", ["Tất cả", *jobs.STATES], format_func=lambda k: jobs.STATES.get(k, k)
    )
    name = b.selectbox("Trang", ["Tất cả", *sorted({j["name"] for j in schedule})])
    day = c.date_input("Ngày", value=None)
    listed = [
        j
        for j in schedule
        if (state == "Tất cả" or state == j["state"])
        and (name == "Tất cả" or name == j["name"])
        and (not day or when(j).date() == day)
    ]
    if not listed:
        st.info("Chưa có lịch phù hợp. Chọn Lập lịch để bắt đầu từ một story.")
    list_flags(j.get("origin", {}).get("country") for j in listed)
    for j in listed:
        code = j.get("origin", {}).get("country", "")
        with st.expander(f"{when(j):%d/%m/%Y · %H:%M}  {j['name']}  ·  {jobs.STATES[j['state']]}",
                         key=f"country_{code}_job_{j['id']}"):
            st.caption(" · ".join(filter(None, [j.get("profile_label"), j["workspace"], j["sid"], j["kind"]])))
            st.text(j["caption"])
            if j.get("note"):
                st.warning(j["note"])
            if j["state"] in ("draft", "missed", "blocked", "planned"):
                a, b = st.columns(2)
                if j["state"] != "planned" and a.button("Chỉnh sửa", key="edit_" + j["id"]):
                    compose(s, j)
                if b.button(
                    "Hủy lịch" if j["state"] == "planned" else "Bỏ bản này", key="cancel_" + j["id"]
                ):
                    jobs.cancel(calendar_path(), j["id"])
                    st.rerun()
            elif j["state"] in ("review", "running"):
                st.caption("Đối chiếu bài studio-" + j["id"] + " trong Lịch sử trước khi thử lại.")
                if st.button("Đọc lại kết quả", key="recheck_" + j["id"]):
                    if jobs.reconcile(calendar_path(), data.manager(), j):
                        st.rerun()
                    st.warning("Chưa có xác minh từ Facebook.")
    st.caption("Lịch dùng giờ Việt Nam · Studio kiểm tra mỗi 10 giây khi máy chủ đang chạy.")


def render(view):
    import studio_manager

    root = data.manager()
    try:
        if view in ("overview", "calendar"):
            schedule = [j for j in jobs.list_jobs(calendar_path()) if j["manager"] == str(root)]
        if st.session_state.get("studio_result"):
            title, output = st.session_state.pop("studio_result")
            st.success("Lệnh đã kết thúc · " + title)
            if output:
                st.code(output, language=None, wrap_lines=True)
        s = read_manager(root)
        if s.warnings:
            st.warning(s.warnings[0] + (f" · {len(s.warnings)} cảnh báo" if len(s.warnings) > 1 else ""))
        if view == "overview":
            overview(s, schedule)
        elif view == "calendar":
            calendar(s, schedule)
        else:
            studio_manager.SCREENS[view](s)
    except (OSError, ValueError, sqlite3.Error) as e:
        st.error("Kiểm tra dữ liệu Content Studio · " + str(e))

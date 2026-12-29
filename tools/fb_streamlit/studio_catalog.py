"""Workspace-backed inventory and atomic approval of a bounded posting plan."""

import sqlite3
import subprocess
import time
from datetime import datetime, timedelta

import stories
import streamlit as st
import studio_data as data
import studio_jobs as jobs
import ui_redesign as ui
from studio_ui import (
    calendar_path,
    local_server,
    metric,
    normalize,
    preview_content,
    when,
)


def catalog(ws, schedule):
    if not ws:
        return []
    used = {
        j["sid"]: j
        for j in reversed(schedule)
        if j["workspace"] == str(ws.resolve()) and j["state"] in ("planned", "running", "review", "sent")
    }
    result = []
    for sid in stories.list_story_ids(ws):
        folder = stories.story_dir(ws, sid)
        caption = stories.step_text(ws, sid, "b1").strip()

        def has(media, folder=folder):
            return bool(media and data.visible(media, folder) and media.stat().st_size)

        result.append(
            {
                "sid": sid,
                "caption": caption,
                "photo": has(stories.image_of(ws, sid)),
                "reel": has(stories.video_of(ws, sid)),
                "job": used.get(sid),
            }
        )
    return result


def inventory():
    ws = stories.current()
    schedule = [j for j in jobs.list_jobs(calendar_path()) if j["manager"] == str(data.manager())]
    return ws, catalog(ws, schedule), schedule


def stock(s):
    ws, items, _ = inventory()
    create, bulk = ui.heading("STORYTOOL", "Kho story", ws.name if ws else "Chọn workspace", actions=2)
    ui.nav_button(create, "Tạo story", "create", "stock_create")
    ui.nav_button(bulk, "Autopost", "auto", "stock_auto", True)
    metric(
        [
            ("Stories", len(items), "Workspace hiện tại"),
            ("Caption", sum(bool(i["caption"]) for i in items), "B1"),
            ("Ảnh", sum(i["photo"] for i in items), "B2"),
            ("Video", sum(i["reel"] for i in items), "B4"),
        ]
    )
    if not items:
        return st.info("Chưa có story. Tạo bài hoặc chọn workspace khác trong Cấu hình.")
    a, b = st.columns([2, 1])
    q = normalize(a.text_input("Tìm story", placeholder="Mã hoặc caption"))
    mode = b.selectbox(
        "Bộ lọc",
        ["Tất cả", "Chưa dùng", "Có video", "Có ảnh", "Thiếu caption", "Đã xếp lịch", "Đã đăng"],
    )

    def matches(i):
        state = (i["job"] or {}).get("state")
        return {
            "Tất cả": True,
            "Chưa dùng": not state,
            "Có video": i["reel"],
            "Có ảnh": i["photo"],
            "Thiếu caption": not i["caption"],
            "Đã xếp lịch": state == "planned",
            "Đã đăng": state == "sent",
        }[mode]

    listed = [i for i in items if matches(i) and q in normalize(i["sid"] + " " + i["caption"])]
    if not listed:
        return st.info("Không có story phù hợp.")
    idx = st.dataframe(
        [
            {
                "Story": i["sid"],
                "Caption": i["caption"][:90],
                "Ảnh": "B2" if i["photo"] else "—",
                "Video": "B4" if i["reel"] else "—",
                "Facebook": jobs.STATES[i["job"]["state"]] if i["job"] else "Chưa dùng",
            }
            for i in listed
        ],
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        height=min(320, 38 + 35 * len(listed)),
    ).selection.rows
    item = listed[idx[0]] if idx and idx[0] < len(listed) else listed[0]
    sid = item["sid"]
    with st.container(border=True):
        a, b = st.columns([3, 1])
        a.markdown("**" + sid + "**")
        a.text(item["caption"] or "Chưa có caption B1")
        if item["job"]:
            b.caption(item["job"]["name"] + " · " + jobs.STATES[item["job"]["state"]])
            ui.nav_button(b, "Xem lịch", "calendar", "stock_calendar")
        elif b.button("Lập lịch", type="primary", key="stock_plan_" + sid):
            st.session_state.studio_story = sid
            st.session_state.pending_nav = "calendar"
            st.rerun()
        if (item["photo"] or item["reel"]) and st.toggle("Xem media", key="media_" + sid):
            if item["photo"]:
                st.image(str(stories.image_of(ws, sid)), width=210)
            if item["reel"]:
                st.video(str(stories.video_of(ws, sid)))


def slots(start, interval, pages, count, quota, gap, schedule):
    # Explicit deterministic order. Spill excess to the next day at the same start time.
    counts = {}
    last = {}
    for j in schedule:
        if j["state"] not in ("planned", "running", "sent", "review"):
            continue
        k = (j["slug"], when(j).date())
        counts[k] = counts.get(k, 0) + 1
        last.setdefault(j["owner"], []).append(when(j))
    dt = start
    for n in range(count):
        m = pages[n % len(pages)]
        slug, uid = m["slug"], m["fb_uid"]
        while True:
            k = (slug, dt.date())
            if counts.get(k, 0) >= quota:
                dt = datetime.combine(dt.date() + timedelta(days=1), start.timetz())
            elif any(abs((dt - x).total_seconds()) < max(1, gap) * 60 for x in last.get(uid, ())):
                dt += timedelta(minutes=interval)
            else:
                break
        counts[k] = counts.get(k, 0) + 1
        last.setdefault(uid, []).append(dt)
        yield slug, int(dt.timestamp())
        dt += timedelta(minutes=interval)


@st.dialog("Duyệt lịch hàng loạt", width="large")
def review_batch(batch):
    for j in batch:
        with st.expander(f"{when(j):%d/%m %H:%M} · {j['name']} · {j['sid']}"):
            preview_content(j)
    st.warning("Đây là lịch đăng thật. Mở Studio đúng giờ để chạy. Quá 1 phút sẽ bỏ lượt.")
    if st.button(f"Xác nhận {len(batch)} lịch", type="primary", disabled=not local_server()):
        try:
            jobs.approve_many(calendar_path(), data.manager(), batch, time.time())
        except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
            return st.error(str(exc))
        st.session_state.pending_nav = "calendar"
        st.rerun()


def auto(s):
    ws, items, schedule = inventory()
    ui.page_header("STORYTOOL", "Autopost", "Chọn story và phân lần lượt cho từng Trang")
    pages = {k: p for k, p in s.pages.items() if p["active"]}
    if not pages or not items:
        return st.info("Cần story trong workspace và ít nhất một Trang đang hoạt động.")
    gap = max(0, int(s.settings.get("account_gap_minutes", 3)))
    quota = int(s.settings.get("daily_quota", 3))
    if quota <= 0:
        return st.warning("Hạn mức đăng hiện bằng 0.")
    st.caption(f"Tối đa {quota} bài/Trang/ngày · Cách nhau ít nhất {gap} phút/tài khoản · Giờ Việt Nam")
    targets = st.multiselect(
        "Fanpage",
        list(pages),
        default=[next(iter(pages))],
        format_func=lambda k: pages[k]["name"] + " · " + k,
    )
    kind = st.radio(
        "Định dạng",
        ["reel", "photo", "feed"],
        horizontal=True,
        format_func={"reel": "Reel", "photo": "Ảnh", "feed": "Chữ"}.get,
    )
    eligible = {
        i["sid"]: i for i in items if not i["job"] and i["caption"] and (kind == "feed" or i[kind])
    }
    if not eligible:
        return st.info("Chưa có story chưa dùng đủ nội dung cho định dạng này.")
    all_items = st.checkbox(f"Chọn {min(30, len(eligible))} bài đầu")
    selected = (
        list(eligible)[:30]
        if all_items
        else st.multiselect(
            "Story theo thứ tự đăng",
            list(eligible),
            max_selections=30,
            format_func=lambda k: k + " · " + eligible[k]["caption"][:55],
        )
    )
    ai = kind == "reel" and st.checkbox("Nội dung do AI tạo", True)
    now = datetime.now(jobs.VN) + timedelta(minutes=15)
    a, b, c = st.columns(3)
    date = a.date_input("Ngày bắt đầu", now.date())
    hour = b.time_input("Giờ bắt đầu", now.time().replace(second=0, microsecond=0), step=60)
    interval = c.number_input("Cách nhau (phút)", 1, 1440, max(15, min(1440, gap)))
    if not targets or not selected:
        return st.caption("Chọn Trang và story để xem lịch dự kiến.")
    start = datetime.combine(date, hour, tzinfo=jobs.VN)
    plan = list(
        zip(
            selected,
            slots(start, interval, [pages[k] for k in targets], len(selected), quota, gap, schedule),
        )
    )
    st.dataframe(
        [
            {
                "Story": sid,
                "Fanpage": pages[slug]["name"],
                "Giờ đăng": datetime.fromtimestamp(at, jobs.VN).strftime("%d/%m/%Y %H:%M"),
            }
            for sid, (slug, at) in plan
        ],
        hide_index=True,
    )
    if st.button("Xem trước lịch", type="primary"):
        batch = [
            jobs.prepare(data.manager(), ws, sid, slug, kind, eligible[sid]["caption"], at, ai)
            for sid, (slug, at) in plan
        ]
        review_batch(batch)

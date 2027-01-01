"""Workspace-backed inventory and atomic approval of a bounded posting plan."""

import sqlite3
import subprocess
import time
from collections import Counter
from datetime import datetime, timedelta
from html import escape

import stories
import streamlit as st
import studio_cta as cta
import studio_daily as daily
import studio_data as data
import studio_jobs as jobs
import workspace_country as country
from country_ui import open_settings
import studio_reels as reels
from studio_planning import catalog, profiles, reservations, slots
import ui_redesign as ui
from studio_ui import (
    calendar_path,
    local_server,
    metric,
    normalize,
    preview_content,
    read_manager,
    when,
)


def inventory():
    ws = stories.current()
    schedule = [j for j in jobs.list_jobs(calendar_path()) if j["manager"] == str(data.manager())]
    return ws, catalog(ws, schedule), schedule


def stock(s):
    ws, items, _ = inventory()
    ready = [i for i in items if i["state"] == "ready"]
    cfg = country.get(ws)
    create, bulk = ui.heading("STORYTOOL", "Kho story", country.label(cfg, ws.name if ws else "Chọn workspace"), actions=2)
    ui.nav_button(create, "Tạo story", "create", "stock_create")
    ui.nav_button(bulk, "Autopost", "auto", "stock_auto", True)
    if not cfg.get("active") or not cfg.get("pages"):
        note, manage = st.columns([3, 1], vertical_alignment="center")
        hint = ("Chọn quốc gia và liên kết Fanpage để lập lịch." if not cfg else
                "Liên kết Fanpage để lập lịch cho các Reel." if cfg["active"] else "Workspace đang tạm dừng.")
        note.html(f'<div class="reel-setup">{hint}</div>')
        manage.button("Cấu hình Workspace", key="stock_country", on_click=open_settings, use_container_width=True)
    metric(
        [
            ("Sẵn sàng", len(ready), "Đủ nội dung Reel"),
            ("Chưa đủ", sum(i["state"] == "incomplete" for i in items), "Cần hoàn thiện"),
            ("Đã giao", sum(i["state"] in ("planned", "running", "review") for i in items), "Chờ đăng hoặc đối soát"),
            ("Đã đăng", sum(i["state"] == "sent" for i in items), "Facebook"),
        ]
    )
    if not items:
        return st.info("Chưa có story. Tạo bài hoặc chọn workspace khác trong Cấu hình.")
    if not ready:
        return st.info("Chưa có Reel sẵn sàng. Kiểm tra B1–B4, link B5 nếu dùng CTA và Lịch đăng.")
    q = normalize(st.text_input("Tìm story", placeholder="Tìm Reel theo mã story hoặc caption",
                                label_visibility="collapsed", key="stock_search")).strip()
    listed = [i for i in ready if q in normalize(i["sid"] + " " + i["caption"])]
    if not listed:
        return st.info("Không có story phù hợp.")
    reels.gallery(ws, listed[::-1], cfg)


@st.dialog("Duyệt lịch Autopost", width="large")
def review_batch(batch):
    st.caption(f"{len(batch)} Reel · {len({j['slug'] for j in batch})} Fanpage · "
               f"{len({j['batch_profile'] for j in batch})} hồ sơ · Giờ Việt Nam")
    for job in batch:
        with st.expander(f"{when(job):%d/%m %H:%M} · {job['name']} · {job['sid']}"):
            st.caption(job["profile_label"])
            preview_content(job)
    st.warning("Sau khi xác nhận, Studio tự đăng theo lịch. Giữ máy, ixBrowser và Studio hoạt động.")
    if st.button(f"Xác nhận {len(batch)} lịch", type="primary", disabled=not local_server()):
        try:
            jobs.approve_many(calendar_path(), data.manager(), batch, time.time())
        except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
            return st.error(str(exc))
        st.session_state.pending_nav = "calendar"
        st.rerun()


def cta_settings(ws):
    if not ws:
        return st.info("Chọn workspace để thiết lập CTA.")
    try:
        options = cta.choices(ws)
    except (ValueError, OSError) as exc:
        return st.error(str(exc))
    edit, preview = st.columns([1.25, 1])
    with edit.container(border=True, key="ap_cta"):
        ui.settings_card("Bình luận đầu tiên", country.label(country.get(ws), ws.name), f"{len(options)} CTA")
        with st.form(f"cta_{ws}", border=False):
            text = st.text_area(
                "Mỗi dòng một CTA", value="\n".join(options), height=185,
                placeholder="Ví dụ: LÆS MERE: 👇👇",
            )
            st.caption("Tự thêm link B5 dưới CTA. Xóa hết các dòng để tắt.")
            if st.form_submit_button("Lưu CTA", type="primary", disabled=not local_server()):
                try:
                    cta.save(ws, text)
                except (OSError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.session_state.studio_settings_tab = "CTA"
                    st.session_state.cta_saved = str(ws)
                    st.rerun()
        if st.session_state.pop("cta_saved", None) == str(ws):
            st.success("Đã lưu CTA cho " + ws.name)
    with preview.container(border=True, key="ap_example"):
        ui.settings_card("Ví dụ bình luận", "CTA và link blog của từng story")
        if options:
            st.html('<div class="ap-comment">' + escape(options[0]) +
                    '<br><span>https://example.com/blog/...</span></div>')
            st.caption("Autopost xáo trộn danh sách trong mỗi lô và dùng hết một lượt trước khi lặp lại.")
        else:
            st.caption("Workspace này chưa bật bình luận tự động.")
        st.caption("CTA mới áp dụng cho các lượt hằng ngày tiếp theo và các lô lập sau khi lưu.")
        ui.nav_button(st, "Mở Autopost", "auto", "cta_auto")


def _open_cta():
    st.session_state.studio_settings_tab = "CTA"
    ui._set_nav_from_sidebar("settings")


def _choose(key, values):
    st.session_state[key] = list(values)


def target_picker(groups, pages, ws, defaults=None):
    ui.settings_card("Nơi đăng", "Luân phiên hồ sơ và Fanpage")
    keys = list(groups)
    if len(keys) > 1 and not st.toggle("Tất cả hồ sơ", value=True, key=f"ap_all_{ws}"):
        keys = st.multiselect("Hồ sơ", keys, format_func=lambda k: groups[k]["label"],
                              key=f"ap_profiles_{ws}", placeholder="Chọn hồ sơ trình duyệt")
    if not keys:
        st.caption("Chọn ít nhất một hồ sơ để xem Fanpage.")
        return []
    selected = []
    with st.container(height=258, border=False, key="ap_targets"):
        for key in keys:
            group = groups[key]
            choices = group["pages"]
            field = f"ap_pick_{ws}_{key}"
            if field not in st.session_state:
                st.session_state[field] = [k for k in choices if defaults is None or k in defaults]
            label, action = st.columns([3, 1], vertical_alignment="center", gap="small")
            total = len(set(st.session_state[field]).intersection(choices))
            label.html(f'<div class="ap-account"><strong>{escape(group["label"])}</strong>'
                       f'<span>{total}/{len(choices)} Trang</span></div>')
            full = total == len(choices)
            action.button("Bỏ chọn" if full else "Chọn hết", key="ap_bulk_" + key,
                          on_click=_choose, args=(field, [] if full else choices), use_container_width=True)
            selected.extend(st.pills(
                group["label"], choices, selection_mode="multi", key=field, label_visibility="collapsed",
                format_func=lambda slug: pages[slug]["name"],
            ))
    return selected


def reel_picker(eligible, ws):
    ui.settings_card("Nội dung & thời gian", "Giờ Việt Nam · UTC+7", f"{len(eligible)} Reel")
    automatic = st.toggle("Tự lấy Reel từ kho", value=True, key=f"ap_source_{ws}")
    if automatic:
        size = min(30, len(eligible))
        count = st.number_input("Số Reel trong lô", 1, size, size, key=f"ap_size_{ws}_{size}")
        selected = list(eligible)[:count]
    else:
        selected = st.multiselect(
            "Story theo thứ tự đăng", list(eligible), max_selections=30,
            format_func=lambda k: k + " · " + eligible[k]["caption"][:55],
            placeholder="Chọn tối đa 30 Reel", key=f"ap_stories_{ws}",
        )
    now = datetime.now(jobs.VN) + timedelta(minutes=15)
    date, hour = st.columns(2, gap="small")
    day = date.date_input("Ngày bắt đầu", now.date(), key=f"ap_day_{ws}")
    clock = hour.time_input("Giờ bắt đầu", now.time().replace(second=0, microsecond=0),
                            step=60, key=f"ap_clock_{ws}")
    interval = st.number_input("Khoảng cách giữa các Reel (phút)", 1, 1440, 15, key="ap_interval")
    ai = st.checkbox("Nội dung do AI tạo", False, key="ap_batch_label")
    return selected, datetime.combine(day, clock, tzinfo=jobs.VN), interval, ai


def plan_table(plan, pages, groups, eligible):
    render_plan([
        (at, sid, " ".join(eligible[sid]["caption"].split()), pages[slug]["name"],
         groups[jobs.profile_key(pages[slug])]["label"])
        for sid, (slug, at) in plan
    ])


def render_plan(entries):
    rows = []
    for at, sid, caption, name, profile in entries:
        stamp = datetime.fromtimestamp(at, jobs.VN)
        rows.append(
            f'<div><time>{stamp:%H:%M}<small>{stamp:%d/%m/%Y}</small></time>'
            f'<span title="{escape(caption)}">{escape(sid)}<small>{escape(caption)}</small></span>'
            f'<span>{escape(name)}<small>{escape(profile)}</small></span></div>'
        )
    st.html('<div class="ap-table"><div><b>Giờ đăng</b><b>Story · Caption B1</b>'
            '<b>Fanpage · Hồ sơ</b></div>' + "".join(rows) + '</div>')


@st.dialog("Xác nhận lịch hằng ngày", width="large")
def approve_daily(ws, destinations, hours, ai, groups, pages, version):
    st.text(f"{country.label(country.get(ws), ws.name)} · {len(hours)} lượt mỗi ngày · Giờ Việt Nam")
    st.write(" · ".join(hours))
    st.caption("Mỗi khung giờ lấy 1 Reel sẵn sàng cho mỗi Fanpage đủ điều kiện. "
               "Lịch tiếp tục khi đổi workspace và chỉ dừng khi bạn tạm dừng.")
    st.write("Nhãn nội dung AI " + ("bật" if ai else "tắt"))
    with st.expander(f"{len(destinations)} Fanpage đã chọn", expanded=True):
        for dest in destinations:
            st.text(pages[dest["slug"]]["name"] + " · " + groups[dest["profile"]]["label"])
    if st.button("Xác nhận và bật lịch", type="primary", disabled=not local_server()):
        try:
            daily.configure(calendar_path(), data.manager(), ws, destinations, hours, ai, version=version)
        except (OSError, ValueError, sqlite3.Error) as exc:
            return st.error(str(exc))
        st.session_state.ap_notice = "Đã bật lịch hằng ngày cho " + ws.name
        st.rerun()


def daily_panel(ws, snapshot, groups, eligible, schedule):
    if not ws:
        return st.info("Chọn workspace trong Cấu hình để lập lịch.")
    path, root = calendar_path(), data.manager()
    rule = daily.current(path, root, ws)
    version = rule.get("version", "")
    enabled = rule.get("enabled", False)
    cfg = country.get(ws)
    linked = daily.linked(rule, cfg) if enabled else set()
    stale = enabled and len(linked) != len(rule["destinations"])
    scope = f"daily_{ws}_{version}"
    now = datetime.now(jobs.VN)
    if notice := st.session_state.pop("ap_notice", None):
        st.toast(notice)
    if enabled:
        head, pause = st.columns([4, 1.3], vertical_alignment="center")
        next_dt = next(daily.upcoming(rule["hours"], now))
        state = "Đang chặn đăng · Kiểm tra liên kết" if not linked else "Đang bật"
        head.html(f'<div class="ap-live"><b>{state}</b> · Lượt kế tiếp {next_dt:%H:%M · %d/%m}'
                  f'<small>{len(linked)} Fanpage còn liên kết · {" · ".join(rule["hours"])}</small></div>')
        if pause.button("Tạm dừng", key="ap_pause", disabled=not local_server(), use_container_width=True):
            try:
                daily.configure(path, root, ws, rule["destinations"], rule["hours"], rule["ai"],
                                version=version, enabled=False)
            except (OSError, ValueError, sqlite3.Error) as exc:
                return st.error(str(exc))
            st.session_state.ap_notice = "Đã tạm dừng các lượt tiếp theo"
            st.rerun()
    last = rule.get("last")
    if last:
        batch = daily.batch_progress(schedule, last["job"])
        if batch:
            counts = Counter(j["state"] for j in batch)
            summary = " · ".join(f"{jobs.STATES.get(k, k)} {v}" for k, v in counts.items() if k != "sent")
            title = f'Lượt {when(last):%d/%m %H:%M} · Đã đăng {counts["sent"]}/{len(batch)}'
            with st.expander(title + (" · " + summary if summary else "")):
                if last.get("note"):
                    st.caption(last["note"])
                for job in batch:
                    label = "Đăng bù" if job.get("retry_of") else "Dự kiến"
                    state = job.get("state", "unknown")
                    st.text(f'{label} {when(job):%H:%M} · {job["name"]} · {job["sid"]} · {jobs.STATES.get(state, state)}')
                    if job.get("note"):
                        st.caption(job["note"])
        else:
            st.caption(f'Lượt gần nhất · {when(last):%d/%m %H:%M} · {last["note"]}')
    if not groups:
        st.info("Chưa có Fanpage đủ quyền Autopost.")
        return ui.nav_button(st, "Quản lý tài khoản", "accounts", "daily_accounts")
    defaults = linked if enabled else ({d["slug"] for d in rule["destinations"]} if rule else None)
    gap = max(0, int(snapshot.settings.get("account_gap_minutes", 3)))
    quota = int(snapshot.settings.get("daily_quota", 3))
    left, right = st.columns([1.24, 1], gap="medium")
    with left.container(border=True, key="ap_pages"):
        selected = target_picker(groups, snapshot.pages, scope, defaults)
        st.caption(f"Tối đa {quota} Reel/Trang/ngày · Nghỉ {gap} phút/tài khoản")
    with right.container(border=True, key="ap_reels"):
        ui.settings_card("Giờ đăng mỗi ngày", "Giờ Việt Nam · UTC+7" + ("" if enabled else " · Đang tắt"))
        saved = rule.get("hours", [])
        suggestions = sorted(set(saved + [f"{h:02}:00" for h in range(24)]))
        values = st.multiselect("Khung giờ", suggestions, default=saved, accept_new_options=True,
                                placeholder="Chọn giờ hoặc nhập HH:MM", key="times_" + scope)
        try:
            hours = daily.times(values)
        except ValueError as exc:
            hours = []
            st.error(str(exc))
        st.caption("Nhập giờ như 08:30 rồi nhấn Enter. Mỗi khung giờ xếp một Reel cho mỗi Fanpage đã chọn.")
        ai = st.checkbox("Nội dung do AI tạo", value=rule.get("ai", False), key="ai_" + scope)
        expected = len(hours) * len(selected)
        st.html(f'<div class="ap-pool"><strong>{len(eligible)} Reel sẵn sàng</strong>'
                f'<span>{len(hours)} khung giờ · {len(selected)} Trang · dự kiến {expected} lượt/ngày</span></div>')
        destinations = daily.targets(snapshot, selected) if selected else []
        changed = stale or (hours, ai, destinations) != (saved, rule.get("ai"), rule.get("destinations"))
        if st.button("Lưu thay đổi" if enabled else "Bật lịch hằng ngày", type="primary",
                     disabled=not (local_server() and selected and hours and quota > 0 and (changed or not enabled)),
                     use_container_width=True, key="daily_enable"):
            approve_daily(ws, destinations, hours, ai, groups, snapshot.pages, version)
    if quota <= 0:
        return st.warning("Hạn mức đăng hiện bằng 0.")
    if stale:
        st.caption("Lịch bỏ qua Trang đã đổi liên kết. Chọn và lưu lại để cập nhật danh sách.")
    elif enabled and changed:
        st.caption("Lịch cũ vẫn chạy cho đến khi bạn xác nhận thay đổi.")
    if not selected or not hours:
        return st.info("Chọn Fanpage và thêm giờ để xem lịch 24 giờ tới.")
    preview = {"destinations": destinations, "hours": hours, "cursor": rule.get("cursor", 0)
               if destinations == rule.get("destinations") else 0}
    busy = reservations(snapshot, schedule)
    pool = iter(eligible)
    rows = []
    for dt in daily.upcoming(hours, now):
        stamp = int(dt.timestamp())
        placements = daily.pick_pages(preview, snapshot, busy, stamp)
        if not placements:
            rows.append((stamp, "Bỏ lượt", "", "Chưa có Trang phù hợp", "Hạn mức hoặc khoảng nghỉ"))
            continue
        for placement in placements:
            bound = placement["bound"]
            at = placement["at"]
            sid = next(pool, None)
            name = snapshot.pages[bound["slug"]]["name"]
            caption = " ".join(eligible[sid]["caption"].split()) if sid else "Bỏ lượt nếu kho Reel trống"
            rows.append((at, sid or "Chờ Reel", caption, name, placement["label"]))
            if sid:
                busy.append(dict(state="planned", slug=bound["slug"], owner=bound["fb_uid"], at=at))
        preview["cursor"] = (placements[-1]["index"] + 1) % len(destinations)
    with st.container(border=True, key="ap_plan"):
        ui.settings_card("Dự kiến 24 giờ tới", "Tự lấy Reel từ kho khi đến giờ")
        render_plan(rows)
        st.caption("Giờ dự kiến là thời điểm sớm nhất. Mỗi Page nhận một Reel. "
                   "Cùng tài khoản sẽ chờ đủ thời gian nghỉ tính từ lúc đăng thành công.")


def week_posts(snapshot, ws, now):
    if not ws:
        return []
    start = now - timedelta(days=7)
    result = []
    for post in snapshot.posts:
        if (post.get("source") != "sstorytool" or post.get("workspace") != str(ws.resolve())
                or post.get("status") != "posted"):
            continue
        try:
            stamp = datetime.strptime(str(post.get("posted_at"))[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=jobs.VN)
        except ValueError:
            continue
        if start <= stamp <= now:
            result.append((stamp, post))
    return sorted(result, key=lambda row: row[0], reverse=True)


def saved_comment(ws, post):
    """The local file is a preview, never evidence of a successful comment."""
    try:
        path = stories.story_dir(ws, post.get("story_id") or "") / "tap2.txt"
        if not path.is_symlink() and path.is_file():
            return path.read_text(encoding="utf-8-sig").strip()
    except (OSError, ValueError, stories.WorkspaceError):
        pass
    return ""


def week_panel(ws, snapshot):
    items = week_posts(snapshot, ws, datetime.now(jobs.VN))
    cfg = country.get(ws)
    finder, page, reload_col = st.columns([2.2, 1.6, 1], vertical_alignment="bottom")
    query = normalize(finder.text_input("Tìm bài đăng", placeholder="Mã story hoặc caption", key="ap_find"))
    slug = page.selectbox("Fanpage", ["", *sorted({p["slug"] for _, p in items})],
                          format_func=lambda k: snapshot.pages[k]["name"] if k else "Tất cả", key="ap_week_page")
    reload_col.button("Làm mới", on_click=read_manager.clear, key="ap_week_reload", use_container_width=True)
    items = [(dt, p) for dt, p in items if (not slug or p["slug"] == slug)
             and query in normalize(f"{p.get('story_id', '')} {p.get('live_text') or p.get('text', '')}")]
    if not items:
        return st.info("Không có bài đăng phù hợp trong 7 ngày qua.")
    def stats(p, key):
        return (p.get("followup") or {}).get(key)

    def total(key):
        values = [stats(p, key) for _, p in items if isinstance(stats(p, key), (int, float))]
        return f"{sum(values):,}" if values else "—"

    metric([("Đã đăng", len(items), "7 ngày qua"),
            ("Fanpage", len({p["slug"] for _, p in items}), "Đã nhận Reel"),
            ("Lượt xem", total("views"), "Số liệu đã lưu"),
            ("Bình luận", total("comments"), "Số liệu đã lưu")])
    rows = [reels.published(dt, post, snapshot, cfg) for dt, post in items]
    reels.post_list(ws, rows, cfg, saved_comment, history=True)


def auto(s):
    ws, items, schedule = inventory()
    cfg = country.get(ws)
    groups = profiles(s, cfg)
    eligible = {i["sid"]: i for i in items if i["state"] == "ready"}
    options = cta.choices(ws) if ws else []
    config, calendar = ui.heading("STORYTOOL", "Autopost",
                                  f"{country.label(cfg, ws.name if ws else 'Chọn workspace')} · Đăng Reel từ video B4", actions=2)
    config.button("CTA · " + (str(len(options)) if options else "Tắt"), on_click=_open_cta,
                  use_container_width=True, key="ap_config")
    ui.nav_button(calendar, "Lịch đăng", "calendar", "ap_calendar")
    feed, daily_tab, batch_tab, week_tab = st.tabs(["Bài đăng", "Hằng ngày", "Theo lô", "7 ngày qua"],
                                                  key="ap_tab", on_change="rerun")
    if week_tab.open:
        with week_tab:
            return week_panel(ws, s)
    if feed.open:
        with feed:
            recent = week_posts(s, ws, datetime.now(jobs.VN))
            rows = reels.post_items(ws, items, schedule, recent, s, cfg)
            title, reload_col = st.columns([5, 1], vertical_alignment="center")
            with title:
                ui.settings_card(f"Danh sách bài đăng · {len(rows)}", "Lịch đăng, bài đã đăng trong 7 ngày và Reel sẵn sàng")
            reload_col.button("Làm mới", on_click=read_manager.clear, key="ap_feed_reload", use_container_width=True)
            if not groups:
                tip, action = st.columns([3, 1], vertical_alignment="center")
                tip.caption("Workspace đang tạm dừng." if cfg and not cfg["active"] else
                            "Liên kết Fanpage trong Cấu hình để bật đăng Reel.")
                action.button("Cấu hình Workspace", key="ap_country", on_click=open_settings, use_container_width=True)
            return reels.post_list(ws, rows, cfg, saved_comment)
    if not groups:
        tip, action = st.columns([3, 1], vertical_alignment="center")
        tip.info("Workspace đang tạm dừng." if cfg and not cfg["active"] else
                 "Chọn quốc gia và liên kết Fanpage đang hoạt động để đăng Reel.")
        action.button("Cấu hình Workspace", key="ap_country", on_click=open_settings, use_container_width=True)
        if not (daily_tab.open and ws and daily.current(calendar_path(), data.manager(), ws).get("enabled")):
            return
    if daily_tab.open:
        with daily_tab:
            return daily_panel(ws, s, groups, eligible, schedule)
    with batch_tab:
        batch_panel(ws, s, groups, eligible, schedule)


def batch_panel(ws, s, groups, eligible, schedule):
    if not groups:
        st.info("Chưa có Fanpage đủ quyền Autopost. Kiểm tra liên kết hồ sơ trình duyệt.")
        return ui.nav_button(st, "Quản lý tài khoản", "accounts", "ap_accounts")
    if not eligible:
        st.info("Chưa có Reel sẵn sàng. Kiểm tra B1–B4, link B5 nếu dùng CTA và Lịch đăng.")
        return ui.nav_button(st, "Mở Stories", "stories", "ap_stories")
    gap = max(0, int(s.settings.get("account_gap_minutes", 3)))
    quota = int(s.settings.get("daily_quota", 3))
    if quota <= 0:
        return st.warning("Hạn mức đăng hiện bằng 0.")
    left, right = st.columns([1.24, 1], gap="medium")
    with left.container(border=True, key="ap_pages"):
        targets = target_picker(groups, s.pages, ws)
        st.caption(f"Tối đa {quota} Reel/Trang/ngày · Nghỉ {gap} phút/tài khoản")
    with right.container(border=True, key="ap_reels"):
        selected, start, interval, ai = reel_picker(eligible, ws)
    if not targets or not selected:
        return st.info("Chọn Fanpage và Reel để tạo lịch dự kiến.")
    pages = [s.pages[k] for k in targets]
    plan = list(zip(selected, slots(start, interval, pages, len(selected), quota, gap,
                                    reservations(s, schedule))))
    used = {slug for _, (slug, _) in plan}
    owners = {jobs.profile_key(s.pages[k]) for k in used}
    with st.container(key="ap_plan", border=True):
        title, action = st.columns([3, 1.4], vertical_alignment="center")
        with title:
            ui.settings_card("Lịch dự kiến", f"{len(plan)} Reel · {len(used)}/{len(targets)} Fanpage · {len(owners)} hồ sơ")
        past = plan[0][1][1] <= time.time()
        review = action.button("Xem trước lịch", type="primary", use_container_width=True, disabled=past)
        if past:
            st.warning("Chọn thời gian bắt đầu trong tương lai.")
        if interval < 10 and len(plan) > 1:
            st.caption("Các lượt quá sát nhau có thể bị lỡ nếu Reel trước vẫn đang tải lên.")
        plan_table(plan, s.pages, groups, eligible)
        st.caption("Mỗi Reel chỉ đăng một lần. Lịch chỉ chạy sau khi bạn xác nhận.")
    if review:
        try:
            cta_pool = []
            batch = []
            for sid, (slug, at) in plan:
                key = jobs.profile_key(s.pages[slug])
                job = jobs.prepare(data.manager(), ws, sid, slug, "reel", eligible[sid]["caption"],
                                   at, ai, cta_pool=cta_pool)
                job.update(batch_profile=key, profile_label=groups[key]["label"])
                batch.append(job)
        except (OSError, ValueError) as exc:
            return st.error(str(exc))
        review_batch(batch)

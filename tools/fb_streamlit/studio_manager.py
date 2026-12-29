"""Page management and operator-initiated actions using FBPageManager's own CLI."""

import json
import re
import subprocess
import threading
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import stories
import streamlit as st
import studio_data as data
import studio_jobs as jobs
import ui_redesign as ui
from studio_catalog import auto, stock
from studio_ui import (
    calendar_path,
    local_server,
    metric,
    normalize,
    number,
    page_select,
    read_manager,
    rows,
    views,
)


@st.cache_resource
def action_lock():
    return threading.Lock()


@st.dialog("Xác nhận thao tác")
def confirm(label, args, effect, slug, post, targets, payload):
    root = data.manager()
    st.markdown("**" + label + "**")
    st.warning(effect)
    for target in targets:
        st.text(f"{target['name']} · {target['slug']} · {target.get('fb_name') or target['fb_uid']}")
    st.code(subprocess.list2cmdline(args), language=None)
    if post:
        st.text(post.get("text", ""))
    if payload:
        st.text(payload.get("message") or "Chat ID · " + payload["chat"])
    if not st.button("Xác nhận thực hiện", type="primary"):
        return
    if not local_server():
        st.error("Khởi động máy chủ với --server.address 127.0.0.1 để thực hiện lệnh.")
        return
    lock = action_lock()
    if not lock.acquire(blocking=False):
        st.warning("Đang có lệnh chạy. Vui lòng chờ.")
        return
    try:
        for target in targets:
            current = data.page(root, target["slug"])
            if any(current.get(key) != target.get(key) for key in ("fb_uid", "name", "page_id", "url")):
                raise ValueError("Thông tin Trang đã thay đổi. Hãy làm mới và kiểm tra lại.")
        if post:
            fresh = next(
                (
                    p
                    for p in data.snapshot(root).posts
                    if p["slug"] == slug and p["folder"] == post["folder"]
                ),
                None,
            )
            if fresh != post or post["folder"].startswith("-"):
                raise ValueError("Bài đã thay đổi. Hãy tải lại trước khi tiếp tục.")
        with st.spinner("Đang chạy FBPageManager…"):
            if args[0] == "studio-task":
                from studio_worker import task

                output = task(
                    args[1], root, calendar_path(), slug or "", targets[0]["fb_uid"] if slug else ""
                )
            else:
                output = data.run(root, args, payload=payload)
        st.session_state.studio_result = (label, output)
        st.rerun()
    except (ValueError, OSError, subprocess.TimeoutExpired) as e:
        st.error(
            str(e)
            if isinstance(e, ValueError)
            else "Không nhận được kết quả. Kiểm tra nhật ký trước khi thử lại."
        )
    finally:
        read_manager.clear()
        lock.release()


def action(label, args, effect, slug=None, post=None, *, disabled=False, payload=None):
    if st.button(label, disabled=disabled or ui.MOCK_UI, key="action_" + label):
        targets = [read_manager(data.manager()).pages[slug]] if slug else []
        confirm(label, args, effect, slug, post, targets, payload)


def accounts(s):
    ui.page_header("FACEBOOK", "Tài khoản", "Hồ sơ trình duyệt và trạng thái xác minh")
    counts = Counter(p["fb_uid"] for p in s.pages.values())
    rows(
        [
            (
                a["fb_name"] or str(uid),
                f"{a['browser'] or 'Chrome'} · {counts[uid]} Trang · {a['scanned_at'] or ''}",
                "Cần xác minh" if a["checkpoint"] else "Đã kết nối",
                "red" if a["checkpoint"] else "green",
            )
            for uid, a in s.accounts.items()
        ]
    )
    with st.expander("Quét và liên kết hồ sơ"):
        browser = st.radio("Trình duyệt", ["GPMLogin", "ixBrowser", "Chrome"], horizontal=True)
        gpm = browser == "GPMLogin"
        profile = st.text_input("Tên hoặc ID hồ sơ").strip()
        args = ["scan"] + (["--gpm"] if gpm else ["--ixbrowser"] if browser == "ixBrowser" else [])
        if profile:
            args += ["--profile", profile]
        action(
            "Quét Chrome và GPM",
            ["scan", "--all"],
            "Quét tất cả hồ sơ Chrome và GPM, giữ hồ sơ ixBrowser.",
        )
        action(
            "Quét tài khoản",
            args,
            "Mở trình duyệt và cập nhật hồ sơ, Trang và phạm vi. Cấu hình có thể loại hồ sơ cũ.",
            disabled=profile.startswith("-"),
        )
        if browser != "Chrome":
            action(
                "Kiểm tra hồ sơ",
                ["gpm-check" if gpm else "ix-check"]
                + (["--profile", profile] if profile and not gpm else []),
                "Kết nối dịch vụ hồ sơ trên máy."
                if gpm or not profile
                else "Mở hồ sơ ixBrowser để thử CDP rồi đóng.",
                disabled=profile.startswith("-"),
            )
            if gpm:
                action(
                    "Cập nhật ID GPM",
                    ["gpm-check", "--apply"],
                    "Cập nhật profiles.json và thông tin Trang.",
                )
            if s.accounts:
                uid = st.selectbox(
                    "Tài khoản",
                    list(s.accounts),
                    format_func=lambda k: s.accounts[k]["fb_name"] or str(k),
                )
                action(
                    "Liên kết hồ sơ",
                    ["gpm-link" if gpm else "ix-link", str(uid), profile],
                    "Đổi hồ sơ dùng cho tài khoản này.",
                    disabled=not profile or profile.startswith("-"),
                )


def pages(s):
    ui.page_header("FACEBOOK", "Fanpage", "Chọn Trang đích cho story trong workspace")
    q = normalize(st.text_input("Tìm Trang", placeholder="Tên Trang hoặc tài khoản"))
    listed = [
        (k, p) for k, p in s.pages.items() if q in normalize(f"{p['name']} {k} {p.get('fb_name', '')}")
    ]
    if not listed:
        return st.info("Chưa có Trang phù hợp.")
    with st.container(height=370, border=True):
        rows(
            [
                (
                    p["name"],
                    f"{p.get('fb_name', '')} · {p['slug']}",
                    p["reason"] or "Trong phạm vi",
                    "green" if p["active"] else "red",
                )
                for _, p in listed
            ]
        )
    slug = st.selectbox(
        "Trang đích", [k for k, _ in listed], format_func=lambda k: s.pages[k]["name"] + " · " + k
    )
    if s.pages[slug]["active"]:
        a, b = st.columns(2)
        if a.button("Lập lịch cho Trang", type="primary"):
            st.session_state["target_new"] = slug
            st.session_state.studio_compose = True
            st.session_state.pending_nav = "calendar"
            st.rerun()
        with b:
            action(
                "Kiểm tra trình duyệt",
                [
                    "look",
                    "--page",
                    slug,
                    "--file",
                    str(Path(__file__).with_name("studio_diagnostic.py")),
                ],
                "Mở đúng hồ sơ và chuyển sang Trang để đọc trạng thái trình duyệt.",
                slug,
            )


def history(s):
    ui.page_header("FACEBOOK", "Lịch sử", "Tra cứu, xác minh và xử lý từng bài")
    only_story = st.toggle("Chỉ bài StoryTool", True)
    a, b = st.columns([2, 1])
    page = a.selectbox(
        "Trang", ["", *s.pages], format_func=lambda k: s.pages[k]["name"] if k else "Tất cả"
    )
    state = b.selectbox("Trạng thái", ["Tất cả", *sorted({str(p.get("status")) for p in s.posts})])
    q = normalize(st.text_input("Tìm caption hoặc mã bài"))
    listed = [
        p
        for p in s.posts
        if (not page or p["slug"] == page)
        and (not only_story or p.get("source") == "sstorytool")
        and (state == "Tất cả" or p.get("status") == state)
        and q in normalize(p["folder"] + " " + str(p.get("text")))
    ]
    if not listed:
        return st.info("Không có bài phù hợp.")
    index = st.dataframe(
        [
            {
                "Trang": s.pages[p["slug"]]["name"],
                "Bài": p["folder"],
                "Thời điểm": data.post_time(p)[:19],
                "Trạng thái": p.get("status"),
                "Lượt xem": views(p),
            }
            for p in listed
        ],
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="studio_posts_" + str((page, state, q)),
        height=300,
    ).selection.rows
    if not index or index[0] >= len(listed):
        return st.caption("Chọn một dòng để xem nội dung và thao tác.")
    post = listed[index[0]]
    slug = post["slug"]
    st.text(post.get("text", ""))
    if str(post.get("url") or "").startswith("https://"):
        st.link_button("Mở bài đăng", post["url"])
    if not s.pages[slug]["active"]:
        return st.info("Trang ngoài phạm vi.")
    args = [slug, post["folder"]]
    if post.get("status") == "deleted":
        return
    if post.get("type") == "feed":
        if post.get("source") != "sstorytool" or not post.get("graph_id"):
            return st.info("Chưa có mã bài Page API để đối chiếu.")
        action("Xác minh", ["page-verify", *args], "Đọc bài theo mã Page API.", slug, post)
        if post.get("status") == "posted" and post.get("verified"):
            if not post.get("media"):
                message = st.text_area(
                    "Sửa bài chữ", value=post["text"], key="edit_feed_" + post["folder"]
                )
                action(
                    "Cập nhật bài",
                    ["page-edit", *args],
                    "Thay nội dung bài chữ trên Facebook.",
                    slug,
                    post,
                    disabled=not message.strip() or message.strip() == post["text"],
                    payload={"message": message},
                )
            action(
                "Gỡ bài",
                ["page-delete", *args],
                "Xóa bài khỏi Facebook. Không thể hoàn tác.",
                slug,
                post,
            )
        return
    action("Xác minh", ["verify", *args], "Mở Facebook, tìm bài và cập nhật kết quả.", slug, post)
    if post.get("status") == "posted" and post.get("verified"):
        action(
            "Gỡ bài",
            ["delete", *args],
            "Xóa bài khỏi Facebook. Thao tác không thể hoàn tác.",
            slug,
            post,
        )


def threshold(s, repost):
    key = "repost_threshold" if repost else "followup_threshold"
    t = s.settings.get(key) or {}
    with st.expander("Ngưỡng đăng lại" if repost else "Ngưỡng gắn link"):
        a, b = st.columns(2)
        v = a.number_input("Lượt xem", 0, value=number(t.get("views", 20000)))
        c = b.number_input("Bình luận", 0, value=number(t.get("comments", 10)))
        mode = st.radio(
            "Điều kiện",
            ["any", "all"],
            index=int(t.get("mode") == "all"),
            horizontal=True,
            format_func=lambda k: "Một trong hai" if k == "any" else "Cả hai",
        )
        action(
            "Cập nhật ngưỡng",
            ["threshold", "--views", str(v), "--comments", str(c), "--mode", mode]
            + (["--repost"] if repost else []),
            "Thay đổi ngưỡng dùng chung cho mọi Trang.",
        )


def background(slug=None):
    label = "Follow-up" if slug else "Lịch đăng"
    with st.expander("Chạy nền trên Windows · " + label):
        note = (
            "Mỗi giờ quét Reel StoryTool trên Trang, có thể bình luận và trả lời theo nội dung đã duyệt."
            if slug
            else "Mỗi phút kiểm tra lịch StoryTool đã duyệt, kể cả khi đóng Studio."
        )
        st.caption(note + " Máy cần bật và đăng nhập Windows.")
        action("Xem trạng thái " + label, ["studio-task", "status"], "Đọc Windows Task Scheduler.", slug)
        action("Bật chạy nền " + label, ["studio-task", "start"], "Tạo tác vụ Windows. " + note, slug)
        action(
            "Tắt chạy nền " + label,
            ["studio-task", "stop"],
            "Gỡ tác vụ riêng của Studio. Lượt đang chạy sẽ tiếp tục.",
            slug,
        )


def follow(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Follow-up", "Theo dõi lượt xem, bình luận tập 2 và link đầy đủ")
    threshold(s, False)
    if slug := page_select(s, "follow_page"):
        background(slug)
        rows(
            [
                (
                    p.get("story_id") or p["folder"],
                    f"{views(p):,} lượt xem · {number(f.get('comments'))} bình luận",
                    f.get("status") or "Chưa quét",
                    "green" if f.get("ep2_commented_at") else "blue",
                )
                for p in s.posts
                if p["slug"] == slug
                and p.get("status") == "posted"
                and p.get("source") == "sstorytool"
                and p.get("type") == "reel"
                for f in [p.get("followup") or {}]
            ]
        )
        dry = st.checkbox("Chạy thử", True)
        action(
            "Quét Trang",
            ["studio-follow", slug] + (["--dry-run"] if dry else []),
            "Mở trình duyệt và đọc tương tác."
            if dry
            else "Có thể đăng bình luận, trả lời và gửi báo cáo.",
            slug,
        )


def repost(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Đăng lại", "Reel StoryTool đã xác minh · Chỉ đăng lại trên Trang gốc")
    threshold(s, True)
    if slug := page_select(s, "repost_page"):
        conf = s.pages[slug].get("publish_settings") or {}
        with st.expander("Quy tắc đăng lại theo Trang"):
            cfg = conf.get("config") or {}
            st.caption("Áp dụng tuổi bài, lượt xem, thời gian nghỉ và số lần đăng lại cho Trang này.")
            options = ["auto-repost-config", "--page", slug]
            columns = st.columns(2)
            for i, (key, label, default, bound) in enumerate(
                [
                    ("min_views", "Lượt xem tối thiểu", 10000, 10**12),
                    ("min_post_age_days", "Tuổi bài tối thiểu (ngày)", 7, 3650),
                    ("cooldown_days", "Khoảng nghỉ (ngày)", 30, 3650),
                    ("max_reposts_per_source", "Lượt đăng lại tối đa", 3, 1000),
                    ("metrics_max_age_minutes", "Tuổi số liệu tối đa (phút)", 60, 10080),
                    ("lookback_days", "Số ngày tìm lại", None, 3650),
                ]
            ):
                value = columns[i % 2].number_input(
                    label, 0, bound, value=cfg.get(key, default), key=f"{slug}_{key}"
                )
                if value is not None:
                    options.extend(["--" + key.replace("_", "-"), str(value)])
            options.extend(["--caption-mode", "ORIGINAL", "--fallback", "SKIP", "--media-types", "REEL"])
            action(
                "Kiểm tra quy tắc",
                options + ["--dry-run"],
                "Kiểm tra với FBPageManager trước khi lưu.",
                slug,
            )
            action(
                "Lưu quy tắc",
                options,
                "Cập nhật cấu hình đăng lại cho Trang đã chọn.",
                slug,
            )
        ws = stories.current()
        ranked = sorted(
            [
                p
                for p in s.posts
                if p["slug"] == slug
                and p.get("source") == "sstorytool"
                and p.get("type") == "reel"
                and p.get("verified")
                and p.get("status") == "posted"
                and not p.get("repost_root")
                and ws
                and p.get("workspace") == str(ws.resolve())
            ],
            key=views,
            reverse=True,
        )
        eligible = []
        listing = []
        for p in ranked:
            reason = jobs.repost_reason(s, p)
            if not reason:
                eligible.append(p)
            listing.append(
                (
                    p.get("story_id") or p["folder"],
                    f"{views(p):,} lượt xem",
                    reason or "Đủ điều kiện",
                    "blue" if reason else "green",
                )
            )
        rows(listing, "Chưa có Reel gốc đã xác minh từ workspace này.")
        if eligible:
            p = st.selectbox(
                "Chọn bài", eligible, format_func=lambda x: x["story_id"] + " · " + x["text"][:48]
            )
            if st.button("Lên lịch đăng lại", type="primary"):
                j = jobs.prepare(
                    data.manager(),
                    ws,
                    p["story_id"],
                    slug,
                    "reel",
                    p["text"],
                    datetime.now().timestamp() + 900,
                    p.get("ai_generated", False),
                    repost=p["folder"],
                )
                st.session_state.studio_edit = j
                st.session_state.pending_nav = "calendar"
                st.rerun()


def reports(s):
    ui.page_header("HỆ THỐNG", "Báo cáo", "Số liệu đã lưu theo ngày đăng · Giờ Việt Nam")
    today = datetime.now(jobs.VN).date()
    a, b = st.columns(2)
    first = a.date_input("Từ ngày", today - timedelta(days=29))
    last = b.date_input("Đến ngày", today)
    if first > last:
        return st.warning("Ngày kết thúc phải sau ngày bắt đầu.")
    only_story = st.toggle("Chỉ bài StoryTool", True)
    posts = [
        p
        for p in s.posts
        if first.isoformat() <= data.post_time(p)[:10] <= last.isoformat()
        and (not only_story or p.get("source") == "sstorytool")
    ]
    posted = [p for p in posts if p.get("status") == "posted"]
    metric(
        [
            ("Đã đăng", len(posted), "bài"),
            ("Đã xác minh", sum(bool(p.get("verified")) for p in posted), "bài"),
            ("Lượt xem", f"{sum(map(views, posted)):,}", "đã ghi nhận"),
            ("Cần kiểm tra", sum(p.get("status") in ("posting", "failed") for p in posts), "bài"),
        ]
    )
    summary = []
    for slug, page in s.pages.items():
        batch = [p for p in posted if p["slug"] == slug]
        if batch:
            summary.append(
                {
                    "Trang": page["name"],
                    "Bài": len(batch),
                    "Lượt xem": sum(map(views, batch)),
                    "Bình luận": sum(number((p.get("followup") or {}).get("comments")) for p in batch),
                }
            )
    if summary:
        st.dataframe(sorted(summary, key=lambda r: r["Lượt xem"], reverse=True), hide_index=True)
        st.download_button(
            "Xuất JSON",
            json.dumps(summary, ensure_ascii=False, indent=2),
            "bao-cao.json",
            "application/json",
        )
    else:
        st.caption("Không có bài đã đăng trong kỳ này.")
    action(
        "Báo cáo gốc đến hiện tại",
        ["report", "--since", str(first) + " 00:00:00"],
        "Tổng hợp từ ngày bắt đầu đến hiện tại.",
    )


def sync(s):
    ui.page_header("HỆ THỐNG", "Đồng bộ", "Đối chiếu lịch StoryTool với kết quả từ FBPageManager")
    root = data.manager()
    pending = [
        j
        for j in jobs.list_jobs(calendar_path())
        if j["manager"] == str(root) and j["state"] in ("running", "review")
    ]
    rows(
        [(j["sid"], j["name"], jobs.STATES[j["state"]], "blue") for j in pending],
        "Không có lịch cần đối chiếu.",
    )
    if st.button("Đồng bộ kết quả", disabled=not local_server()):
        matched = sum(jobs.reconcile(calendar_path(), root, j) for j in pending)
        read_manager.clear()
        st.session_state.studio_result = ("Đã xác minh " + str(matched) + " lịch", "")
        st.rerun()
    with st.container(border=True):
        has = (root / "config/telegram.json").is_file()
        rows([("Telegram", "Thông báo và báo cáo", "Có cấu hình" if has else "Chưa cấu hình", "blue")])
        with st.expander("Thiết lập Telegram"):
            token = st.text_input("Bot token", type="password")
            chat = st.text_input("Chat ID")
            action(
                "Lưu Telegram",
                ["telegram"],
                "Ghi cấu hình mới và gửi tin thử.",
                payload={"token": token, "chat": chat},
                disabled=not token or not chat.strip(),
            )
        message = st.text_area("Nội dung thông báo", max_chars=3900)
        action(
            "Gửi thông báo",
            ["tg"],
            "Gửi tới chat Telegram đã cấu hình.",
            payload={"message": message},
            disabled=not has or not message.strip(),
        )
        action(
            "Gửi tin thử",
            ["notify-test"],
            "Gửi một tin nhắn đến chat Telegram đang cấu hình.",
            disabled=not has,
        )
        action(
            "Gửi báo cáo Follow-up",
            ["followup", "--report"],
            "Gửi báo cáo thật tới Telegram.",
            disabled=not has,
        )


def admin(s):
    ui.page_header("HỆ THỐNG", "Bảo trì", "Chẩn đoán và sao lưu trên máy")
    root = data.manager()
    rows(
        [
            (
                name,
                "FBPageManager",
                "Đã tìm thấy" if (root / file).exists() else "Thiếu",
                "green" if (root / file).exists() else "red",
            )
            for name, file in [
                ("Công cụ", "tools/fbpm.py"),
                ("Phạm vi Trang", "config/page-allowlist.json"),
                ("Tài khoản", "config/profiles.json"),
                ("Trình đăng Reel", "tools/bh/fb.py"),
                ("Nhật ký", "logs"),
            ]
        ]
    )
    background()
    action("Sao lưu mã", ["snapshot"], "Tạo bản sao thư mục tools vào logs/fixes.")
    action(
        "Đóng gói", ["pack"], "Tạo gói chuyển máy. Gói có thể có cấu hình riêng tư, chỉ lưu trên máy."
    )
    with st.expander("Chạy bù và thử lại"):
        pending = [
            j
            for j in jobs.list_jobs(calendar_path())
            if j["manager"] == str(root) and j["state"] in ("missed", "blocked")
        ]
        if pending:
            j = st.selectbox(
                "Lịch chưa giao",
                pending,
                format_func=lambda k: k["name"] + " · " + k["sid"] + " · " + jobs.STATES[k["state"]],
            )
            if st.button("Duyệt lại story"):
                st.session_state.studio_edit = j
                st.session_state.pending_nav = "calendar"
                st.rerun()
        else:
            st.caption("Không có bài bị chặn hoặc lỡ lịch.")
    with st.expander("Nhật ký gần đây"):
        logs = sorted((root / "logs").glob("*.log"), key=lambda f: f.stat().st_mtime, reverse=True)
        rows(
            [
                (
                    f.name,
                    datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m %H:%M"),
                    str(f.stat().st_size // 1024) + " KB",
                    "blue",
                )
                for f in logs[:15]
            ]
        )
    with st.expander("Bảo trì mã FBPageManager"):
        title = st.text_input("Tiêu đề thay đổi")
        why = st.text_input("Lý do")
        branch = st.text_input("Nhánh mới", placeholder="fix/ten-thay-doi")
        files = st.multiselect(
            "Tệp được duyệt",
            [
                p.relative_to(root).as_posix()
                for p in (root / "tools").rglob("*.py")
                if data.visible(p, root / "tools")
            ],
        )
        invalid = not files or not title.strip() or title.startswith("-")
        action(
            "Gửi đề xuất",
            ["change-report", "--title", title, "--why", why, *files],
            "Gửi diff của các tệp đã chọn qua Telegram.",
            disabled=invalid or not why or why.startswith("-"),
        )
        action(
            "Đẩy nhánh mới",
            ["branch-push", "--name", branch, "--message", title, *files],
            "Tạo commit và đẩy các tệp đã chọn lên remote FBPageManager.",
            disabled=invalid or not re.fullmatch(r"(fix|feature)/[a-zA-Z0-9_-]+", branch),
        )
        action("Đồng bộ main", ["sync-main"], "Đưa main của FBPageManager về origin/main sau khi merge.")


SCREENS = {
    f.__name__: f for f in (accounts, pages, history, stock, auto, follow, repost, reports, sync, admin)
}

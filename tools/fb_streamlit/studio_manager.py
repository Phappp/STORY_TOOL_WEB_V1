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
from studio_ui import (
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
def confirm(label, args, effect, slug, post, targets):
    root = data.manager()
    st.markdown("**" + label + "**")
    st.warning(effect)
    for target in targets:
        st.text(f"{target['name']} · {target['slug']} · {target.get('fb_name') or target['fb_uid']}")
    st.code(subprocess.list2cmdline(args), language=None)
    if post:
        st.text(post.get("text", ""))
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
        if args[0] == "catchup_worker":
            owners = {data.page(root, slug)["fb_uid"] for slug in args[1].split(",")}
            if len(owners) != 1:
                raise ValueError("Chỉ chạy bù các Trang cùng tài khoản.")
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
            output = data.run(root, args)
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


def action(label, args, effect, slug=None, post=None, *, disabled=False):
    if st.button(label, disabled=disabled or ui.MOCK_UI, key="action_" + label):
        keys = args[1].split(",") if args[0] == "catchup_worker" else [slug] if slug else []
        targets = [read_manager(data.manager()).pages[k] for k in keys]
        confirm(label, args, effect, slug, post, targets)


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
            "Quét tài khoản",
            args,
            "Mở trình duyệt và cập nhật hồ sơ, Trang và phạm vi. Cấu hình có thể loại hồ sơ cũ.",
            disabled=profile.startswith("-"),
        )
        if browser != "Chrome":
            action(
                "Kiểm tra hồ sơ", ["gpm-check" if gpm else "ix-check"], "Kết nối dịch vụ hồ sơ trên máy."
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


def sources(p):
    return (
        ", ".join(str(d.get("category", "")) for d in p.get("sources") or [] if isinstance(d, dict))
        or "Chưa gán"
    )


def pages(s):
    ui.page_header("FACEBOOK", "Fanpage", "Kiểm tra tài khoản quản lý và phân bổ nguồn")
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
                    f"{p.get('fb_name', '')} · {sources(p)}",
                    p["reason"] or "Trong phạm vi",
                    "green" if p["active"] else "red",
                )
                for _, p in listed
            ]
        )
    slug = st.selectbox(
        "Thiết lập nguồn", [k for k, _ in listed], format_func=lambda k: s.pages[k]["name"] + " · " + k
    )
    p = s.pages[slug]
    st.caption(f"ID {p.get('page_id') or '—'} · {sources(p)}")
    if not p["active"]:
        return st.warning(p["reason"])
    change = st.selectbox(
        "Thao tác",
        [
            "Gán kho web",
            "Gán nguồn local",
            "Gỡ kho web",
            "Gỡ nguồn local",
            "Bật Autopost",
            "Tắt Autopost",
        ],
    )
    cat = st.text_input("Danh mục") if change.startswith("Gán") else ""
    opts = {
        "Gán kho web": [cat],
        "Gán nguồn local": ["--local", cat],
        "Gỡ kho web": ["--clear"],
        "Gỡ nguồn local": ["--local", "clear"],
        "Bật Autopost": ["--autopost", "on"],
        "Tắt Autopost": ["--autopost", "off"],
    }
    action(
        "Áp dụng",
        ["assign", slug, *opts[change]],
        "Thay đổi nguồn hoặc trạng thái đăng tự động của Trang.",
        slug,
        disabled=change.startswith("Gán")
        and (not cat.strip() or any(c in cat for c in ("/", "\\", "..", ":")) or cat.startswith("-")),
    )


def history(s):
    ui.page_header("FACEBOOK", "Lịch sử", "Tra cứu, xác minh và xử lý từng bài")
    with st.expander("Thử lại có đối soát"):
        st.caption("Áp dụng cho cả nhóm tài khoản. FBPageManager xác minh trước khi thử đăng lại.")
        groups = {}
        for m in s.pages.values():
            if m["active"]:
                cp = m.get("chrome_profile") or {}
                group = str(m["fb_uid"]) if cp.get("gpm_id") or cp.get("ixbrowser_id") else "chrome"
                groups[group] = m.get("fb_name") if group != "chrome" else "Chrome"
        if groups:
            group = st.selectbox(
                "Nhóm tài khoản", list(groups), format_func=lambda k: f"{groups[k]} · {k}"
            )
            since = st.date_input("Bài lỗi từ ngày", datetime.now(jobs.VN).date())
            action(
                "Đối soát và thử lại",
                ["retry", "--since", str(since) + " 00:00:00", "--account", group],
                "Có thể đăng thật nhiều bài trên tất cả Trang đủ điều kiện của nhóm đã chọn. Bộ lọc bên dưới không áp dụng.",
            )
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
    action("Xác minh", ["verify", *args], "Mở Facebook, tìm bài và cập nhật kết quả.", slug, post)
    if (
        post.get("status") == "ready"
        and post.get("type") == "reel"
        and not post["folder"].startswith("studio-")
    ):
        action(
            "Đăng Reel",
            ["post", *args],
            "Đăng thật lên Trang. Có thể kèm bình luận tập 2 và thông báo Telegram.",
            slug,
            post,
        )
    if post.get("status") == "posted":
        action(
            "Gỡ bài",
            ["delete", *args],
            "Xóa bài khỏi Facebook. Thao tác không thể hoàn tác.",
            slug,
            post,
        )


def stock(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Kho nguồn", "Kiểm tra thư viện, bộ đã dùng và chủ đề")
    root = data.manager()
    local = s.settings.get("local_sources_dir")
    kind = st.radio("Nguồn", ["Orbit", "Ren Muse"], horizontal=True)
    base = (
        root / (s.settings.get("library_dir") or "library")
        if kind == "Orbit"
        else Path(local).expanduser()
        if local
        else None
    )
    used = {p.get("series") for p in s.posts if p.get("series")}
    cats = (
        sorted(d.name for d in base.iterdir() if d.is_dir() and not d.name.startswith("."))
        if base and base.is_dir()
        else []
    )
    if cats:
        cat = st.selectbox("Danh mục", cats)
        items = []
        imports = {}
        for file in (base / cat).glob("*/series.json"):
            if not data.visible(file, base):
                continue
            meta = data.read(file)
            folder = file.parent
            manifest = data.read(folder / "manifest.json") if kind == "Ren Muse" else {}
            key = (
                ("local:" if kind == "Ren Muse" else "")
                + (manifest.get("category") or cat)
                + "/"
                + folder.name
            )
            ok = all(
                data.visible(folder / (meta.get(k) or v), folder)
                for k, v in [("video", "tap-1.mp4"), ("ep1", "tap-1.txt"), ("ep2", "tap-2.txt")]
            )
            state = (
                "Đã dùng"
                if key in used
                else "Thiếu tệp"
                if not ok or (kind == "Ren Muse" and not manifest)
                else "Đủ tệp"
            )
            items.append(
                (meta.get("title") or folder.name, key, state, "green" if state == "Đủ tệp" else "blue")
            )
            if kind == "Ren Muse" and state == "Đủ tệp":
                imports[file] = str(meta.get("title") or folder.name)
        with st.container(height=270):
            rows(items)
        st.caption(f"{len(items)} bộ · Đủ tệp vẫn cần kiểm tra nguồn và quyền trước khi đăng.")
        if imports and (ws := stories.current()):
            file = st.selectbox("Tạo story từ bộ Muse", list(imports), format_func=imports.get)
            st.caption(f"Sao chép caption và MP4 tập 1 vào {ws.name}. Không di chuyển tệp gốc.")
            if st.button("Tạo story và mở lịch", type="primary", disabled=not local_server()):
                with st.spinner("Đang chép video…"):
                    sid, source = data.import_series(ws, base, file)
                st.session_state["studio_story"] = sid
                st.session_state["studio_source_" + str(ws) + "/" + sid] = source
                st.session_state["pending_nav"] = "calendar"
                st.rerun()
    else:
        st.info("Chưa có danh mục trong kho này.")
    if kind == "Orbit":
        with st.expander("Ánh xạ chủ đề"):
            routes = data.read(root / "config/orbit-routes.json")
            rows([(k, v, "Orbit", "blue") for k, v in routes.items() if k in s.pages])
        if slug := page_select(s, "stock_page"):
            n = st.number_input("Tồn kho mục tiêu", 1, 100, 4)
            action(
                "Bổ sung Orbit",
                ["source", "--pages", slug, "--fill", str(n)],
                "Tải và mã hóa video về kho Trang.",
                slug,
            )
    else:
        action(
            "Đồng bộ Ren Muse",
            ["sync_ren_muse"],
            "Phân bổ kho, di chuyển file và có thể đăng blog thật.",
        )
    with st.expander("Kiểm kê toàn kho"):
        action(
            "Xem tồn kho",
            ["lib"] + (["--local"] if kind == "Ren Muse" else []),
            "Đọc báo cáo thư viện từ FBPageManager.",
        )
        st.caption(
            "Việc giải phóng bộ lỗi và dọn file được giữ tại công cụ gốc để tránh cấp trùng bộ hoặc xóa nhầm."
        )


def auto(s):
    ui.page_header(
        "TỰ ĐỘNG HÓA", "Autopost", "Lịch tự động của FBPageManager chạy riêng với lịch từng story"
    )
    metric(
        [
            (title, s.settings.get(key, "—"), desc)
            for title, key, desc in [
                ("Hạn mức", "daily_quota", "bài mỗi ngày"),
                ("Giãn cách", "account_gap_minutes", "phút mỗi tài khoản"),
                ("Song song", "max_parallel", "nhóm tối đa"),
                ("Thời gian", "cycle_budget_minutes", "phút mỗi chu kỳ"),
            ]
        ]
    )
    with st.container(border=True):
        if slug := page_select(s, "auto_page"):
            mode = st.radio(
                "Lượt chạy",
                ["autopost", "cycle"],
                horizontal=True,
                format_func=lambda k: "Đăng bài" if k == "autopost" else "Đăng và Follow-up",
            )
            dry = st.checkbox("Chạy thử", value=True)
            effect = (
                "Mở trình duyệt và ghi nhật ký thử."
                if dry
                else "Đăng bài thật, có thể bình luận và gửi báo cáo."
            )
            action(
                "Chạy lượt",
                [mode, "--page", slug] + (["--dry-run"] if dry else []),
                effect + " Chỉ định Trang sẽ chạy cả khi Trang tắt tự đăng.",
                slug,
            )
    with st.expander("Lịch Windows"):
        action("Xem lịch", ["schedule"], "Đọc các lịch Windows hiện tại.")
        times = st.text_input(
            "Giờ máy tính, cách nhau bằng dấu phẩy", placeholder="08:00,16:00"
        ).replace(" ", "")
        valid = all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in times.split(","))
        action(
            "Thay lịch",
            ["schedule", "--times", times],
            "Thay toàn bộ giờ chạy. Tác vụ có thể đăng thật và gửi thông báo.",
            disabled=not valid,
        )
        mins = st.number_input("Chu kỳ Follow-up (phút)", 5, 1440, 120)
        action(
            "Đặt lịch Follow-up",
            ["schedule", "--followup-every", str(mins)],
            "Tự động theo dõi và có thể bình luận trên Trang.",
        )
        action("Xóa lịch đăng", ["schedule", "--clear"], "Xóa lịch tự đăng Windows trên máy.")
        action(
            "Xóa lịch Follow-up", ["schedule", "--followup-clear"], "Xóa lịch theo dõi Windows trên máy."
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


def follow(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Follow-up", "Theo dõi lượt xem, bình luận tập 2 và link đầy đủ")
    threshold(s, False)
    if slug := page_select(s, "follow_page"):
        rows(
            [
                (
                    p.get("series_title") or p["folder"],
                    f"{views(p):,} lượt xem · {number(f.get('comments'))} bình luận",
                    f.get("status") or "Chưa quét",
                    "green" if f.get("ep2_commented_at") else "blue",
                )
                for p in s.posts
                if p["slug"] == slug and p.get("status") == "posted"
                for f in [p.get("followup") or {}]
            ]
        )
        dry = st.checkbox("Chạy thử", True)
        action(
            "Quét Trang",
            ["followup", "--page", slug] + (["--dry-run"] if dry else []),
            "Mở trình duyệt và đọc tương tác."
            if dry
            else "Có thể đăng bình luận, trả lời và gửi báo cáo.",
            slug,
        )


def repost(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Auto Repost", "Chọn nguồn cho lượt đăng tiếp theo")
    threshold(s, True)
    if slug := page_select(s, "repost_page"):
        conf = s.pages[slug].get("publish_settings") or {}
        mode = st.radio(
            "Chế độ",
            ["WAREHOUSE", "AUTO_REPOST"],
            horizontal=True,
            index=int(conf.get("mode") == "AUTO_REPOST"),
            format_func=lambda k: "Kho nguồn" if k == "WAREHOUSE" else "Top lượt xem",
        )
        st.caption("Top lượt xem dùng bộ chọn riêng, có thể bỏ qua ngưỡng và thời gian chờ của kho.")
        action(
            "Đổi chế độ",
            ["auto-repost-config", "--page", slug, "--mode", mode],
            "Áp dụng cho lượt tiếp theo của Trang.",
            slug,
        )
        with st.expander("Quy tắc đăng lại theo Trang"):
            cfg = conf.get("config") or {}
            st.caption("Lưu riêng cho Trang này. Bộ chọn Top lượt xem có thể bỏ qua các điều kiện này.")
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
            caption = st.radio(
                "Caption",
                ["ORIGINAL", "AI_REWRITE"],
                horizontal=True,
                index=int(cfg.get("caption_mode") == "AI_REWRITE"),
                key="cap_" + slug,
            )
            fallback = st.radio(
                "Khi thiếu bài",
                ["SKIP", "WAREHOUSE"],
                horizontal=True,
                index=int(cfg.get("fallback") == "WAREHOUSE"),
                key="fb_" + slug,
            )
            media = st.multiselect(
                "Loại nội dung",
                ["REEL", "VIDEO", "PHOTO"],
                default=cfg.get("allowed_media_types", ["REEL", "VIDEO"]),
                key="types_" + slug,
            )
            options.extend(
                ["--caption-mode", caption, "--fallback", fallback, "--media-types", ",".join(media)]
            )
            action(
                "Kiểm tra quy tắc",
                options + ["--dry-run"],
                "Kiểm tra với FBPageManager trước khi lưu.",
                slug,
                disabled=not media,
            )
            action(
                "Lưu quy tắc",
                options,
                "Cập nhật cấu hình đăng lại cho Trang đã chọn.",
                slug,
                disabled=not media,
            )
        action(
            "Xét ứng viên",
            ["auto-repost-candidates", "--page", slug],
            "Đồng bộ lịch sử đăng lại cục bộ và tính ứng viên.",
            slug,
        )
        ranked = sorted(
            [p for p in s.posts if p["slug"] == slug and p.get("status") == "posted"],
            key=views,
            reverse=True,
        )
        rows([(p["folder"], data.post_time(p)[:16], f"{views(p):,} xem", "green") for p in ranked[:12]])


def reports(s):
    ui.page_header("HỆ THỐNG", "Báo cáo", "Số liệu đã lưu theo ngày đăng · Giờ Việt Nam")
    today = datetime.now(jobs.VN).date()
    a, b = st.columns(2)
    first = a.date_input("Từ ngày", today - timedelta(days=29))
    last = b.date_input("Đến ngày", today)
    if first > last:
        return st.warning("Ngày kết thúc phải sau ngày bắt đầu.")
    posts = [p for p in s.posts if first.isoformat() <= data.post_time(p)[:10] <= last.isoformat()]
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
    ui.page_header("HỆ THỐNG", "Đồng bộ", "Orbit Dashboard và thông báo Telegram")
    root = data.manager()
    with st.container(border=True):
        configured = (root / "config/orbit.json").is_file()
        state = root / "logs/orbit-tick.json"
        stamp = (
            datetime.fromtimestamp(state.stat().st_mtime).strftime("%d/%m %H:%M")
            if state.exists()
            else "Chưa có lượt"
        )
        rows([("Orbit Dashboard", stamp, "Có cấu hình" if configured else "Chưa cấu hình", "blue")])
        st.caption("Các lệnh sử dụng cấu hình của FBPageManager trên máy.")
        modes = {
            "check": "Kiểm tra",
            "heartbeat": "Báo kết nối",
            "push": "Gửi dữ liệu",
            "flush": "Gửi lại hàng đợi",
        }
        key = st.selectbox("Thao tác", list(modes), format_func=modes.get)
        action(
            "Đồng bộ",
            ["dashboard_sync", key],
            "Kiểm tra dữ liệu trên máy."
            if key == "check"
            else "Gửi thông tin từ máy đến Dashboard Orbit đã cấu hình.",
            disabled=not configured,
        )
    with st.container(border=True):
        has = (root / "config/telegram.json").is_file()
        rows([("Telegram", "Thông báo và báo cáo", "Có cấu hình" if has else "Chưa cấu hình", "blue")])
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
                ("Kho cục bộ", "library"),
                ("Nhật ký", "logs"),
            ]
        ]
    )
    action("Sao lưu mã", ["snapshot"], "Tạo bản sao thư mục tools vào logs/fixes.")
    action(
        "Đóng gói", ["pack"], "Tạo gói chuyển máy. Gói có thể có cấu hình riêng tư, chỉ lưu trên máy."
    )
    with st.expander("Chạy bù theo tài khoản"):
        accounts = [
            k for k, v in s.accounts.items() if not v["checkpoint"] and v.get("browser") == "gpm"
        ]
        if accounts:
            uid = st.selectbox(
                "Tài khoản GPM", accounts, format_func=lambda k: s.accounts[k]["fb_name"] or str(k)
            )
            opts = [k for k, v in s.pages.items() if v["active"] and v["fb_uid"] == uid and "," not in k]
            pages = st.multiselect("Trang cần chạy bù", opts, format_func=lambda k: s.pages[k]["name"])
            action(
                "Chạy bù",
                ["catchup_worker", ",".join(pages)],
                "Đăng thật mỗi Trang tối đa một bài, có thể kèm bình luận và thông báo.",
                disabled=not pages,
            )
        else:
            st.caption("Chưa có tài khoản GPM sẵn sàng.")
    with st.expander("Tệp Follow-up"):
        action(
            "Kiểm tra tệp thiếu", ["sync_followup_assets"], "Quét tài sản tập 2 và tạo báo cáo cục bộ."
        )
        action(
            "Phục hồi tệp",
            ["sync_followup_assets", "--apply"],
            "Sao chép tài sản, sao lưu và cập nhật các post.json liên quan.",
        )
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
    st.caption("Di chuyển kho, sửa mã và chẩn đoán bằng script riêng thực hiện trong FBPageManager.")


SCREENS = {
    f.__name__: f for f in (accounts, pages, history, stock, auto, follow, repost, reports, sync, admin)
}

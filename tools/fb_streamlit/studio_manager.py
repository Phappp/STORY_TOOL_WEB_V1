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
import workspace_country as country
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
                if args[0] == "scan":
                    before = data.snapshot(root, posts=False)
                output = data.run(root, args, payload=payload)
        if args[0] == "scan":
            report = data.scan_report(before, data.snapshot(root, posts=False))
            st.session_state.scan_result = (report, output)
        else:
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


def ix_scan(s):
    root = data.manager()
    left, right = st.columns(2)
    with left:
        refresh = st.button(
            "Quét hồ sơ ixBrowser",
            icon=":material/refresh:",
            help="Chỉ đọc tên và ID từ Local API, không mở Facebook.",
            disabled=not local_server(),
        )
    with right:
        action(
            "Quét tất cả tài khoản",
            ["scan", "--ixbrowser"],
            "Mở lần lượt các hồ sơ ixBrowser đủ điều kiện để cập nhật tài khoản và Fanpage. "
            "Tài khoản đã gắn GPMLogin cần liên kết riêng.",
        )
    key = f"ix_profiles_{root}"
    if refresh:
        st.session_state.pop(key, None)
        try:
            with st.spinner("Đang đọc hồ sơ ixBrowser…"):
                profiles = json.loads(data.run(root, ["ix-profiles"], timeout=30))
            st.session_state[key] = {str(p["id"]): p["name"] for p in profiles}
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, KeyError, TypeError):
            st.error("Không đọc được danh sách hồ sơ. Kiểm tra Local API của ixBrowser.")
        except ValueError as exc:
            st.error(str(exc))

    profiles = st.session_state.get(key)
    if profiles is None:
        profiles = {
            str(a["ixbrowser_id"]): a.get("ixbrowser_name") or a.get("profile_name") or ""
            for a in s.accounts.values()
            if a.get("ixbrowser_id")
        }
        label = "Hồ sơ ixBrowser"
    else:
        label = f"Hồ sơ ixBrowser · {len(profiles)} hồ sơ"
    choices = {f"#{pid} · {name}": pid for pid, name in profiles.items()}
    selected = st.selectbox(
        label,
        list(choices),
        index=None,
        placeholder="Chọn hồ sơ hoặc nhập tên / ID",
        accept_new_options=True,
    )
    profile = choices.get(selected, selected or "").strip()
    invalid = not profile or profile.startswith("-")
    left, right = st.columns(2)
    with left:
        action(
            "Quét hồ sơ này",
            ["scan", "--ixbrowser", "--profile", profile],
            "Mở hồ sơ ixBrowser đã chọn để quét tài khoản Facebook và các Fanpage quản lý.",
            disabled=invalid,
        )
    with right:
        action(
            "Kiểm tra kết nối",
            ["ix-check", "--profile", profile, "--facebook"],
            "Thử tải Facebook trong hồ sơ ixBrowser rồi đóng lại. Không cập nhật tài khoản hay Trang.",
            disabled=invalid,
        )
    return profile


def browser_controls(s):
    browser = st.radio("Trình duyệt", ["ixBrowser", "GPMLogin", "Chrome"], horizontal=True)
    if browser == "ixBrowser":
        profile = ix_scan(s)
    else:
        profile = st.text_input("Tên hoặc ID hồ sơ", key=f"profile_{browser}").strip()
        args = ["scan", "--gpm"] if browser == "GPMLogin" else ["scan"]
        if profile:
            args += ["--profile", profile]
        left, right = st.columns(2)
        with left:
            action(
                "Quét tài khoản",
                args,
                "Cập nhật tài khoản và Fanpage. Quét toàn bộ GPM có thể loại hồ sơ cũ.",
                disabled=profile.startswith("-"),
            )
        with right:
            action(
                "Quét Chrome và GPM",
                ["scan", "--all"],
                "Quét toàn bộ Chrome và GPM, có thể loại hồ sơ cũ. Giữ hồ sơ ixBrowser.",
            )
        if browser == "GPMLogin":
            left, right = st.columns(2)
            with left:
                action("Kiểm tra hồ sơ", ["gpm-check"], "Đối chiếu tài khoản với hồ sơ GPM.")
            with right:
                action(
                    "Cập nhật ID GPM",
                    ["gpm-check", "--apply"],
                    "Cập nhật profiles.json và thông tin Trang.",
                )
    if browser != "Chrome" and s.accounts:
        with st.expander("Liên kết tài khoản đã có"):
            uid = st.selectbox(
                "Tài khoản",
                list(s.accounts),
                format_func=lambda k: f"{s.accounts[k]['fb_name'] or 'Facebook'} · UID {k}",
            )
            action(
                "Liên kết hồ sơ",
                ["ix-link" if browser == "ixBrowser" else "gpm-link", str(uid), profile],
                f"Chuyển tài khoản này và các Trang liên quan sang hồ sơ {browser} đã chọn.",
                disabled=not profile or profile.startswith("-"),
            )


def scan_result(s):
    result = st.session_state.pop("scan_result", None)
    if not result:
        return
    report, warnings = result
    added = report["added"]
    updated = report["updated"]
    st.subheader("Kết quả quét")
    metric(
        [
            ("Thêm mới", len(added), "Tài khoản"),
            ("Cập nhật", len(updated), "Tài khoản"),
            ("Fanpage", len(report["pages"]), "Đang hoạt động"),
            ("Đã lưu", len(s.accounts), "Tổng tài khoản"),
        ]
    )
    if report["removed"]:
        st.warning(f"Đã gỡ {report['removed']} tài khoản cũ theo cấu hình quét.")
    if not added and not updated:
        st.info("Không có tài khoản mới hoặc thay đổi được ghi nhận.")
    if warnings:
        with st.expander(f"Cảnh báo khi quét · {len(warnings.splitlines())}"):
            st.text(warnings)
    if report["pages"]:
        with st.expander("Fanpage của các tài khoản vừa quét"):
            items = []
            for slug in report["pages"]:
                page = s.pages.get(slug)
                if page:
                    uid = page["fb_uid"]
                    name = s.accounts.get(uid, {}).get("fb_name") or str(uid)
                    items.append((page["name"], name, "Hoạt động", "green"))
            with st.container(height=260, border=False):
                rows(items)


@st.dialog("Xóa tài khoản đã lưu")
def remove_dialog(uid, name, browser, count, version):
    st.text(f"{name} · {browser} · UID {uid}")
    st.warning(
        f"Gỡ tài khoản khỏi danh sách đã lưu và ngừng sử dụng {count} Fanpage liên quan. "
        "Hồ sơ trình duyệt, tài khoản Facebook và lịch sử bài đăng vẫn được giữ."
    )
    st.caption("Quét lại hồ sơ có thể thêm tài khoản này trở lại.")
    confirm_removal("remove-account", str(uid), {"version": version})


@st.dialog("Gỡ Fanpage khỏi danh sách đang dùng")
def remove_page_dialog(page, owner, version):
    st.text(f"{page['name']} · {page.get('page_id') or page['slug']}")
    st.caption(f"Tài khoản quản lý · {owner}")
    st.warning(
        "Tool sẽ ngừng đăng lên Trang này. Fanpage trên Facebook, tài khoản quản lý, "
        "các Trang khác và lịch sử bài đăng vẫn được giữ nguyên."
    )
    st.caption("Trang chuyển sang Đã ngừng. Quét lại hồ sơ có thể kích hoạt lại Trang.")
    confirm_removal(
        "remove-fanpage",
        page["slug"],
        {"version": version, "owner": page["fb_uid"], "page_id": page.get("page_id")},
    )


def confirm_removal(cmd, key, payload):
    single_page = cmd == "remove-fanpage"
    cancel, submit = st.columns(2)
    if cancel.button("Hủy", width="stretch"):
        st.rerun()
    if not submit.button(
        "Xác nhận gỡ" if single_page else "Xác nhận xóa",
        type="primary",
        width="stretch",
        disabled=not local_server(),
    ):
        return
    lock = action_lock()
    if not lock.acquire(blocking=False):
        st.warning("Đang có lệnh chạy. Vui lòng chờ.")
        return
    try:
        data.run(
            data.manager(),
            [cmd, key],
            payload={**payload, "calendar": str(calendar_path())},
        )
    except ValueError as exc:
        st.error(str(exc))
        return
    except (OSError, subprocess.TimeoutExpired):
        st.error("Không nhận được kết quả. Kiểm tra lại danh sách.")
        return
    finally:
        read_manager.clear()
        lock.release()
    message = (
        "Đã gỡ Fanpage khỏi danh sách đang dùng."
        if single_page
        else "Đã xóa tài khoản khỏi danh sách đã lưu."
    )
    st.toast(message, icon=":material/check_circle:")
    st.rerun()


def accounts(s):
    ui.page_header("FACEBOOK", "Tài khoản", "Quét hồ sơ, tài khoản Facebook và Fanpage")
    scan_result(s)
    with st.container(border=True):
        browser_controls(s)
    counts = Counter(p["fb_uid"] for p in s.pages.values() if p["active"])
    browsers = {"ixbrowser": "ixBrowser", "gpm": "GPMLogin", "chrome": "Chrome"}
    st.subheader(f"Tài khoản đã lưu · {len(s.accounts)}")
    if not s.accounts:
        return st.caption("Chưa lưu tài khoản nào.")
    recent = sorted(s.accounts.items(), key=lambda item: item[1]["scanned_at"] or "", reverse=True)
    with st.container(key="saved_accounts", gap=None):
        for uid, a in recent:
            name = a["fb_name"] or str(uid)
            browser = browsers.get(a["browser"], a["browser"] or "Chrome")
            detail = f"{browser} · {counts[uid]} Trang · UID {uid}"
            if a["scanned_at"]:
                detail += " · " + a["scanned_at"]
            info, remove = st.columns([12, 1], vertical_alignment="center")
            with info:
                rows(
                    [
                        (
                            name,
                            detail,
                            "Cần xác minh" if a["checkpoint"] else "Đã kết nối",
                            "red" if a["checkpoint"] else "green",
                        )
                    ]
                )
            if remove.button(
                "",
                icon=":material/delete:",
                key=f"remove_account_{uid}",
                help=f"Xóa tài khoản đã lưu · {name}",
                disabled=not local_server(),
            ):
                root = data.manager()
                version = data.account_version(root)
                fresh = data.snapshot(root, posts=False)
                if fresh.accounts.get(uid) != a:
                    read_manager.clear()
                    st.rerun()
                count = sum(p["fb_uid"] == uid and p["active"] for p in fresh.pages.values())
                remove_dialog(uid, name, browser, count, version)


@st.dialog("Xóa Fanpage hàng loạt")
def remove_pages_dialog(selected, pages, version):
    st.subheader(f"{len(selected)} Fanpage đã ngừng")
    st.warning(
        "Các Trang được chọn sẽ biến khỏi danh sách sử dụng của tool. "
        "Dữ liệu Trang và lịch sử bài đăng được chuyển vào .trash để có thể khôi phục."
    )
    with st.expander("Xem danh sách Trang", expanded=len(selected) <= 12):
        st.text("\n".join(f"• {pages[slug]['name']} · {slug}" for slug in selected))
    cancel, submit = st.columns(2)
    if cancel.button("Hủy", width="stretch"):
        st.rerun()
    if not submit.button("Xác nhận xóa", type="primary", width="stretch", disabled=not local_server()):
        return
    lock = action_lock()
    if not lock.acquire(blocking=False):
        st.warning("Đang có lệnh chạy. Vui lòng chờ.")
        return
    try:
        root = data.manager()
        data.run(
            root,
            ["remove-fanpages"],
            payload={
                "version": version,
                "calendar": str(calendar_path()),
                "slugs": selected,
                "pages": {
                    slug: {"fb_uid": pages[slug]["fb_uid"], "page_id": pages[slug].get("page_id")}
                    for slug in selected
                },
            },
        )
    except ValueError as exc:
        st.error(str(exc))
        return
    except (OSError, subprocess.TimeoutExpired):
        st.error("Không nhận được kết quả. Kiểm tra lại danh sách Fanpage.")
        return
    finally:
        read_manager.clear()
        lock.release()
    st.session_state.pop("fanpage_bulk_select", None)
    st.toast(f"Đã xóa {len(selected)} Fanpage khỏi tool.", icon=":material/check_circle:")
    st.rerun()


def pages(s):
    doc = country.registry()
    cfg = country.get(stories.current(), doc)
    ui.page_header("FACEBOOK", "Fanpage", "Chọn Trang đích cho story trong workspace")
    if cfg:
        from brand_ui import render
        with st.expander("Tên và avatar · " + country.label(cfg), icon=":material/portrait:"):
            render(stories.current(), s, cfg, action_lock())
    scan_result(s)
    with st.expander("Quét Fanpage trên ixBrowser"):
        ix_scan(s)
    total = len(s.pages)
    active = sum(p["active"] for p in s.pages.values())
    inactive_pages = {slug: page for slug, page in s.pages.items() if not page["active"]}
    if inactive_pages:
        with st.expander(f"Xóa hàng loạt Fanpage đã ngừng · {len(inactive_pages)}"):
            choose_all, clear = st.columns(2)
            if choose_all.button(
                f"Chọn tất cả {len(inactive_pages)}", key="fanpage_select_all", width="stretch"
            ):
                st.session_state["fanpage_bulk_select"] = list(inactive_pages)
                st.rerun()
            if clear.button("Bỏ chọn", key="fanpage_clear_selection", width="stretch"):
                st.session_state.pop("fanpage_bulk_select", None)
                st.rerun()
            selected = st.multiselect(
                "Fanpage cần xóa",
                list(inactive_pages),
                format_func=lambda slug: f"{inactive_pages[slug]['name']} · {slug}",
                key="fanpage_bulk_select",
                placeholder="Chọn một hoặc nhiều Fanpage",
            )
            if st.button(
                f"Xóa {len(selected)} Fanpage đã chọn",
                type="primary",
                disabled=not selected or not local_server(),
                key="remove_selected_fanpages",
                icon=":material/delete:",
            ):
                root = data.manager()
                fresh = data.snapshot(root, posts=False)
                if any(fresh.pages.get(slug) != inactive_pages[slug] for slug in selected):
                    read_manager.clear()
                    st.rerun()
                remove_pages_dialog(selected, inactive_pages, data.account_version(root))
    options = {
        "active": f"Đang dùng · {active}",
        "inactive": f"Đã ngừng · {total - active}",
        "all": f"Tất cả · {total}",
    }
    scope = st.radio(
        "Danh sách Fanpage",
        list(options),
        format_func=options.get,
        horizontal=True,
        label_visibility="collapsed",
        key="fanpage_scope",
    )
    q = normalize(
        st.text_input(
            "Tìm Trang", placeholder="Tên Trang, ID hoặc tài khoản", label_visibility="collapsed"
        )
    ).strip()

    def owner(p):
        uid = p["fb_uid"]
        acc = s.accounts.get(uid)
        if not acc:
            return f"Tài khoản đã gỡ · UID {uid}"
        browser = {"gpm": "GPMLogin", "ixbrowser": "ixBrowser"}.get(acc["browser"], "Chrome")
        return f"{acc['fb_name'] or uid} · {browser}"

    listed = [
        (k, p)
        for k, p in s.pages.items()
        if (scope == "all" or p["active"] == (scope == "active"))
        and q in normalize(f"{p['name']} {k} {p.get('page_id') or ''} {owner(p)} {p['fb_uid']}")
    ]
    if not listed:
        return st.info("Chưa có Trang phù hợp.")
    listed.sort(
        key=lambda pair: (
            pair[1]["active"],
            s.accounts.get(pair[1]["fb_uid"], {}).get("scanned_at") or "",
        ),
        reverse=True,
    )
    with st.container(height=min(370, 40 + 80 * len(listed)), border=True, key="saved_pages", gap=None):
        for k, p in listed:
            detail = f"{owner(p)} · {p.get('page_id') or k}"
            try:
                link = country.owner(doc, p)
            except ValueError:
                link = {}
            detail += " · " + country.label(link, "Chưa liên kết")
            if not p["active"]:
                rows([(p["name"], detail, p["reason"], "red")])
                continue
            info, remove = st.columns([12, 1], vertical_alignment="center")
            with info:
                rows([(p["name"], detail, "Đang dùng", "green")])
            if remove.button(
                "",
                icon=":material/delete:",
                key=f"remove_fanpage_{k}",
                help=f"Gỡ Fanpage · {p['name']}",
                disabled=not local_server(),
            ):
                root = data.manager()
                version = data.account_version(root)
                if data.snapshot(root, posts=False).pages.get(k) != p:
                    read_manager.clear()
                    st.rerun()
                remove_page_dialog(p, owner(p), version)
    targets = [k for k, p in listed if p["active"]]
    if not targets:
        return
    slug = st.selectbox("Trang đích", targets, format_func=lambda k: s.pages[k]["name"] + " · " + k)
    if s.pages[slug]["active"]:
        a, b = st.columns(2)
        if a.button("Lập lịch cho Trang", type="primary", disabled=not country.allowed(cfg, s.pages[slug])):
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
    doc = country.registry()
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
                "Quốc kỳ": country.icon((p.get("origin") or country.get(
                    p.get("workspace") if p.get("source") == "sstorytool" else None, doc)).get("country")) or None,
                "Trang": s.pages[p["slug"]]["name"],
                "Bài": p["folder"],
                "Thời điểm": data.post_time(p)[:19],
                "Trạng thái": p.get("status"),
                "Lượt xem": views(p),
            }
            for p in listed
        ],
        column_config={"Quốc kỳ": st.column_config.ImageColumn(width=70)},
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


def background():
    label = "Lịch đăng"
    with st.expander("Chạy nền trên Windows · " + label):
        note = "Mỗi phút kiểm tra lịch StoryTool đã duyệt, kể cả khi đóng Studio."
        st.caption(note + " Máy cần bật và đăng nhập Windows.")
        action("Xem trạng thái " + label, ["studio-task", "status"], "Đọc Windows Task Scheduler.")
        action("Bật chạy nền " + label, ["studio-task", "start"], "Tạo tác vụ Windows. " + note)
        action(
            "Tắt chạy nền " + label,
            ["studio-task", "stop"],
            "Gỡ tác vụ riêng của Studio. Lượt đang chạy sẽ tiếp tục.",
        )


def follow(s):
    ui.page_header("TỰ ĐỘNG HÓA", "Follow-up", "Theo dõi lượt xem, bình luận tập 2 và link đầy đủ")
    from studio_follow_ui import schedule

    schedule(s, action_lock())
    threshold(s, False)
    st.markdown("**Quét thủ công**")
    if slug := page_select(s, "follow_page"):
        rows(
            [
                (
                    p.get("story_id") or p["folder"],
                    f"{views(p):,} lượt xem · {number(f.get('comments'))} bình luận",
                    ("Chưa xác minh" if not p.get("verified") else
                     {"metrics": "Theo dõi", "waiting": "Chờ ngưỡng", "expired": "Hết hạn"}.get(
                         f.get("status"), f.get("status") or "Chưa quét")),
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
    if slug := page_select(s, "repost_page", workspace=country.get(stories.current())):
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
                and country.post_allowed(p, s.pages[slug])
            ],
            key=views,
            reverse=True,
        )
        eligible = []
        listing = []
        available = set(stories.list_story_ids(ws)) if ws else set()
        for p in ranked:
            reason = (jobs.repost_reason(s, p) if p.get("story_id") in available
                      else "Gói không còn trên máy")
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


def report_time(value):
    """Format persisted StoryTool timestamps in the workspace timezone."""
    if not value:
        return "Chưa có"
    text = str(value).strip()
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=jobs.VN)
        return stamp.astimezone(jobs.VN).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return text[:16]


def followup_label(followup):
    if followup.get("link_replied_at"):
        return "Đã trả lời link"
    if followup.get("link_commented_at"):
        return "Đã gắn link"
    if followup.get("ep2_commented_at"):
        return "Đã bình luận tập 2"
    return {
        "waiting": "Đang theo dõi",
        "metrics": "Đủ ngưỡng",
        "expired": "Hết hạn",
    }.get(followup.get("status"), "Chưa theo dõi")


def report_details(s, posted):
    """Page-level report with per-Reel follow-up timestamps and details."""
    by_page = {}
    for post in posted:
        by_page.setdefault(post["slug"], []).append(post)
    if not by_page:
        return

    st.divider()
    st.subheader("Chi tiết theo Fanpage")
    st.caption("Chọn một Fanpage để xem từng Reel, số liệu và lần theo dõi gần nhất.")
    slugs = sorted(by_page, key=lambda slug: s.pages.get(slug, {}).get("name", slug).lower())
    selected = st.selectbox(
        "Fanpage",
        slugs,
        format_func=lambda slug: s.pages.get(slug, {}).get("name") or slug,
        key="report_page_detail",
    )
    page_posts = sorted(by_page[selected], key=data.post_time, reverse=True)
    page = s.pages.get(selected, {})
    followups = [p.get("followup") or {} for p in page_posts]
    latest_check = max((f.get("last_check") or "" for f in followups), default="")
    metric(
        [
            ("Reel", len(page_posts), "trong kỳ"),
            ("Lượt xem", f"{sum(map(views, page_posts)):,}", "đã ghi nhận"),
            ("Bình luận", f"{sum(number(f.get('comments')) for f in followups):,}", "đã ghi nhận"),
            ("Theo dõi gần nhất", report_time(latest_check), "Giờ Việt Nam"),
        ]
    )
    table = []
    for post, followup in zip(page_posts, followups):
        table.append(
            {
                "Story": post.get("story_id") or post.get("folder", "—"),
                "Nội dung": (post.get("text") or "").replace("\n", " ")[:90],
                "Đăng lúc": report_time(post.get("posted_at") or data.post_time(post)),
                "Theo dõi gần nhất": report_time(followup.get("last_check")),
                "Lượt xem": views(post),
                "Bình luận": number(followup.get("comments")),
                "Follow-up": followup_label(followup),
            }
        )
    st.dataframe(table, hide_index=True, use_container_width=True)

    st.markdown("#### Chi tiết từng bài")
    for post, followup in zip(page_posts, followups):
        story = post.get("story_id") or post.get("folder", "Story")
        title = (post.get("text") or "Chưa có caption").replace("\n", " ").strip()
        with st.expander(f"{story} · {title[:72]}"):
            left, right = st.columns(2)
            left.markdown(f"**Đăng lúc**  \n{report_time(post.get('posted_at') or data.post_time(post))}")
            right.markdown(f"**Theo dõi gần nhất**  \n{report_time(followup.get('last_check'))}")
            left.markdown(f"**Lượt xem**  \n{views(post):,}")
            right.markdown(f"**Bình luận**  \n{number(followup.get('comments')):,}")
            st.caption(f"Trạng thái Follow-up · {followup_label(followup)}")
            st.markdown("**Caption**")
            st.write(post.get("text") or "Chưa có caption.")
            events = [
                ("Bình luận tập 2", followup.get("ep2_commented_at")),
                ("Gắn link", followup.get("link_commented_at")),
                ("Trả lời link", followup.get("link_replied_at")),
            ]
            events = [(label, report_time(stamp)) for label, stamp in events if stamp]
            if events:
                st.markdown("**Lịch sử Follow-up**")
                rows([(label, stamp, "Đã ghi nhận", "green") for label, stamp in events])
            if post.get("url"):
                st.link_button("Mở bài trên Facebook", post["url"], icon=":material/open_in_new:")


def reports(s):
    import studio_views
    from contextlib import closing

    ui.page_header("HỆ THỐNG", "Báo cáo", "Số liệu đã lưu theo ngày đăng · Giờ Việt Nam")
    with st.expander("Lượt xem Reel StoryTool theo Page · Hôm nay và 7 ngày qua"):
        with closing(studio_views.connect()) as db:
            rows = studio_views.summary(db, s.posts, s.pages, datetime.now(jobs.VN))
        if rows:
            st.dataframe([studio_views.display(row) for row in rows], hide_index=True)
        st.caption("Tính trên Reel đang theo dõi, độc lập với bộ lọc ngày đăng. "
                   "Mốc cũ nhất là lần đo gần nhất của Reel cập nhật chậm nhất trên Page. "
                   "Dấu — nghĩa là chưa đủ dữ liệu để tính.")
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
                    "Theo dõi gần nhất": report_time(
                        max(
                            ((p.get("followup") or {}).get("last_check") or "" for p in batch),
                            default="",
                        )
                    ),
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
    report_details(s, posted)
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


def cleanup_panel(root, ws):
    import studio_cleanup as cleanup

    if not ws or not local_server():
        return
    path = calendar_path()
    rule = cleanup.current(path, root, ws)
    cfg = country.get(ws)
    with st.container(border=True):
        title, refresh = st.columns([3, 1], vertical_alignment="center")
        title.markdown("### Giải phóng dung lượng")
        refresh.button("Quét lại", icon=":material/refresh:", key="cleanup_refresh")
        st.caption(f"{cfg.get('name') or ws.name} · Chỉ xóa gói trên máy. Giữ bài Facebook, blog và lịch sử đăng.")
        if rule:
            status, stop = st.columns([3, 1], vertical_alignment="center")
            due = datetime.fromtimestamp(rule["due"], jobs.VN).strftime("%d/%m %H:%M")
            status.markdown(f"**Đang bật** · Kiểm tra tiếp lúc {due}")
            if stop.button("Tắt tự động", key="cleanup_stop"):
                cleanup.configure(path, root, ws, False)
                st.rerun()
            if rule["result"]:
                st.caption(rule["result"])
        try:
            threshold, items = cleanup.preview(path, root, ws)
        except (ValueError, OSError) as exc:
            st.warning(str(exc))
            return
        mode_label = "Một trong hai" if threshold["mode"] == "any" else "Cả hai"
        views_value = f'{threshold["views"]:,}' if threshold["views"] else "Tắt"
        comments_value = f'{threshold["comments"]:,}' if threshold["comments"] else "Tắt"
        st.markdown("**Ngưỡng đăng lại hiện tại**")
        threshold_cards = st.columns(3)
        threshold_cards[0].metric("Lượt xem", views_value, "ngưỡng chung")
        threshold_cards[1].metric("Bình luận", comments_value, "ngưỡng chung")
        threshold_cards[2].metric("Điều kiện", mode_label, "để giữ bài")
        minimums = sorted({(item["pages"][slug], value)
                           for item in items for slug, value in item["minimum"].items()})
        if minimums:
            minimum_text = " · ".join(f"{name}: {value:,} lượt xem" for name, value in minimums)
            st.caption("Mức xem tối thiểu theo Fanpage · " + minimum_text)
        terms = [f"{threshold[k]:,} {label}" for k, label in (("views", "lượt xem"), ("comments", "bình luận"))
                 if threshold[k]]
        target = (" và " if threshold["mode"] == "all" else " hoặc ").join(terms)
        st.write("Sau 72 giờ từ khi đăng Reel, chỉ dọn gói đã xác minh có số liệu Follow-up mới dưới ngưỡng đăng lại.")
        st.caption("Giữ bài đạt mức xem tối thiểu của Page" + (f" và ngưỡng chung ({target})." if target else ".")
                   + " Giữ cả gói nếu một bài từng đạt ngưỡng, thiếu số liệu hoặc còn lịch.")
        ready = [i for i in items if not i["reason"]]
        kept = [i for i in items if i["reason"]]
        size = sum(i["size"] for i in ready) / 1048576
        st.markdown(f"**Dự kiến xóa · {len(ready)} gói · {size:,.1f} MB**")

        def listing(group):
            rows = []
            for item in group:
                for post in item["posts"]:
                    f = post.get("followup") or {}
                    row = {"Story": item["sid"], "Fanpage": item["pages"][post["slug"]]}
                    if item["reason"]:
                        row["Giữ lại"] = item["reason"]
                        stamp = jobs.repost_rules(root).parse_time(post.get("posted_at"))
                        if stamp:
                            row["Đủ 72 giờ"] = (stamp + cleanup.AGE).astimezone(jobs.VN).strftime("%d/%m %H:%M")
                    else:
                        row["MB/gói"] = round(item["size"] / 1048576, 2)
                    row.update({"Lượt xem": f.get("views"), "Bình luận": f.get("comments"),
                                "Đăng": report_time(post.get("posted_at")),
                                "Follow-up": report_time(f.get("last_check")),
                                "Mức xem tối thiểu": item["minimum"].get(post["slug"])})
                    rows.append(row)
            st.dataframe(rows, hide_index=True, width="stretch")

        if ready:
            listing(ready)
        else:
            st.caption("Chưa có gói nào đủ điều kiện xóa.")
        if kept:
            with st.expander(f"Đang giữ lại · {len(kept)} gói"):
                listing(kept)
        st.caption("Kiểm tra mỗi 15 phút khi Studio hoặc tác vụ lịch chạy. Xóa vĩnh viễn, không sao lưu, không qua thùng rác.")
        if not rule:
            accepted = st.checkbox("Tôi đồng ý xóa tự động các gói đủ điều kiện trong workspace này",
                                   key="cleanup_accept_" + cfg["workspace_id"])
            if st.button("Bật dọn tự động", disabled=not accepted, icon=":material/auto_delete:"):
                cleanup.configure(path, root, ws, True)
                st.rerun()


def admin(s):
    ui.page_header("HỆ THỐNG", "Bảo trì", "Dung lượng và chẩn đoán trên máy")
    root = data.manager()
    cleanup_panel(root, stories.current())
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

"""Edit Windows Follow-up schedules without starting a scan on a Streamlit rerun."""

import subprocess

import streamlit as st

import studio_data as data
import studio_follow as follow
import studio_worker as worker
from studio_ui import calendar_path, local_server, read_manager, rows


@st.cache_data(ttl=30, show_spinner=False)
def inventory(root, db):
    return worker.schedules(root, db)


@st.dialog("Xác nhận lịch Follow-up")
def confirm(lock, old, plan, names):
    root, db = data.manager(), calendar_path()
    if plan:
        st.markdown(f"**{len(names)} Trang · mỗi {plan['minutes']} phút · tối đa {plan['workers']} luồng**")
        st.text(", ".join(names))
        st.warning("Lượt đầu bắt đầu sau 15 giây. Có thể gửi bình luận và trả lời theo ngưỡng đã đặt.")
    else:
        st.warning("Tắt lịch cho toàn bộ Trang trong nhóm này. Lượt đang chạy sẽ tiếp tục.")
    if not st.button("Xác nhận", type="primary", disabled=not local_server()):
        return
    if not lock.acquire(blocking=False):
        st.warning("Đang có lệnh chạy. Vui lòng chờ.")
        return
    try:
        current = worker.schedules(root, db)
        previous = old["args"] if old else ""
        if old and not any(item["args"] == previous for item in current):
            raise ValueError("Lịch đã thay đổi. Hãy làm mới.")
        if plan:
            pages = data.snapshot(root, posts=False).pages
            for slug, expected in plan["targets"].items():
                p = pages.get(slug)
                if not p or not p["active"] or follow.binding(p) != expected:
                    raise ValueError("Liên kết Fanpage đã đổi. Hãy làm mới.")
                if any(slug in item["targets"] and item["args"] != previous for item in current):
                    raise ValueError("Trang đã có lịch khác. Hãy làm mới.")
            worker.task("update" if old else "start", root, db, plan["anchor"], plan=plan, previous=previous)
        else:
            worker.task("stop", root, db, old["anchor"], previous=previous)
        st.session_state.follow_notice = "Đã lưu lịch Follow-up." if plan else "Đã tắt lịch Follow-up."
        st.rerun()
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        st.error(str(exc) if isinstance(exc, ValueError) else "Không thể cập nhật lịch Windows.")
    finally:
        inventory.clear()
        lock.release()


def schedule(s, lock):
    st.caption("Telegram · Lượt quét đầu tiên từ 21:00 mỗi ngày gửi lượt xem theo Page, "
               "mức tăng hôm nay và 7 ngày qua. Chủ nhật tổng kết tuần trong cùng tin.")
    if note := st.session_state.pop("follow_notice", None):
        st.success(note)
    with st.container(border=True, key="follow_schedule"):
        title, refresh = st.columns([3, 1], vertical_alignment="center")
        title.markdown("**Lịch tự động**")
        if refresh.button("Làm mới", key="follow_refresh", icon=":material/refresh:"):
            inventory.clear()
            read_manager.clear()
            st.rerun()
        if not local_server():
            st.caption("Mở Studio trên máy cục bộ để quản lý lịch Windows.")
            return
        try:
            with st.spinner("Đọc lịch Windows…"):
                tasks = inventory(data.manager(), calendar_path())
        except (OSError, ValueError, subprocess.TimeoutExpired):
            st.warning("Không đọc được lịch Windows. Hãy kiểm tra quyền Task Scheduler rồi làm mới.")
            return

        def name(slug):
            return s.pages.get(slug, {}).get("name") or slug

        index = 0
        if len(tasks) > 1:
            index = st.selectbox("Lịch cần chỉnh", range(len(tasks)),
                                 format_func=lambda i: ", ".join(map(name, tasks[i]["targets"])))
        old = tasks[index] if tasks else {}
        anchor = old.get("anchor", follow.GROUP)
        targets = old.get("targets", {})
        running = old.get("state") == "Running"
        if old:
            state = {"Running": "Đang quét", "Ready": "Đã bật", "Disabled": "Đã tắt"}
            desc = f"{len(targets)} Trang · mỗi {old['minutes']} phút · {old['workers']} luồng"
            if old["next"]:
                desc += " · Lượt tới " + old["next"]
            rows([("Lịch hiện tại", desc, state.get(old["state"], old["state"]),
                   "green" if old["state"] in ("Ready", "Running") else "blue")])
            if not running and old["result"] not in (0, 267011):
                st.warning("Lượt trước có lỗi. Kiểm tra trạng thái Trang và hồ sơ trình duyệt.")
        else:
            st.caption("Chưa bật lịch. Máy cần bật và đăng nhập Windows để quét nền.")
        other = {k for item in tasks if item is not old for k in item["targets"]}
        options = [k for k, p in s.pages.items() if p["active"] and k not in other]
        default = [k for k in targets if k in options and (
            (str(s.pages[k]["fb_uid"]) == old["owner"]) if "owner" in old
            else follow.binding(s.pages[k]) == targets[k])]
        if len(default) != len(targets):
            st.warning("Trang đã ngừng hoặc đổi liên kết, cần chọn lại trước khi lưu: "
                       + ", ".join(name(k) for k in targets if k not in default))
        a, b = st.columns(2)
        minutes = a.number_input("Chu kỳ (phút)", 1, follow.MAX_MINUTES, old.get("minutes", 60),
                                 key="follow_minutes_" + anchor, help="Nếu lượt trước chưa xong, Windows sẽ bỏ qua lần kích hoạt kế tiếp.")
        workers = b.number_input("Số luồng tối đa", 1, follow.MAX_WORKERS,
                                 4 if "owner" in old else old.get("workers", 4),
                                 key="follow_workers_" + anchor, help="Mỗi luồng xử lý một hồ sơ trình duyệt tại một thời điểm.")
        if st.checkbox(f"Chọn tất cả {len(options)} Trang khả dụng", key="follow_all_" + anchor):
            selected = options
        else:
            selected = st.multiselect("Fanpage tự động", options, default=default, format_func=name,
                                      placeholder="Chọn một hoặc nhiều Trang", key="follow_selected_" + anchor)
        pages = [s.pages[k] for k in selected]
        profiles = len({follow.profile(p) for p in pages})
        if pages:
            verified = sum(1 for p in s.posts if p["slug"] in selected and p.get("status") == "posted"
                           and p.get("source") == "sstorytool" and p.get("type") == "reel" and p.get("verified"))
            st.caption(f"{len(pages)} Trang · {profiles} hồ sơ · tối đa {min(profiles, workers)} luồng thực tế"
                       f" · {verified} Reel đã xác minh")
            if len(pages) > profiles:
                st.caption("Các Trang chung hồ sơ chạy lần lượt.")
            if not verified:
                st.caption("Chưa có Reel đã xác minh. Lịch sẽ tự quét khi có bài đủ điều kiện.")
        a, b = st.columns(2)
        if a.button("Cập nhật lịch" if old else "Bật lịch", type="primary", icon=":material/schedule:",
                    disabled=not pages or running, key="follow_save"):
            plan = follow.make_plan(anchor, minutes, workers, pages)
            confirm(lock, old, plan, list(map(name, selected)))
        if old and b.button("Tắt lịch", icon=":material/pause:", key="follow_stop"):
            confirm(lock, old, None, [])

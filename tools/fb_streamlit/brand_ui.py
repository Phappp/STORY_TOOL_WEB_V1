"""Workspace Page identity editor."""
from datetime import datetime
import streamlit as st
import page_brand as brand
import brand_secret
from studio_ui import local_server


def credentials(ws, t, lock):
    if not local_server():
        return
    key = f"brand_auth_{t['workspace_id']}_{t['uid']}_{t['profile']}"
    try:
        saved = brand_secret.exists(t)
        with st.expander("Mật khẩu xác nhận Facebook · " + ("Đã lưu" if saved else "Chưa lưu")):
            st.caption(f"ixBrowser #{t['profile']} · Dùng chung cho các Trang của tài khoản này "
                       "trong workspace. Mã hóa theo người dùng Windows. Bạn tự xác nhận trên Facebook.")
            with st.form(key, clear_on_submit=True):
                value = st.text_input("Mật khẩu Facebook", type="password", max_chars=1024,
                                      autocomplete="off", key=key+"_input")
                save = st.form_submit_button("Cập nhật mật khẩu" if saved else "Lưu mật khẩu")
            if save:
                if not value:
                    st.warning("Nhập mật khẩu trước khi lưu.")
                    return
                with lock:
                    if brand.target(ws, brand.data.snapshot(brand.data.manager(), False), t["slug"]) != t:
                        raise ValueError()
                    brand_secret.save(t, value)
                st.rerun()
            if saved:
                if st.button("Xem một lần để nhập thủ công", key=key+"_view"):
                    st.warning("Mật khẩu sẽ ẩn lại khi trang cập nhật.")
                    st.code(brand_secret.load(t), language=None)
                    st.button("Ẩn ngay", key=key+"_hide")
                if st.button("Quên mật khẩu đã lưu", key=key+"_forget"):
                    with lock:
                        brand_secret.forget(t)
                    st.rerun()
    except (ValueError, OSError, KeyError, TypeError):
        st.error("Không thể truy cập mật khẩu. Kiểm tra tài khoản Windows và liên kết Fanpage.")


@st.dialog("Xác nhận thay đổi trên Facebook", width="large")
def confirm(ws, batch, fields, lock):
    st.warning("Thay đổi công khai. Facebook có thể yêu cầu xác thực hoặc xét duyệt tên.")
    if "name" in fields:
        st.warning("Facebook cảnh báo có thể phải chờ 60 ngày để đổi tên lần nữa.")
    st.write(" · ".join("Tên Trang" if f == "name" else "Avatar" for f in fields))
    for t, version in batch:
        rec = brand.read(version)
        a, b = st.columns([1, 6])
        a.image(str(brand.avatar(t, rec)), width=64)
        b.text(t["current"] + (" → " + rec["name"] if "name" in fields else ""))
        b.caption(f"ID {t['pid']} · ixBrowser #{t['profile']}")
    key = "sent_" + str(hash(tuple((str(v), tuple(fields)) for _, v in batch)))
    if key in st.session_state:
        st.text(st.session_state[key])
        if st.button("Đóng"):
            del st.session_state[key]
            st.rerun()
        return
    if not st.button(f"Áp dụng cho {len(batch)} Trang", type="primary", disabled=not local_server()):
        return
    if not lock.acquire(False):
        st.warning("Đang có thao tác khác.")
        return
    results = []
    def submit():
        for t, version in batch:
            brand.check(ws, t, version)
        for t, version in batch:
            for field in fields:
                with st.spinner("Đang xử lý " + t["current"]):
                    status = brand.apply(ws, t, version, field)
                results.append(f"{t['current']} · {field} · {status}")
                if not status.startswith("Đã gửi"):
                    results.append("Đã dừng để kiểm tra trước khi tiếp tục.")
                    return
    try:
        submit()
    except (OSError, ValueError, KeyError) as exc:
        results.append(str(exc))
    finally:
        lock.release()
    st.session_state[key] = "\n".join(results)
    st.rerun(scope="fragment")


def render(ws, s, cfg, lock):
    if not cfg["active"]:
        return st.info("Workspace đang tạm dừng.")
    targets = {}
    for slug, p in s.pages.items():
        if p["active"] and "id:" + str(p.get("page_id")) in cfg["pages"]:
            try:
                targets[slug] = brand.target(ws, s, slug)
            except ValueError:
                continue
    if not targets:
        return st.info("Liên kết Trang ixBrowser trong Cấu hình → Workspace.")
    drafts = {k: brand.history(t) for k, t in targets.items()}
    ready = [k for k, versions in drafts.items() if versions]
    st.caption(f"{cfg['language']} · {len(ready)}/{len(targets)} Trang có bản nháp · Lưu cục bộ")
    edit, bulk = st.tabs(["Chỉnh sửa", "Áp dụng hàng loạt"])
    def label(k):
        return targets[k]["current"] + " · " + targets[k]["pid"]
    with edit:
        slug = st.selectbox("Fanpage", list(targets), format_func=label, key="brand_pick_"+cfg["workspace_id"])
        t = targets[slug]
        credentials(ws, t, lock)
        versions = drafts[slug]
        latest = next(iter(versions), None)
        token = str(brand.folder(t)) + str(latest)
        if len(versions) > 1:
            version = st.selectbox("Phiên bản", versions, key=token,
                format_func=lambda v: datetime.strptime(v.stem, "%Y%m%d-%H%M%S-%f").strftime("%d/%m/%Y %H:%M:%S")
                + " · " + brand.read(v)["name"])
        else:
            version = latest
        rec = brand.read(version) if version else {}
        token += str(version)
        left, right = st.columns([1, 3])
        with right:
            acc = s.accounts[t["uid"]]
            st.caption(f"{acc.get('fb_name') or t['uid']} · ixBrowser #{t['profile']} · Đang hoạt động")
            name = st.text_input("Tên hiển thị", value=rec.get("name", t["current"]), max_chars=100, key="n"+token)
            upload = st.file_uploader("Avatar vuông · tối đa 10 MB", type=["png","jpg","jpeg","webp"], key="a"+token)
            raw = upload.getvalue() if upload else (brand.avatar(t, rec).read_bytes() if rec else None)
        with left:
            if raw and len(raw) <= 10*1024**2:
                try:
                    st.image(raw, width="stretch")
                except Exception:
                    st.warning("Không đọc được ảnh.")
            st.text(name)
        if st.button("Lưu bản nháp" if version == latest else "Khôi phục thành bản nháp",
                     disabled=not raw or not local_server(), icon=":material/save:", key="save"+token):
            try:
                with lock:
                    if brand.target(ws, brand.data.snapshot(brand.data.manager(), False), slug) != t:
                        raise ValueError("Trang đã thay đổi.")
                    saved = brand.save(t, name, raw, latest)
                    brand.audit(t, "Lưu · " + saved.stem)
                if saved != latest:
                    st.rerun()
                st.success("Đã lưu.")
            except (ValueError, KeyError, OSError) as exc:
                st.error(str(exc))
        log = brand.folder(t) / "activity.log"
        if log.exists():
            st.caption("Nhật ký gần đây")
            entries = log.read_text(encoding="utf8").splitlines()
            st.text("\n".join(line[:180] for line in entries[-4:] if " · [" not in line))
    with bulk:
        selected = st.multiselect("Chọn các bản nháp đã lưu", ready, format_func=lambda k:
            targets[k]["current"] + " → " + brand.read(drafts[k][0])["name"], key="batch"+cfg["workspace_id"])
        if st.checkbox("Tất cả bản nháp", key="all"+cfg["workspace_id"]):
            selected = ready
        if selected:
            st.image([str(brand.avatar(targets[k], brand.read(drafts[k][0]))) for k in selected],
                     caption=[brand.read(drafts[k][0])["name"] for k in selected], width=115)
    for tab, keys, prefix in [(edit, [slug] if latest and version == latest and not upload and
                              name == rec.get("name") else [], "one"), (bulk, selected, "many")]:
        with tab:
            if not keys:
                continue
            fields = st.multiselect("Thay đổi trên Facebook", ["avatar", "name"],
                format_func=lambda f: "Avatar" if f == "avatar" else "Tên Trang", key="fields"+prefix)
            if st.button("Xem trước và xác nhận", key="review"+prefix, disabled=not fields or not local_server()):
                confirm(ws, [(targets[k], drafts[k][0]) for k in keys], fields, lock)

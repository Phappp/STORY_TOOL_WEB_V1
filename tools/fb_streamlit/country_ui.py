"""Country editor for the selected local workspace."""
import sqlite3
from html import escape
from pathlib import Path

import streamlit as st

import stories
import studio_data as data
import studio_ui
import workspace_country as country


def flag_html(code):
    src = country.icon(code)
    return f'<img class="country-flag" src="{src}" alt="{code}">' if src else ""


def heading_text(text):
    """Render the leading regional indicators as a flag even on Windows."""
    if len(text) >= 2 and all(127462 <= ord(c) <= 127487 for c in text[:2]):
        code = "".join(chr(ord(c) - 127397) for c in text[:2])
        if code in country.locales():
            return flag_html(code) + " " + escape(text[2:].lstrip())
    return escape(text)


def list_flags(codes):
    css = []
    for code in set(codes):
        if src := country.icon(code):
            css.append(f'main [class*="st-key-country_{code}_"] summary p:first-child::before'
                       f'{{content:"";display:inline-block;vertical-align:middle;width:21px;height:14px;'
                       f'border-radius:3px;margin-right:8px;background:url("{src}") center/cover}}')
    if css:
        st.html("<style>" + "".join(css) + "</style>")


def card(name, code, language, status, count):
    title = country.locales()[code][0] if code else "Chưa chọn quốc gia"
    detail = f"{title} · {language} · {code}" if code else title
    st.html(f'<div class="country-card">{flag_html(code)}'
            f'<div><strong>{escape(name)}</strong><small>{escape(detail)}</small></div>'
            f'<span>{count} Trang</span><b class="{"live" if status else ""}">'
            f'{"Chưa thiết lập" if not code else "Hoạt động" if status else "Tạm dừng"}</b></div>')


def open_settings():
    import ui_redesign as ui
    st.session_state.studio_settings_tab = "Workspace"
    ui._set_nav_from_sidebar("settings")


@st.dialog("Xác nhận cấu hình workspace")
def confirm(ws, name, code, language, active, selected, options, doc):
    old = country.get(ws, doc)
    card(name, code, language, active, len(selected))
    st.html('<div class="country-path">' + escape(str(ws)) + '</div>')
    transfers = {}
    changes = []
    for ident in selected:
        page = options[ident]
        prev = country.owner(doc, page)
        if prev and prev != old:
            transfers[ident] = prev["workspace_id"]
            changes.append(f'<div><strong>{escape(page["name"])}</strong><small>'
                           f'{flag_html(prev["country"])} {escape(prev["name"])}'
                           f' <span>→</span> {flag_html(code)} {escape(name)}</small></div>')
        elif not prev:
            changes.append("<div>+ " + escape(page["name"]) + "</div>")
    removed = set(old.get("pages", {})) - set(selected)
    for ident in sorted(removed):
        changes.append("<div>Gỡ liên kết · " + escape(options.get(ident, {}).get("name", ident)) + "</div>")
    if changes:
        st.html('<section class="country-changes">' + "".join(changes) + '</section>')
    if removed or transfers:
        st.html('<div class="country-warning">Lịch cũ của Trang chuyển hoặc gỡ sẽ bị chặn. '
                'Hãy lập lại lịch cho Trang đó.</div>')
    if not old:
        count = sum(not s.get("_corrupt") and "origin" not in s for s in
                    (stories.load_story(ws, sid) for sid in stories.list_story_ids(ws)))
        adoption = f"Gắn {code} cho {count} story chưa có quốc gia. " if count else ""
        st.caption(adoption + "Quốc gia được cố định sau khi lưu. Để đổi quốc gia, hãy tạo workspace mới.")
    if not active:
        st.caption("Tạm dừng các lượt tự động tiếp theo. Tác vụ đã bắt đầu có thể hoàn tất.")
    if st.button("Xác nhận chuyển Fanpage" if transfers else "Xác nhận lưu", type="primary",
                 disabled=not studio_ui.local_server(), use_container_width=True):
        try:
            if stories.current() != ws:
                raise ValueError("Workspace đang mở đã thay đổi. Hãy tải lại trang.")
            fresh = data.snapshot(data.manager(), posts=False)
            for ident in selected:
                page = options[ident]
                if ident not in old.get("pages", {}) and (
                    not page.get("active") or fresh.pages.get(page["slug"]) != page
                ):
                    raise ValueError("Thông tin Fanpage đã thay đổi. Tải lại danh sách rồi chọn lại.")
            country.configure(ws, name, code, language, active, [options[i] for i in selected],
                              doc["revision"], transfers=transfers)
        except (ValueError, OSError, sqlite3.Error) as exc:
            return st.error(str(exc))
        st.session_state.workspace_notice = "Đã lưu " + name
        st.rerun()


def editor(ws):
    if not ws:
        return
    doc = country.registry()
    cfg = country.get(ws, doc)
    scope = f'{ws}_{doc["revision"]}'
    locales = country.locales()
    pages = studio_ui.read_manager(data.manager()).pages
    options = {}
    for page in pages.values():
        try:
            ident = country.page_key(page)
        except ValueError:
            continue
        if page["active"] or ident in cfg.get("pages", {}):
            if ident not in options or page["active"]:
                options[ident] = page
    for ident in cfg.get("pages", {}):
        if ident not in options:
            # Retain an unavailable Page until explicitly detached.
            if ident.startswith("id:"):
                options[ident] = dict(name=ident, page_id=ident[3:])
            else:
                options[ident] = dict(name=ident, url="https://" + ident[4:])

    def describe(ident):
        page = options[ident]
        old = country.owner(doc, page)
        note = " · " + old["name"] if old and old != cfg else ""
        if not page.get("active"):
            note += " · Ngừng"
        return page["name"] + note

    with st.container(border=True, key="country_editor"):
        header = st.container()
        left, right = st.columns([1.45, 1])
        name = left.text_input("Tên workspace", value=cfg.get("name", ws.name), max_chars=80, key="cn_name_" + scope)
        active = right.radio("Trạng thái", [True, False], index=0 if cfg.get("active", True) else 1,
                             format_func=lambda value: "Hoạt động" if value else "Tạm dừng",
                             key="cn_active_" + scope, horizontal=True)
        left, right = st.columns([1.45, 1])
        codes = sorted(locales, key=lambda c: locales[c][0])
        code = left.selectbox("Quốc gia", codes, index=codes.index(cfg["country"]) if cfg else None,
                              format_func=lambda c: f"{locales[c][0]} · {locales[c][1]} · {c}",
                              disabled=bool(cfg), key="cn_code_" + scope, placeholder="Tìm quốc gia hoặc mã ISO")
        language = right.text_input("Ngôn ngữ mặc định", max_chars=60, disabled=not code,
                                    value=cfg.get("language") or (locales[code][2] if code else ""),
                                    key=f"cn_lang_{scope}_{code}")
        selected = st.multiselect("Fanpage liên kết", list(options), default=list(cfg.get("pages", {})),
                                  format_func=describe, placeholder="Tìm và chọn Fanpage", key="cn_pages_" + scope)
        with header:
            card(name or ws.name, code, language, active, len(selected))
        note, submit = st.columns([2.2, 1], vertical_alignment="center")
        note.caption("Mỗi Trang chỉ thuộc một workspace. Chuyển Trang cần xác nhận." if selected else
                     "Chưa liên kết Trang. Đăng Facebook đang bị khóa.")
        if submit.button("Lưu cấu hình", type="primary", key="cn_save", use_container_width=True,
                         disabled=not (code and name.strip() and language.strip() and studio_ui.local_server())):
            confirm(ws, name.strip(), code, language.strip(), active, selected, options, doc)
    others = [v for v in doc["items"].values() if v != cfg]
    if others:
        with st.expander(f"Workspace khác · {len(others)}"):
            for other in others:
                details, action = st.columns([5, 1], vertical_alignment="center")
                with details:
                    card(other["name"], other["country"], other["language"], other["active"], len(other["pages"]))
                if action.button("Mở", key="cn_switch_" + other["workspace_id"],
                                 disabled=not Path(other["path"]).is_dir(), help=other["path"]):
                    stories.set_current(other["path"])
                    st.rerun()

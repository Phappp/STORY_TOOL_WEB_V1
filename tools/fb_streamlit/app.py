import html
import json
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

# KHÔNG inject truststore: nó đùn TLS sang CryptoAPI — ngả bị Avast chặn (PermissionError \\.\aswMonFltProxy). providers.tls_verify() thế chỗ.

import audio
import db
import fb_import
import formats
import grid
import grid_actions as ga
import images
import paths
import providers as prov
import steps
import stories
import workspace_country as country
import country_ui
import ui_redesign as ui
import studio_data
import studio_ui
from prompts import b2_image_prompt, build_fb_pack, preset_warnings

MIGRATED = paths.migrate_legacy()  # data/ + .env cũ -> home, bản cũ thành data_backup_*
load_dotenv(paths.env_path())

st.set_page_config(page_title="Content Studio · SStoryTool", layout="wide", initial_sidebar_state="expanded")
ui.apply_global_css()

KIND_LABELS = {"openai": "API OpenAI-compatible (OpenRouter, top-tools…)", "codex_cli": "Codex CLI (local)"}
KIND_SHORT  = {"openai": "API", "codex_cli": "Codex CLI"}

# Các bước AI trong pipeline tạo bài — thứ tự hiển thị trong provider panel
_PIPELINE_STEPS = [
    ("input",   "Input"),
    ("caption", "B1 · Caption"),
    ("keyword", "B2 · Ảnh"),
    ("seo",     "B3 · SEO"),
]


# ---------- helpers ----------

def conn():
    c = db.connect()
    moved = prov.migrate_raw_keys(c)
    for name, var in moved:
        st.toast(f"'{name}': key đã chuyển vào .env → biến {var}", icon="🔐")
    return c


def provider_rows(c):
    return {p["id"]: p for p in db.list_providers(c)}


def model_picker(provider, key):
    models = prov.parse_models(provider)
    if models:
        return st.selectbox("Model", models, key=f"{key}_select")
    return st.text_input("Model (provider này chưa có danh sách — tự nhập)", key=f"{key}_input")


def _model_picker_inline(provider, step_key, col):
    """Model picker gọn trong 1 cột của provider panel."""
    models = prov.parse_models(provider)
    with col:
        if models:
            return st.selectbox("Model", models, key=f"gen_model_{step_key}_select",
                                label_visibility="collapsed")
        return st.text_input("Model", key=f"gen_model_{step_key}_input",
                              placeholder="nhập model…", label_visibility="collapsed")


def step_provider_model(rows, step):
    pid = st.session_state.get(f"gen_provider_{step}")
    provider = rows.get(pid) if pid in rows else None
    model = st.session_state.get(f"gen_model_{step}_select") or st.session_state.get(f"gen_model_{step}_input") or ""
    return provider, model


def provider_panel(c):
    """Panel gộp chọn Provider + Model cho cả 4 bước pipeline — render 1 lần ở đầu trang Tạo bài.

    Giữ nguyên các session_state key (gen_provider_{step}, gen_model_{step}_select/input)
    để generation_controls() đọc lại mà không render thêm widget nào.
    """
    rows = provider_rows(c)
    if not rows:
        st.warning("Chưa có provider nào — mở **Cấu hình ▸ Providers** để thêm.")
        return

    provider_ids = list(rows.keys())
    default_id = next((p["id"] for p in rows.values() if p["is_default"]), provider_ids[0])

    def _fmt(pid):
        r = rows[pid]
        return f"{r['name']}  [{KIND_SHORT[r['kind']]}]"

    # Seed session_state lần đầu (tránh widget chưa có giá trị)
    for step_key, _ in _PIPELINE_STEPS:
        k = f"gen_provider_{step_key}"
        if k not in st.session_state or st.session_state[k] not in rows:
            st.session_state[k] = default_id

    sync_all = st.checkbox(
        "Dùng 1 provider cho tất cả bước",
        key="provider_sync_all",
        help="Tick → đổi provider ở bước Input sẽ áp cho cả pipeline. Bỏ tick để chọn riêng từng bước.",
    )

    # Nếu sync_all: gán giá trị bước input cho cả 3 bước còn lại
    if sync_all:
        ref_pid = st.session_state.get("gen_provider_input", default_id)
        for step_key, _ in _PIPELINE_STEPS:
            st.session_state[f"gen_provider_{step_key}"] = ref_pid

    # Header hàng
    hcols = st.columns([1.1, 2.4, 2.4])
    hcols[0].markdown("<div style='font-size:11px;color:#5a7499;font-weight:700'>Bước</div>", unsafe_allow_html=True)
    hcols[1].markdown("<div style='font-size:11px;color:#5a7499;font-weight:700'>Provider</div>", unsafe_allow_html=True)
    hcols[2].markdown("<div style='font-size:11px;color:#5a7499;font-weight:700'>Model</div>", unsafe_allow_html=True)

    for step_key, step_label in _PIPELINE_STEPS:
        row_cols = st.columns([1.1, 2.4, 2.4])
        row_cols[0].markdown(
            f"<div style='font-size:12px;color:#94a3b8;padding-top:8px'>{step_label}</div>",
            unsafe_allow_html=True,
        )
        with row_cols[1]:
            cur_idx = provider_ids.index(st.session_state.get(f"gen_provider_{step_key}", default_id))
            st.selectbox(
                step_label,
                provider_ids,
                index=cur_idx,
                format_func=_fmt,
                key=f"gen_provider_{step_key}",
                label_visibility="collapsed",
                disabled=sync_all and step_key != "input",
            )
        provider = rows[st.session_state[f"gen_provider_{step_key}"]]
        if provider["kind"] == "codex_cli":
            row_cols[2].markdown(
                "<div style='font-size:11px;color:#5a7499;padding-top:8px'>— (Codex CLI)</div>",
                unsafe_allow_html=True,
            )
        else:
            _model_picker_inline(provider, step_key, row_cols[2])




def generation_controls(c):
    """Đọc provider + model từ session_state đã được set bởi provider_panel().

    Không render thêm widget — chỉ trả về (provider_row, model_str) cho bước active_step.
    Nếu provider_panel chưa chạy (trang khác gọi trực tiếp), fallback render selectbox như cũ.
    """
    rows = provider_rows(c)
    if not rows:
        st.warning("Chưa có provider nào — mở Cấu hình ▸ Providers để thêm.")
        return None, ""
    step = st.session_state.get("active_step", "x")
    pid = st.session_state.get(f"gen_provider_{step}")
    if pid and pid in rows:
        # provider_panel đã render — đọc trực tiếp, không render widget nào thêm
        provider = rows[pid]
        model = "" if provider["kind"] == "codex_cli" else (
            st.session_state.get(f"gen_model_{step}_select") or
            st.session_state.get(f"gen_model_{step}_input") or ""
        )
        return provider, model
    # Fallback: provider_panel chưa chạy (gọi từ ngoài page_create)
    default_id = next((p["id"] for p in rows.values() if p["is_default"]), list(rows)[0])
    pid = st.selectbox(
        "Provider",
        list(rows.keys()),
        index=list(rows).index(default_id),
        format_func=lambda i: f"{rows[i]['name']} ({KIND_LABELS[rows[i]['kind']]})",
        key=f"gen_provider_{step}",
    )
    provider = rows[pid]
    model = "" if provider["kind"] == "codex_cli" else model_picker(provider, f"gen_model_{step}")
    return provider, model
    """Ảnh tham chiếu cho B2: ảnh từ B0 (đã lưu local) + URL + upload."""
    refs = [Path(p) for p in st.session_state.get("b0_ref_paths", []) if Path(p).exists()]
    url = (st.session_state.get("img_ref_url") or "").strip()
    if url:
        refs.append(images.download_ref(url))
    up = st.session_state.get("img_ref_file")
    if up is not None:
        refs.append(images.save_ref_upload(up))
    return refs


def require_root() -> Path:
    root = stories.current()
    if root is None:
        st.error("Chưa chọn **workspace** — vào **Cấu hình ▸ Workspace** để chọn folder chứa story trước đã.")
        st.stop()
    return root


def run_inline(sid: str, label: str, fn, root=None):
    """Chạy một bước AI NGAY tại trang Tạo bài sau khi đã giữ chỗ bài đó trong luồng nền.

    Trả None (kèm dòng lỗi) khi bài đang có việc ở luồng nền — hai nơi cùng gọi AI cho một bài
    là tốn tiền hai lần và kết quả đè nhau.
    """
    # P43a: khóa chạy gắn với workspace — chốt root MỘT lần rồi dùng đúng root đó lúc nhả, kẻo
    # đổi workspace giữa chừng thì khóa của workspace cũ nằm lại vĩnh viễn.
    root = root if root is not None else stories.current()
    why = grid.start_inline(sid, root)
    if why:
        st.error(why)
        return None
    try:
        with st.spinner(label):
            return fn()
    finally:
        grid.end_inline(sid, root)


def sync_staged_refs(root: Path, sid: str) -> None:
    """Ảnh B0 đang stage -> copy vào refs/ của story; session chỉ giữ đường dẫn trong story."""
    staged = [Path(p) for p in st.session_state.get("b0_ref_paths", []) if Path(p).is_file()]
    known = {p.resolve() for p in stories.refs_of(root, sid)}
    for src in staged:
        if src.resolve() not in known:
            stories.save_ref(root, sid, src)
    st.session_state["b0_ref_paths"] = [str(p) for p in stories.refs_of(root, sid)]


def attach_single_image(root: Path, sid: str, src, method: str = "stock", source_url: str = "") -> Path:
    """B2 chỉ giữ 1 ảnh: ảnh mới ghi đè image.png trong folder story, ô 'Ảnh của bài' cập nhật ngay."""
    image = steps.save_image(root, sid, src, method=method, source_url=source_url)
    st.session_state["saved_images"] = json.loads(stories.post_view(root, sid)["images"])
    return image


# ---------- page: Tạo bài ----------

def b0_import_block():
    """B0: trích caption + ảnh từ link FB, bắt buộc preview rồi mới đưa vào bài."""
    col_url, col_btn = st.columns([2, 1], vertical_alignment="bottom")
    with col_url:
        fb_url = st.text_input("Link bài viết / reel Facebook", key="fb_import_url", placeholder="https://www.facebook.com/reel/…")
    with col_btn:
        do_extract = st.button("Trích link", help="Xem trước nội dung, chưa ghi vào story.")

    if do_extract:
        try:
            with st.spinner("Đang trích từ link FB…"):
                data = fb_import.extract(fb_url)
            for img in data["images"]:
                try:
                    img["local"] = str(images.download_ref(img["url"]))
                except Exception as exc:
                    img["local"] = ""
                    data["note"] = (data["note"] + f" · không lưu được ảnh: {exc}")[:300]
            st.session_state["fb_import"] = data
            st.session_state["fb_import_caption"] = data["caption"]
        except Exception as exc:
            st.session_state.pop("fb_import", None)
            st.error(f"Trích lỗi: {exc}\n\nGroup bài này có thể cần đăng nhập (riêng tư / trong group).")

    data = st.session_state.get("fb_import")
    if not data:
        return
    meta = f"Nguồn: {data['method']}"
    if data.get("stats"):
        meta += f" · {data['stats']}"
    if data.get("note"):
        meta += f" · ⚠ {data['note']}"
    st.caption(meta)

    prev_text, prev_imgs = st.columns([3, 2])
    with prev_text:
        st.text_area("Caption trích được (đã bỏ link — sửa tay được)", key="fb_import_caption", height=180)
    with prev_imgs:
        if data["images"]:
            for img in data["images"][:4]:
                try:
                    st.image(img["local"] or img["thumb"], caption=img["alt"] or None)
                except Exception:
                    st.caption(f"Không xem được ảnh: {(img['url'] or '')[:80]}")
            st.caption("Bài công khai chỉ expose 1 ảnh (ảnh bìa). Các ảnh còn lại: bấm 'upload ảnh gốc' ở B2.")
        else:
            st.info("Link không cho ảnh nào — bạn vẫn upload ảnh gốc ở B2.")
    use_col = st.container()
    with use_col:
        if st.button("Dùng caption và ảnh tham chiếu", help="Caption vào ô Input để B1 viết lại; ảnh chỉ đặt làm reference cho B2 — không gộp vào ảnh của bài"):
            cap_txt = (st.session_state.get("fb_import_caption") or "").strip()
            st.session_state["details_field"] = cap_txt
            refs = [img["local"] for img in data["images"] if img.get("local")]
            st.session_state["b0_ref_paths"] = list(dict.fromkeys(st.session_state.get("b0_ref_paths", []) + refs))
            leftover = [img["url"] for img in data["images"] if not img.get("local")]
            if leftover and not (st.session_state.get("img_ref_url") or "").strip():
                st.session_state["img_ref_url"] = leftover[0]
            saved = f"{len(st.session_state['b0_ref_paths'])} ảnh tham chiếu (đã lưu ở {paths.DATA}\\{paths.REFS})"
            if leftover:
                saved += " · ảnh không tải được đã điền vào ô URL ảnh gốc"
            st.success(f"Đã đưa caption vào Input + {saved} — xem mục B2.")


NEW_STORY = "— Story mới —"


def story_option(sid: str, topic: str) -> str:
    return f"{sid} · {(topic or '(chưa đặt chủ đề)')[:50]}"


def story_option_of(raw, options) -> str | None:
    """Grid gửi id thô, nút trong trang gửi cả nhãn — cả hai phải chọn được bài."""
    if raw in options:
        return raw
    return next((o for o in options if str(o).split(" · ")[0] == str(raw)), None)


def page_create(c):
    # Manual generation may create a story too. Let it finish writing before handing it off.
    created = []
    try:
        _create_form(c, created)
    finally:
        for root, sid in created:
            grid.UTILITIES.enroll(root, [sid])


def _create_form(c, created):
    root = stories.current()
    cfg = country.get(root)
    if st.session_state.get("editor_workspace") != str(root):
        for field in ("loaded_story", "story_selector", "details_field", "caption_draft", "seo_draft",
                      "image_results", "saved_images", "keywords_text", "b0_ref_paths", "ai_hint_field",
                      "sst_generated_input", "img_ref_url", "img_ref_file"):
            st.session_state.pop(field, None)
        st.session_state["editor_workspace"] = str(root)
    presets = db.list_presets(c)
    save, run = ui.heading("CREATE STORY", "Tạo story",
                           "Story mới tự chạy B0–B5 khi lưu.", actions=2)
    save_input = save.button("Lưu input", disabled=not presets or not root, use_container_width=True)
    run_all = run.button("Chạy pipeline", type="primary", disabled=not presets or not root, use_container_width=True,
                         help="Chạy B1 rồi B2 và B3 song song. Bỏ qua các bước đã xong.")
    if root is None:
        st.warning(
            "Chưa chọn **workspace** (folder chứa story_001, story_002, …) — vào **Cấu hình ▸ Workspace** "
            "để chọn hoặc tạo. Xem được bài cũ nhưng chưa lưu bước nào được."
        )
    elif not cfg:
        moved = stories.migrate_posts(root, db.list_posts(c), (paths.images_dir(),))
        if moved:
            st.toast(f"Đã chuyển {len(moved)} bài cũ sang story folder: " + ", ".join(f"#{pid}→{sid}" for pid, sid in moved), icon="📁")

    if cfg and not cfg["active"]:
        return st.warning("Workspace đang tạm dừng. Mở Cấu hình → Workspace để tiếp tục.")
    story_ids = stories.list_story_ids(root) if root else []
    if cfg:
        story_ids = [sid for sid in story_ids if country.matches(cfg, stories.load_story(root, sid))]
    options = [NEW_STORY] + [story_option(sid, stories.load_story(root, sid).get("topic") or "") for sid in story_ids]
    pending = story_option_of(st.session_state.pop("select_story", None), options)
    if pending:  # story vừa được tạo ở hành động trước / mở từ Grid -> chọn nó (set TRƯỚC khi widget sinh ra)
        st.session_state["story_selector"] = pending

    brief, workflow = st.columns([1, 1.35])
    with brief.container(border=True):
        ui.settings_card("Story brief", "Thông tin đầu vào của story")
        st.selectbox("Story đang làm", options, key="story_selector")
        input_slot = st.container()
        preset_slot = st.container()
    sel = st.session_state["story_selector"]
    story_id = None if sel == NEW_STORY else str(sel).split(" · ")[0]
    if story_id not in story_ids:
        story_id = None
    if story_id and brief.button("Lập lịch Facebook", use_container_width=True,
                                 help="Dùng caption và media đã lưu của story này."):
        st.session_state["studio_story"] = story_id
        st.session_state["pending_nav"] = "calendar"
        st.rerun()

    if "loaded_story" not in st.session_state or st.session_state["loaded_story"] != story_id:
        st.session_state["loaded_story"] = story_id
        post = stories.post_view(root, story_id) if (root and story_id) else None
        st.session_state["details_field"] = post["details"] if post else ""
        st.session_state["caption_draft"] = post["caption"] if post else ""
        st.session_state["seo_draft"] = post["seo_text"] if post else ""
        st.session_state["image_results"] = []
        st.session_state["saved_images"] = json.loads(post["images"]) if post else []
        st.session_state["keywords_text"] = ", ".join(json.loads(post["keywords"])) if post and post["keywords"] != "[]" else ""
        st.session_state["b0_ref_paths"] = [str(p) for p in stories.refs_of(root, story_id)] if (root and story_id) else []

    if not presets:
        with brief:
            st.info("Tạo preset trong Cấu hình để bắt đầu nhập nội dung.")
            ui.nav_button(brief, "Mở Cấu hình", "settings", "sst-preset-link", True)
        with workflow.container(border=True):
            ui.settings_card("Pipeline workflow", "Chưa chọn preset")
            for step, name in (("B1", "Caption"), ("B2", "Ảnh"), ("B3", "Bài SEO"), ("B4", "Video")):
                st.markdown(f"<div class='sst-list-row'><strong>{step} · {name}</strong>"
                            "<span class='sst-badge neutral'>Chưa sẵn sàng</span></div>", unsafe_allow_html=True)
        return

    preset_map = {p["id"]: p for p in presets}

    def save_ws_preset() -> None:
        """on_change: đổi preset là đổi cho CẢ workspace (ghi prefs), không còn 'gán riêng một bài'."""
        if root:
            chosen = int(str(st.session_state[grid.PRESET_KEY]))  # giá trị MỚI — biến ở ngoài là giá trị trước khi bấm
            note = ga.set_pref_preset(root, chosen)
            st.session_state["grid_pref_note"] = note or (
                f"Preset chung: {preset_map[chosen]['name']} — MỌI bài trong workspace này chạy theo bộ đó.")

    # Preset LÀ CỦA WORKSPACE: ô này và ô "Preset chung" ở đầu Grid cùng ghi một prefs key, bài nào
    # cũng chạy theo đó. preset_id trong story.json chỉ còn là dấu vết, dùng khi workspace chưa chọn.
    shared = ga.pref_preset(root) if root else None
    if shared not in preset_map:
        shared = None
    own = stories.load_story(root, story_id).get("preset_id") if (root and story_id) else None
    seed = str(shared) if shared is not None else (
        str(own) if own in preset_map else str(next(iter(preset_map))))
    st.session_state[grid.PRESET_KEY] = seed  # prefs/story.json là sự thật: seed TRƯỚC khi widget sinh ra
    with preset_slot:
        preset_id = int(st.selectbox(
            "Preset chung (cả workspace)",
            [str(i) for i in preset_map],
            format_func=lambda s: preset_map[int(s)]["name"],
            key=grid.PRESET_KEY,
            on_change=save_ws_preset,
            help="Bộ prompt dùng cho MỌI bài trong workspace này — chọn ở đây hay ở đầu Grid là một, "
                 f"lưu trong `{ga.PREFS_FILE}` của workspace và không sửa story.json của từng bài. "
                 "Bài nào ghi preset_id riêng cũng bị preset chung đè lên; bỏ chọn ở đầu Grid "
                 "(“— Chưa chọn —”) thì mỗi bài mới theo preset_id của nó.",
        ))
        preset = preset_map[preset_id]
        note = st.session_state.pop("grid_pref_note", None)
        if note:
            st.caption(note)
        if shared is None:
            st.caption("Chọn preset mới để áp dụng cho cả workspace.")

    with brief.expander("B0 · Nhập từ Facebook"):
        b0_import_block()
    with brief.container(border=True):
        ui.settings_card("Provider & model", "Chọn bộ AI cho từng bước")
        provider_panel(c)
    if "sst_generated_input" in st.session_state:
        st.session_state["details_field"] = st.session_state.pop("sst_generated_input")
    with input_slot:
        st.session_state["active_step"] = "input"
        provider_in, model_in = generation_controls(c)
        input_text = st.text_area("Nội dung gốc", key="details_field", height=160,
                                  placeholder="Dán caption hoặc nội dung để viết lại…")
        with st.expander("Tạo nội dung bằng AI"):
            ai_hint = st.text_input("Gợi ý cho AI", key="ai_hint_field")
            ai_gen = st.button("AI tạo input", use_container_width=True)

    if ai_gen:
        if not ai_hint.strip():
            st.error("Nhập gợi ý ngắn trước để AI viết input.")
        elif not (preset["input_prompt"] or "").strip():
            st.error("Preset chưa có prompt 'input' (Cấu hình ▸ Presets).")
        elif provider_in is None:
            st.error("Chọn provider trước.")
        else:
            with st.spinner("AI đang viết input…"):
                try:
                    locale = f'Quốc gia mục tiêu {cfg["country"]}. Viết bằng {cfg["language"]}.\n' if cfg else ""
                    text = prov.chat(provider_in, model_in, locale + preset["input_prompt"] + "\n\n---\nChủ đề: " + ai_hint)
                    st.session_state["sst_generated_input"] = text
                    st.rerun()
                except prov.ProviderError as exc:
                    st.error(str(exc))
        st.stop()

    def ensure_story():
        """Story hiện tại phải tồn tại trước khi ghi bất kỳ bước nào; tạo mới nếu đang ở '— Story mới —'."""
        nonlocal story_id
        if not input_text.strip():
            st.error("Nhập nội dung trước.")
            st.stop()
        wroot = require_root()
        new_story = not story_id
        if not story_id:
            story_id = stories.create_story(wroot, topic=input_text.strip().splitlines()[0][:60], preset_id=preset_id, input_text=input_text)["id"]
        else:
            stories.save_input(wroot, story_id, input_text)  # preset chung KHÔNG ghi lại vào story.json
        sync_staged_refs(wroot, story_id)
        if new_story:
            created.append((wroot, story_id))
        st.session_state["select_story"] = story_option(story_id, stories.post_view(wroot, story_id)["topic"])
        return stories.post_view(wroot, story_id)

    if save_input:
        ensure_story()
        st.toast(f"Đã lưu input của {story_id}")
        st.rerun()

    if run_all:
        post = ensure_story()
        wroot = require_root()
        sid = story_id
        rows = provider_rows(c)
        providers = {
            "b1": step_provider_model(rows, "caption"),
            "b2": step_provider_model(rows, "keyword"),
            "b3": step_provider_model(rows, "seo"),
        }
        ref_log = []
        try:
            ref_paths = collect_refs()
        except Exception as exc:
            ref_paths = []
            ref_log.append(f"Ảnh gốc LỖI: {exc}")

        res = run_inline(sid, "⚡ B1 · caption → (B2 ảnh ∥ B3 SEO) đang chạy…",
                         lambda: steps.run_pipeline(wroot, sid, preset, post, ref_paths, providers,
                                                    caption=st.session_state.get("caption_draft"), extra_lines=ref_log))
        if res is None:
            st.stop()

        if res.cap is not None:
            st.session_state["caption_draft"] = res.cap
        if res.keywords:
            st.session_state["keywords_text"] = ", ".join(res.keywords)
        if res.seo:
            st.session_state["seo_draft"] = res.seo
        if res.image is not None:
            st.session_state["saved_images"] = json.loads(stories.post_view(wroot, sid)["images"])
        for line in res.lines:
            (st.error if "LỖI" in line else st.success)(line)
        st.stop()

    with workflow.container(border=True):
        ui.settings_card("B1 · Caption", "Viết lại nội dung theo preset")
        st.session_state["active_step"] = "caption"
        provider, model = generation_controls(c)
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Tạo caption"):
                if provider is None:
                    st.error("Chọn provider trước.")
                elif not (preset["caption_prompt"] or "").strip():
                    st.error("Preset chưa có prompt caption.")
                else:
                    post = ensure_story()
                    wroot = require_root()
                    got = run_inline(story_id, "Đang tạo caption…",
                                     lambda: steps.run_b1(wroot, story_id, preset, provider, model, post))
                    if got is not None:  # None = bài đang có việc ở luồng nền, run_inline đã in lý do
                        text, log = got
                        if text is not None:
                            st.session_state["caption_draft"] = text
                            st.success(f"Đã lưu caption vào {story_id}/caption.txt.")
                        else:
                            st.error(log)
        caption = st.text_area("Caption (bạn có thể sửa tay)", key="caption_draft", height=160, label_visibility="collapsed")
        if c2.button("Lưu caption"):
            if not story_id:
                ensure_story()
            stories.save_step_text(require_root(), story_id, "b1", caption, provider=provider["name"] if provider else None, model=model or None)
            st.success(f"Đã lưu caption vào {story_id}/caption.txt.")

    with workflow.container(border=True):
        ui.settings_card("B2 · Ảnh", "Tạo hoặc chọn ảnh mới sẽ ghi đè ảnh hiện tại")
        st.session_state["active_step"] = "keyword"
        provider_kw, model_kw = generation_controls(c)
        b2_mode = st.radio("Cách lấy ảnh", ["Tạo ảnh", "Tìm kiếm"], horizontal=True, key="b2_mode")
        cap_now = (st.session_state.get("caption_draft") or "").strip()
        current_post = stories.post_view(root, story_id) if (root and story_id) else None

        if b2_mode == "Tạo ảnh":
            if not (preset["image_prompt"] or "").strip():
                st.warning("Preset chưa có 'Prompt tạo ảnh' — thêm ở Cấu hình ▸ Presets (dùng token <CAPTION MỚI TẠO>).")
            if not cap_now:
                st.info("Chưa có caption B1 — prompt tạo ảnh được ghép từ caption mới tạo.")
            final_prompt = b2_image_prompt(preset, current_post, cap_now)
            st.markdown("**Prompt gửi bộ tạo ảnh** (từ preset, đã thay `<CAPTION MỚI TẠO>`):")
            st.code(final_prompt, language=None, wrap_lines=True)
            ref_url = st.text_input("URL ảnh gốc (tùy chọn — Codex biến đổi theo prompt)", key="img_ref_url")
            ref_file = st.file_uploader("…hoặc upload ảnh gốc (tùy chọn)", type=["png", "jpg", "jpeg", "webp"], key="img_ref_file")

            b0_refs = [p for p in st.session_state.get("b0_ref_paths", []) if Path(p).exists()]
            if b0_refs:
                st.markdown("**Ảnh tham chiếu từ B0** — gửi kèm prompt khi tạo ảnh, chưa phải ảnh của bài")
                rc = st.columns(len(b0_refs) + 1)
                for i, p in enumerate(b0_refs):
                    with rc[i]:
                        try:
                            st.image(p, caption=Path(p).name)
                        except Exception:
                            st.caption(Path(p).name)
                with rc[-1]:
                    st.write("")
                    if st.button("Bỏ tham chiếu B0"):
                        st.session_state["b0_ref_paths"] = []
                        st.rerun()

            if st.button("🎨 Tạo ảnh bằng provider vừa chọn"):
                if not cap_now:
                    st.error("Tạo caption ở B1 trước đã — prompt ảnh cần caption mới tạo.")
                elif provider_kw is None:
                    st.error("Chưa chọn provider cho B2 — chọn ở 'Provider/Model' phía trên "
                             "(muốn Codex vẽ ảnh thì thêm bộ codex_cli vào danh sách, không có chuyện tool tự đi tìm bộ khác).")
                else:
                    post = ensure_story()
                    wroot = require_root()
                    try:
                        refs = collect_refs()
                    except Exception as exc:
                        refs = []
                        st.warning(f"Không dùng được ảnh gốc: {exc}")
                    got = run_inline(story_id, f"Đang tạo ảnh bằng '{provider_kw['name']}' "
                                               "(đường Codex CLI có thể mất vài phút)…",
                                     lambda: steps.generate_image(wroot, story_id, final_prompt, refs,
                                                                  provider_kw, model_kw))
                    if got is not None:  # None = bài đang có việc ở luồng nền, run_inline đã in lý do
                        image, err = got
                        if err is not None:
                            st.error(err)  # state + nguyên nhân thật đã nằm trong story.json (steps lo)
                        elif image is None:
                            st.info("Chưa thử — preset cần có 'Prompt tạo ảnh' và caption để ghép prompt.")
                        else:
                            st.session_state["saved_images"] = json.loads(stories.post_view(wroot, story_id)["images"])
                            st.success(f"Đã tạo ảnh mới, ghi đè ảnh cũ: {image}")
        else:
            if st.button("AI tạo từ khóa ảnh"):
                if provider_kw is None:
                    st.error("Chọn provider trước.")
                elif not (preset["keyword_prompt"] or "").strip():
                    st.error("Preset chưa có prompt từ khóa ảnh.")
                else:
                    post = stories.post_view(root, story_id) if (root and story_id) else ensure_story()
                    wroot = require_root()
                    got = run_inline(story_id, "Đang tạo từ khóa…",
                                     lambda: steps.keywords_for_image(wroot, story_id, preset, post, provider_kw, model_kw,
                                                                      st.session_state.get("caption_draft") or None))
                    if got is not None:  # None = bài đang có việc ở luồng nền, run_inline đã in lý do
                        kws, kw_err = got
                        if kw_err:
                            st.error(kw_err)
                        else:
                            st.session_state["keywords_text"] = ", ".join(kws)
            keywords_text = st.text_input("Từ khóa (cách nhau bởi dấu phẩy — sửa tay được)", key="keywords_text")
            kw_list = [k.strip() for k in keywords_text.split(",") if k.strip()]
            chosen_kw = None
            if kw_list:
                chosen_kw = st.selectbox("Tìm ảnh bằng từ khóa nào", kw_list)
                if st.button("Tìm ảnh"):
                    try:
                        st.session_state["image_results"] = images.search_images(chosen_kw)
                    except Exception as exc:
                        st.error(f"Tìm ảnh lỗi: {exc}")
            results = st.session_state.get("image_results", [])
            if results:
                cols = st.columns(4)
                for idx, img in enumerate(results):
                    with cols[idx % 4]:
                        try:
                            st.image(img["thumb"], caption=img["alt"][:40] or None)
                        except Exception:
                            st.caption(img["alt"][:40] or img["url"])
                pick_idx = st.radio(
                    "Chọn 1 ảnh (ghi đè ảnh hiện tại của bài)",
                    list(range(len(results))),
                    format_func=lambda i: f"#{i + 1} · {(results[i]['alt'] or '')[:40]}",
                    key=f"img_pick_{chosen_kw}",
                    horizontal=True,
                )
                if st.button("Đặt ảnh này làm ảnh bài viết"):
                    entry = dict(results[pick_idx])
                    if not story_id:
                        ensure_story()
                    image = attach_single_image(require_root(), story_id, entry["url"], method=entry.get("source") or "stock", source_url=entry["url"])
                    st.success(f"Đã đặt ảnh #{pick_idx + 1} làm ảnh của {story_id} (ghi đè ảnh cũ): {image}")

        saved = st.session_state.get("saved_images", [])
        if saved:
            st.markdown("**Ảnh của bài** (1 ảnh — tạo/đặt mới sẽ ghi đè)")
            gcols = st.columns(4)
            for idx, img in enumerate(saved):
                with gcols[idx % 4]:
                    try:
                        st.image(img["thumb"] or img["url"], caption=img.get("alt") or img["source"])
                    except Exception:
                        st.caption(img["url"])
            st.caption("Nguồn: " + ", ".join(img["url"] for img in saved))

    with workflow.container(border=True):
        ui.settings_card("B3 · Bài SEO", "Viết, chỉnh sửa và định dạng bài")
        st.session_state["active_step"] = "seo"
        provider_seo, model_seo = generation_controls(c)
        s1, s2 = st.columns(2)
        with s1:
            if st.button("Viết bài SEO"):
                if provider_seo is None:
                    st.error("Chọn provider trước.")
                elif not (preset["seo_prompt"] or "").strip():
                    st.error("Preset chưa có prompt SEO.")
                else:
                    post = stories.post_view(root, story_id) if (root and story_id) else ensure_story()
                    wroot = require_root()
                    got = run_inline(story_id, "Đang viết bài SEO…",
                                     lambda: steps.run_b3(wroot, story_id, preset, provider_seo, model_seo, post,
                                                          st.session_state.get("caption_draft") or None))
                    if got is not None:  # None = bài đang có việc ở luồng nền, run_inline đã in lý do
                        seo_log, seo_text = got
                        if seo_text is not None:
                            st.session_state["seo_draft"] = seo_text
                            st.success(f"Đã lưu bài SEO vào {story_id}/seo.md.")
                        else:
                            st.error(seo_log)
        seo = st.text_area("Bài SEO (sửa tay thoải mái)", key="seo_draft", height=260, label_visibility="collapsed")
        if s2.button("Lưu bài SEO"):
            if not story_id:
                ensure_story()
            stories.save_step_text(require_root(), story_id, "b3", seo, provider=provider_seo["name"] if provider_seo else None, model=model_seo or None)
            st.success(f"Đã lưu bài SEO vào {story_id}/seo.md.")

        st.subheader("Định dạng bài SEO để copy")
        if seo.strip():
            fmt = st.radio(
                "Chọn định dạng",
                ["Markdown (blog/SEO)", "Unicode đậm (dán Facebook)", "Text thường"],
                horizontal=True,
                key="b3_format",
            )
            variant = formats.render(seo, fmt)
            if fmt.startswith("Markdown"):
                with st.container(border=True):
                    st.caption("Bản render — bôi đen toàn bộ khung rồi Ctrl+C; dán vào trình soạn thảo blog sẽ giữ đậm/đề mục/cỡ chữ.")
                    st.markdown(variant)
            else:
                if fmt.startswith("Unicode"):
                    st.caption("Đề mục → IN HOA + vạch ━; cụm **đậm** chỉ thành chữ đậm Unicode khi toàn bộ là ASCII, ngược lại IN HOA (Unicode không có chữ đậm cho tiếng Việt có dấu).")
                st.code(variant, language=None)
        else:
            st.caption("Chưa có bài SEO để định dạng.")

    with brief.container(border=True):
        ui.settings_card("Xuất bản Facebook", "Đóng gói nội dung đã lưu")
        if root and story_id:
            post = stories.post_view(root, story_id)
            chosen_fmt = st.session_state.get("b3_format", "Markdown (blog/SEO)")
            pack = build_fb_pack(post, chosen_fmt)
            if pack.strip():
                st.caption(f"Định dạng đang dùng: {chosen_fmt} (đổi ở mục B3)")
                st.code(pack)
                e1, e2, e3 = st.columns(3)
                e3.download_button("Tải file .txt", pack, file_name=f"fb-{story_id}.txt", mime="text/plain")
                if e1.button("Đánh dấu đã đăng"):
                    stories.update_story(root, story_id, status="posted")
                    st.success(f"{story_id}: status = posted.")
                if e2.button("Xóa story (dời vào .trash)"):
                    dest = stories.archive_story(root, story_id)
                    st.session_state["loaded_story"] = None
                    st.session_state["select_story"] = NEW_STORY
                    st.info(f"Đã dời folder vào {dest} — kéo ngược lại ra ngoài .trash là khôi phục.")
            else:
                st.caption("Chưa có caption/SEO/ảnh để xuất.")
    with workflow.container(border=True):
        ui.settings_card("B4 · Video", "Ghép ảnh và âm thanh trong Stories")
        ui.nav_button(st, "Mở Stories", "stories", "sst-create-grid")


# ---------- page: Presets ----------

def preset_fields(p=None):
    def field(label, key, hint):
        return st.text_area(label, value=p[key] if p is not None else "", height=110,
                            placeholder=hint)
    caption = field("Caption", "caption_prompt", "<CAPTION CŨ> hoặc <DỮ LIỆU>")
    image = field("Ảnh", "image_prompt", "<CAPTION MỚI TẠO>")
    seo = field("SEO", "seo_prompt", "<CAPTION MỚI TẠO> hoặc <DỮ LIỆU>")
    return caption, image, seo


def show_prompt_check(values, saved=False):
    issues = preset_warnings(*values)
    if issues:
        st.warning(("Đã lưu. " if saved else "") + " · ".join(issues))
    else:
        st.success("Đã lưu." if saved else "Không thiếu biến trong các prompt đã nhập.")


def page_presets(c):
    presets = db.list_presets(c)
    if "saved_prompts" in st.session_state:
        show_prompt_check(st.session_state.pop("saved_prompts"), saved=True)
    catalog, preview = st.columns([1.65, 1])
    root = stories.current()
    active_id = ga.pref_preset(root) if root else None
    with catalog.container(key="preset-list", border=True):
        adding = ui.catalog_header("Presets theo chủ đề", "Bộ prompt dùng cho cả workspace", "Preset mới", "preset")
        ui.catalog_rows([(p["name"], p["description"] or "Caption · Ảnh · SEO",
                          "Đang dùng" if p["id"] == active_id else "Chưa dùng",
                          "done" if p["id"] == active_id else "neutral") for p in presets])
    with preview.container(key="prompt-preview", border=True):
        ui.settings_card("Xem trước", "Caption gốc")
        prompt_slot = st.container()
        if not presets:
            st.caption("Thêm preset để xem prompt caption.")
    if adding:
        with st.form("preset_form"):
            name = st.text_input("Tên preset *")
            description = st.text_input("Mô tả ngắn")
            values = preset_fields()
            save, check = st.columns(2)
            if check.form_submit_button("Kiểm tra biến"):
                show_prompt_check(values)
            if save.form_submit_button("Tạo preset", type="primary"):
                if not name.strip():
                    st.error("Nhập tên preset.")
                else:
                    caption, image, seo = values
                    db.save_preset(c, None, name.strip(), description, caption, image, "", seo, "", None)
                    st.session_state["saved_prompts"] = values
                    st.session_state["show_preset_form"] = False
                    st.rerun()

    if presets:
        with prompt_slot:
            pmap = {p["id"]: p for p in presets}
            edit_id = st.selectbox(
                "Chọn preset",
                list(pmap.keys()),
                index=list(pmap).index(active_id) if active_id in pmap else 0,
                format_func=lambda i: pmap[i]["name"],
                key="preset_edit_select",
            )
            p = pmap[edit_id]
            st.text((p["caption_prompt"] or "Chưa có prompt caption.")[:350])
        with st.expander("Chỉnh sửa preset"), st.form(f"preset_edit_{edit_id}", border=False):
            e_name = st.text_input("Tên *", value=p["name"])
            e_desc = st.text_input("Mô tả ngắn", value=p["description"])
            values = preset_fields(p)
            save, check, delete = st.columns(3)
            if check.form_submit_button("Kiểm tra biến"):
                show_prompt_check(values)
            if save.form_submit_button("Lưu thay đổi", type="primary"):
                if not e_name.strip():
                    st.error("Nhập tên preset.")
                else:
                    caption, image, seo = values
                    db.save_preset(c, edit_id, e_name.strip(), e_desc, caption, image,
                                   p["keyword_prompt"], seo, p["input_prompt"], p["provider_id"])
                    st.session_state["saved_prompts"] = values
                    st.rerun()
            del_ = delete.form_submit_button("Xóa preset")
        if del_:
            db.delete_preset(c, edit_id)
            st.rerun()


# ---------- page: Providers ----------

def page_providers(c):
    rows = db.list_providers(c)
    catalog, safety = st.columns([1.65, 1])
    with catalog.container(key="provider-list", border=True):
        adding = ui.catalog_header("Providers", "Kết nối và model AI", "Thêm provider", "provider")
        ui.catalog_rows([
            (r["name"], KIND_SHORT.get(r["kind"], r["kind"])
             + (f" · {len(models)} model" if (models := prov.parse_models(r)) else ""),
             "Mặc định" if r["is_default"] else "Đã thêm", "done" if r["is_default"] else "neutral")
            for r in rows
        ])
    with safety.container(key="provider-safety", border=True):
        ui.settings_card("Kết nối", "Kiểm tra provider")
        controls = st.container()
        if not rows:
            st.caption("Chỉ nhập tên biến môi trường. Lưu giá trị API key trong file .env.")
    # P45b: trả lời ngay câu "đang dùng được bao nhiêu tài khoản Codex" — đếm theo NHÀ (home), không
    # theo tên bộ: nhiều bộ cùng một home là MỘT tài khoản, đăng nhập bộ này sẽ đè bộ kia.
    _codex_rows = [r for r in rows if r["kind"] == "codex_cli"]
    if len(_codex_rows) > 1:
        _accts = prov.codex_accounts(rows)
        with st.expander(f"Tài khoản Codex · {len(_accts)} hồ sơ / {len(_codex_rows)} bộ",
                         expanded=False):
            for _a in _accts:
                _ident = prov.codex_identity(_a["home"])
                _who = (f" — {_ident.get('email') or '?'}"
                        + (f" ({_ident.get('plan')})" if _ident.get("plan") else "")) if _ident else " — chưa đăng nhập"
                _shared = "" if len(_a["providers"]) == 1 else \
                    f" · {len(_a['providers'])} provider dùng chung tài khoản"
                st.markdown(f"- **{', '.join(_a['providers'])}** · `{_a['home']}`{_who}{_shared}")
    if adding:
        with st.form("provider_form", clear_on_submit=True):
            name = st.text_input("Tên *", placeholder="OpenRouter")
            kind = st.selectbox("Loại", list(KIND_LABELS.keys()), format_func=lambda k: KIND_LABELS[k])
            base_url = st.text_input("Base URL (chỉ loại OpenAI-compatible)", placeholder="https://openrouter.ai/api/v1")
            key_env = st.text_input("Biến API key", placeholder="OPENROUTER_API_KEY", help="Nhập tên biến. Lưu khóa thật trong .env.")
            models = st.text_input("Model", placeholder="model-1, model-2", help="Phân cách bằng dấu phẩy.")
            if st.form_submit_button("Lưu provider", type="primary"):
                if not name.strip():
                    st.error("Tên provider không được để trống.")
                else:
                    try:
                        db.add_provider(c, name.strip(), kind, base_url.strip(), key_env.strip(), models)
                        st.success(f"Đã thêm '{name}'.")
                        # P45b: bộ Codex mới PHẢI có nhà riêng ngay từ lúc tạo. Nếu để trống, nó rơi về
                        # home mặc định (~/.codex) — đăng nhập bộ mới là ghi đè tài khoản của bộ đang dùng.
                        if kind == "codex_cli":
                            try:
                                made = prov.codex_ensure_home(name.strip())
                                st.info(f"Hồ sơ Codex: `{made['home']}`")
                            except prov.ProviderError as exc:
                                st.warning(f"Không thể tạo hồ sơ: {exc}")
                    except db.sqlite3.IntegrityError:
                        st.error("Tên provider đã tồn tại.")

    if rows:

        rmap = {r["id"]: r for r in rows}
        opts = list(rmap.keys())

        def _safe(row, key, default=""):
            try:
                return row[key] if row[key] is not None else default
            except (KeyError, IndexError, TypeError):
                return default

        # Nếu session_state còn giữ id vừa bị xóa, _fmt phải trả đúng MỘT label có trong options
        # (label của bộ đầu) — Streamlit crash ở options.index() nếu trả label lạ.
        def _fmt(i):
            rec = rmap.get(i)
            if rec is None:
                first = rmap[opts[0]]
                rec = first
            return f"{_safe(rec, 'name')} ({KIND_SHORT.get(_safe(rec, 'kind'), '?')})"

        _sel_key = "provider_manage"
        # Dọn session_state trước khi build: nếu giá trị cũ không còn trong DB, ép về bộ đầu
        if _sel_key in st.session_state and st.session_state[_sel_key] not in opts:
            st.session_state[_sel_key] = opts[0]

        rid = controls.selectbox("Chọn provider", opts, format_func=_fmt, key=_sel_key)
        r = rmap[rid]
        if r["kind"] != "codex_cli":
            controls.caption("API key · " + (r["key_env"] or "Chưa cấu hình"))

        # --- Form chỉnh sửa provider đã có (kể từ P30a) ---
        # Form có form_submit_button nên value= trong st.text_input bị reset về default mỗi lượt.
        # Dùng st.session_state để seed giá trị LẦN ĐẦU theo rid, các lượt sau giữ nguyên.
        _pk = f"pedit_{rid}"
        if _pk not in st.session_state:
            st.session_state[_pk] = {"name": r["name"], "kind": r["kind"],
                                     "base_url": r["base_url"] or "", "key_env": r["key_env"] or "",
                                     "models": r["models"] or ""}
        _pv = st.session_state[_pk]
        with st.expander("Chỉnh sửa provider"), st.form(f"provider_edit_{rid}", border=False):
            e_name = st.text_input("Tên *", key=f"{_pk}_name", value=_pv["name"])
            e_kind = st.selectbox("Loại", list(KIND_LABELS.keys()),
                                  index=list(KIND_LABELS.keys()).index(_pv["kind"]),
                                  key=f"{_pk}_kind",
                                  format_func=lambda k: KIND_LABELS[k])
            e_base_url = st.text_input("Base URL (chỉ loại OpenAI-compatible)",
                                       key=f"{_pk}_base", value=_pv["base_url"])
            e_key_env = st.text_input("Biến API key", key=f"{_pk}_key", value=_pv["key_env"],
                                      help="Nhập tên biến. Lưu khóa thật trong .env.")
            e_models = st.text_input("Model", key=f"{_pk}_models", value=_pv["models"],
                                     help="Phân cách bằng dấu phẩy.")
            s1, s2, s3 = st.columns(3)
            if s1.form_submit_button("Lưu thay đổi", type="primary"):
                if not e_name.strip():
                    st.error("Tên provider không được để trống.")
                else:
                    try:
                        db.update_provider(c, rid, e_name.strip(), e_kind,
                                           e_base_url.strip(), e_key_env.strip(), e_models)
                        # Seed lại từ DB sau khi lưu: nếu anh đổi provider trên màn khác giữa chừng,
                        # form phải theo giá trị mới chứ không giữ bản nháp cũ.
                        _fresh = rmap[rid]
                        st.session_state[_pk] = {"name": _fresh["name"], "kind": _fresh["kind"],
                                                 "base_url": _fresh["base_url"] or "",
                                                 "key_env": _fresh["key_env"] or "",
                                                 "models": _fresh["models"] or ""}
                        st.success(f"Đã cập nhật '{e_name.strip()}'.")
                    except db.sqlite3.IntegrityError:
                        st.error("Tên provider đã bị một bộ khác dùng.")
            # nút Xóa rời form: bấm lưu mà tay lỡ chạm Xóa thì form clear_on_submit=True làm mất ô input
            del_ = s2.form_submit_button("Xóa provider")
            if s3.form_submit_button("Đặt làm mặc định"):
                db.set_default_provider(c, rid)
                st.rerun()
            st.caption("Thông tin kết nối")
            st.json({k: r[k] for k in ("name", "kind", "base_url", "key_env", "models", "is_default")},
                    expanded=False)
        if del_:
            db.delete_provider(c, rid)
            st.session_state.pop(f"pedit_{rid}", None)  # bỏ bản nháp của bộ vừa xóa
            st.success("Đã xóa.")
            # provider vừa xóa không còn trong DB — rerun để selectbox build lại với danh sách sạch,
            # nếu không session_state còn giữ id vừa xóa và format_func crash trên tick kế.
            st.rerun()

        if controls.button("Thử kết nối", key=f"provider_test_{rid}", use_container_width=True):
            try:
                st.success(prov.test_connection(r))
            except (prov.ProviderError, Exception) as exc:
                st.error(str(exc))

        if r["kind"] == "openai" and not (r["key_env"] or "").strip():
            st.caption("Chưa có API key. Chỉ dùng được kết nối công khai.")
        if r["kind"] == "codex_cli":
            _flash = st.session_state.pop("_codex_home_ok", "")
            if _flash:
                st.success(_flash)
            home = prov.codex_home_for(r["name"])

            _ident = prov.codex_identity(home)
            _group = next((a for a in prov.codex_accounts(db.list_providers(c))
                           if r["name"] in a["providers"]), None)
            _mates = [p for p in (_group["providers"] if _group else []) if p != r["name"]]
            account = _ident.get("email") or "Chưa đăng nhập"
            plan = _ident.get("plan")
            controls.caption(f"Codex · {account}" + (f" ({plan})" if plan else ""))
            if _mates:
                st.warning(f"Dùng chung hồ sơ với {', '.join(_mates)}. Đăng nhập sẽ thay tài khoản cho tất cả.")
                if st.button("Tạo hồ sơ riêng", icon=":material/person_add:", key=f"provider_home_{rid}"):
                    try:
                        made = prov.codex_ensure_home(r["name"])
                        st.session_state["_codex_home_ok"] = (
                            f"Đã tạo hồ sơ `{made['home']}`. Hãy đăng nhập lại.")
                        st.rerun()
                    except prov.ProviderError as exc:
                        st.error(str(exc))
            l1, l2, l3 = st.columns(3)
            if l1.button("Đăng nhập", icon=":material/login:", use_container_width=True,
                         help=f"Mở trình duyệt để đăng nhập Codex · {home}"):
                try:
                    st.info(prov.codex_login(home))
                except prov.ProviderError as exc:
                    st.error(str(exc))
            if l2.button("Trạng thái", icon=":material/verified_user:", use_container_width=True, help=f"Kiểm tra đăng nhập · {home}"):
                try:
                    st.success(prov.codex_login_status(home))
                except prov.ProviderError as exc:
                    st.error(str(exc))
            if l3.button("Hạn mức", icon=":material/bar_chart:", use_container_width=True,
                         help="Xem hạn mức của tất cả tài khoản Codex"):
                with st.spinner("Đang hỏi Codex CLI trên máy…"):
                    usage = prov.codex_usage_all(db.list_providers(c))
                text = prov.codex_usage_all_text(usage)
                sources = [a["source"] for a in usage["accounts"]]
                if not sources or all(s == "UNKNOWN" for s in sources):
                    st.error(text)
                elif all(s == "LIVE" for s in sources):
                    st.success(text)
                else:
                    st.warning(text)


# ---------- page: Workspace ----------

def page_workspace(c):
    current_root = stories.current()
    ui.settings_card("Workspace đang mở", "Folder chứa story và file output", "Đang mở" if current_root else "")
    with st.form("workspace_form", border=False):
        raw = st.text_input("Đường dẫn folder", value=str(current_root or ""), placeholder=r"E:\FB-Work\2026-11",
                            key=f"ws_path_input_{current_root}")
        if st.form_submit_button("Mở hoặc tạo workspace", type="primary", use_container_width=True):
            try:
                picked = stories.set_current(raw)
                moved = [] if country.get(picked) else stories.migrate_posts(picked, db.list_posts(c), (paths.images_dir(),))
                st.session_state["workspace_notice"] = f"Đã mở {picked.name}" + (f" · Đã chuyển {len(moved)} bài cũ" if moved else "")
                st.rerun()
            except stories.WorkspaceError as exc:
                st.error(str(exc))



@st.dialog("Danh sách story", width="large")
def workspace_stories():
    current_root = stories.current()
    if current_root:
        rows = stories.list_stories(current_root)
        if rows:
            headers = ["ID", "Chủ đề", "B1", "B2", "B3", "Ảnh", "Trạng thái"]
            data = [dict(zip(headers, (r["id"], r["topic"], r["b1"], r["b2"], r["b3"], r["image"], r["status"])))
                    for r in rows]
            head = "".join(f"<th>{name}</th>" for name in headers)
            body = "".join(
                "<tr>" + "".join(f"<td>{html.escape(str(value or '—'))}</td>" for value in item.values()) + "</tr>"
                for item in data
            )
            st.html(f"<div class='sst-story-scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")
            with st.expander("Sắp xếp và tải bảng dữ liệu"):
                st.dataframe(data, width="stretch", hide_index=True)


# ---------- page: Âm thanh ----------

def _audio_try(fn, *args) -> None:
    """Một cú bấm = một dòng kết quả ngay dưới nút. Lỗi chỉ báo, không làm hỏng cả trang."""
    try:
        st.success(fn(*args))
    except (audio.AudioError, OSError) as exc:
        st.error(str(exc))


def _audio_ffmpeg() -> None:
    status = st.container()  # tô SAU khi các nút đã chạy, để dòng này luôn nói đúng cái sẽ dùng
    raw = st.text_input("Đường dẫn ffmpeg.exe", key="aud_ff_path",
                        placeholder=r"vd F:\libraries\ffmpeg\ffmpeg-7.1.1-full_build\bin\ffmpeg.exe",
                        help=f"Chỉ đường dẫn tới file chạy, không phải thư mục. Lưu trong "
                             f"`{audio.settings_path()}` — để trống thì tool chỉ tin PATH.")
    t1, t2, t3 = st.columns(3)
    if t1.button("Lưu và thử", key="aud_ff_save", disabled=not raw.strip(),
                 help="Không lưu một chỗ chết: file phải tồn tại và `-version` phải trả lời thì mới ghi."):
        _audio_try(audio.set_ffmpeg_path, raw)
    if t2.button("Kiểm tra", key="aud_ff_test",
                 help="Chạy `ffmpeg -version` bằng đúng đường dẫn việc ghép sẽ dùng, và nói nó tới từ PATH "
                      "hay từ ô vừa nhập."):
        _audio_try(audio.check_ffmpeg)
    if t3.button("Bỏ đường dẫn", key="aud_ff_clear",
                 disabled=not str(audio.load_settings().get("ffmpeg") or ""),
                 help="Quay lại chế độ tự dò trong PATH."):
        _audio_try(audio.clear_ffmpeg_path)
    info = audio.ffmpeg_info()
    with status:

        if info["found"]:
            st.success(f"Sẽ dùng `{info['ffmpeg']}` (nguồn: {info['source']}) · ffprobe: "
                       + (f"`{info['ffprobe']}`" if info["ffprobe"]
                          else "KHÔNG thấy — chưa đo được độ dài file, việc ghép vẫn chạy"))
        elif info["ffmpeg"]:
            st.error(f"`{info['ffmpeg']}` (nguồn: {info['source']}) không còn là file chạy được — "
                     "dán lại đường dẫn mới hoặc bấm Bỏ đường dẫn đã lưu.")
        else:
            st.error("Chưa có ffmpeg nào: PATH không có và chưa nhập đường dẫn — chưa ghép được video. "
                     "Giải nén một bản ffmpeg rồi dán đường dẫn `bin\\ffmpeg.exe` vào ô trên.")


def _audio_collections() -> None:
    listing = st.container()  # bảng file tô sau cùng: vừa lưu/xóa là thấy đúng số file ngay
    # Creation is handled by the toolbar or the embedded settings panel.
    names = audio.collection_names()
    if not names:
        with listing:
            st.info("Chưa có bộ sưu tập. Tạo một bộ để tải file âm thanh lên.")
        return
    # seed TRƯỚC khi widget sinh ra (luật P9b): bộ vừa bị xóa/đổi tên ở nút dưới vẫn còn trong
    # session_state lượt này, để nguyên là selectbox nhận một giá trị không còn trong options.
    if st.session_state.get("aud_view") not in names:
        st.session_state["aud_view"] = names[0]
    view = st.selectbox("Bộ sưu tập đang xem", names, key="aud_view",
                        help="Chỉ là chỗ để bấm tới từng bộ. Bộ CẢ WORKSPACE dùng chọn ở mục dưới.")
    up = st.file_uploader("Tải file âm thanh vào bộ sưu tập này", key="aud_up",
                          type=[s.lstrip(".") for s in audio.SUFFIXES], accept_multiple_files=True,
                          help=f"Chấp nhận {'/'.join(audio.SUFFIXES)} tới {audio.MAX_FILE_BYTES // 1048576} MB "
                               "mỗi file. Trùng tên thì bản mới thành `tên-2.mp3`, không đè file cũ.")
    a1, a2 = st.columns(2)
    if up and a1.button(f"⬇ Lưu {len(up)} file vào “{view}”", key="aud_save",
                        help="Chưa bấm nút này thì file mới chỉ nằm trong trình duyệt, chưa vào thư mục tiếng."):
        done, failed = 0, []
        for item in up:
            try:
                audio.add_file(view, item, str(item.name))
                done += 1
            except (audio.AudioError, OSError) as exc:
                failed.append(f"{item.name}: {exc}")
        line = f"Đã lưu {done}/{len(up)} file vào “{view}”."
        (st.error(line + " · Hỏng: " + " | ".join(failed[:5])) if failed else st.success(line))
    stored_files = audio.files(view)
    picks = [f_.name for f_ in stored_files]
    if picks:
        if st.session_state.get(f"aud_file_pick_{view}") not in picks:
            st.session_state[f"aud_file_pick_{view}"] = picks[0]
        pick_file = a2.selectbox("Chọn file", picks, key=f"aud_file_pick_{view}")
        st.audio(str(next(f for f in stored_files if f.name == pick_file)))
        if a2.button("🗑 Xóa file này", key="aud_del_file",
                     help=f"Không xóa vĩnh viễn — file dời vào `{audio.TRASH_DIR}` của thư mục tiếng."):
            _audio_try(audio.remove_file, view, pick_file)
    else:
        a2.empty()
    with st.expander("Quản lý bộ sưu tập"):
        with st.form(f"audio_edit_form_{view}"):
            r1, r2 = st.columns([2, 1], vertical_alignment="bottom")
            rename_to = r1.text_input(f"Đổi tên “{view}” thành", key=f"aud_rename_{view}", placeholder=view)
            if r2.form_submit_button("Đổi tên"):
                _audio_try(audio.rename, view, rename_to)
        if st.button(f"🗑 Xóa cả bộ sưu tập “{view}”", key="aud_del_col",
                     help="Dời cả folder vào .trash trong thư mục tiếng, KHÔNG xóa vĩnh viễn — "
                          "kéo ngược ra là còn đủ file."):
            _audio_try(audio.delete, view)
    rows = audio.files(view)
    seconds, complete = audio.total_seconds(rows)
    with listing:
        st.markdown(f"**{view}** · {len(rows)} file âm thanh · tổng {audio.label_seconds(seconds, complete)}")
        if not rows:
            st.caption("Chưa có file nào trong bộ này — tải vào ô trên rồi bấm ⬇ Lưu.")
        else:
            st.dataframe(
                [{"File": f_.name,
                  "MB": round(f_.stat().st_size / 1048576, 2),
                  "Độ dài": (f"{audio.duration(f_):.1f} s" if audio.duration(f_) is not None
                             else "? (thiếu ffprobe)")}
                 for f_ in rows],
                width="stretch", hide_index=True,
            )
        with st.expander("Đường dẫn bộ sưu tập"):
            st.code(str(audio.collection_dir(view)), language=None)


def _audio_workspace() -> None:

    root = stories.current()
    if root is None:
        st.info("Chưa chọn workspace — sang tab **Workspace** chọn folder chứa story trước đã, "
                "vì bộ sưu tập tiếng lưu theo workspace.")
        return
    stored = ga.pref_audio(root)
    known = audio.collection_names()
    options = [None] + known
    if stored["collection"] and stored["collection"] not in options:
        options.append(stored["collection"])  # folder đổi tên ở ngoài: hiện nguyên tên, không âm thầm mất chọn
    # P9b: seed TRƯỚC khi widget sinh ra và chỉ khi đổi workspace. Không seed thì ô hiện giá trị của
    # workspace khác, còn nút Lưu thì ghi đúng cái đang hiện — tức đổi workspace là ghi nhầm prefs.
    if (st.session_state.get("aud_ws_root") != str(root) or "aud_ws_secs" not in st.session_state
            or "aud_ws_col" not in st.session_state):
        st.session_state["aud_ws_root"] = str(root)
        st.session_state["aud_ws_col"] = stored["collection"] if stored["collection"] in options else None
        st.session_state["aud_ws_secs"] = stored["seconds"]
    w1, w2 = st.columns([2, 1])
    col = w1.selectbox("Bộ sưu tập", options, key="aud_ws_col", placeholder="Không ghép tiếng",
                       format_func=lambda v: "— không ghép tiếng —" if v is None
                       else (v if v in known else f"{v} (folder không còn tồn tại)"),
                       help="Mọi bài trong workspace này lấy tiếng từ một bộ. Ghép bài nào thì bấm trong "
                            "modal B4 của bài đó.")
    secs = w2.number_input("Giây / video", min_value=ga.AUDIO_SECONDS_MIN, max_value=ga.AUDIO_SECONDS_MAX,
                           step=5, key="aud_ws_secs",
                           help=f"Video cắt đúng số giây này; tiếng dài hơn thì bị cắt, tiếng ngắn hơn thì phần sau "
                                f"im lặng. Nhận từ {ga.AUDIO_SECONDS_MIN} tới {ga.AUDIO_SECONDS_MAX} s.")
    if st.button("Lưu thiết lập", type="primary", use_container_width=True, key="aud_ws_save",
                 help=f"Ghi vào `{ga.PREFS_FILE}` của workspace đang mở — chỉ đổi khi bấm, "
                      "kéo ô số rồi bỏ đó thì chưa ghi gì."):
        note = ga.set_pref_audio(root, collection=col or "", seconds=secs)
        if note:
            st.error(note)
        else:
            st.success(f"Đã lưu cho `{root}`: " + (f"“{col}”" if col else "không ghép tiếng")
                       + f" · {secs} giây mỗi video.")
    st.caption(f"Đã lưu · {stored['collection'] or 'Không ghép tiếng'} · {stored['seconds']} giây")


def _new_collection():
    with st.form("audio_new_form", clear_on_submit=True):
        n1, n2 = st.columns([3, 1], vertical_alignment="bottom")
        new_name = n1.text_input("Tên bộ sưu tập mới", key="aud_new_name",
                                 placeholder="vd Nhạc nền 2026",
                                 help=f"Mỗi bộ là một folder trong `{audio.root()}` — dùng chung cho cả workspace, "
                                      "không nằm trong folder bài.")
        if n2.form_submit_button("Tạo"):
            _audio_try(audio.create, new_name)


def page_audio(c, embedded=False):
    if not embedded:
        add, = ui.heading("AUDIO LIBRARY", "Âm thanh",
                          "Quản lý bộ sưu tập và chọn âm thanh mặc định cho video B4.")
        if add.button("Tạo collection", type="primary", use_container_width=True):
            st.session_state["show_audio_new"] = not st.session_state.get("show_audio_new", False)
    collections = audio.collection_names()
    left, right = st.columns(2 if embedded else [1.2, 1])
    with left.container(border=True, key="audio-catalog"):
        ui.settings_card("Audio collections", "Quản lý bộ âm thanh", f"{len(collections)} bộ")
        if embedded:
            root = stories.current()
            current = ga.pref_audio(root)["collection"] if root else None
            ui.catalog_rows([
                (name, f"{len(audio.files(name))} file âm thanh",
                 "Đang dùng" if name == current else "Sẵn sàng", "done" if name == current else "neutral")
                for name in collections
            ])
            ui.nav_button(st, "Quản lý âm thanh", "audio", "manage-audio")
        else:
            if st.session_state.get("show_audio_new"):
                _new_collection()
            _audio_collections()
    with right.container(border=True, key="audio-defaults"):
        ui.settings_card("Video defaults", "Thiết lập B4 cho workspace")
        _audio_workspace()
    with (st if embedded else right).expander("FFmpeg"):
        _audio_ffmpeg()
    with st.expander("Hướng dẫn ghép video B4", expanded=False):
        st.caption(
            f"Mỗi bộ sưu tập là một folder chứa các file âm thanh trong `{audio.root()}`. "
            "B4 ghép ảnh `image.png` của chính bài đó với một file tiếng trong bộ sưu tập của workspace "
            "thành `video.mp4` — vẫn một video mỗi bài, ghi đè đúng luật video cũ. "
            f"Xóa gì ở đây cũng chỉ dời vào `{audio.TRASH_DIR}` của thư mục tiếng, không mất file."
        )
        st.caption("B4 tự ghép video sau B3 và giữ nguyên video đã tải lên. Có thể chỉnh nhạc riêng trong từng story.")


# ---------- page: Cấu hình (Workspace + Providers + Presets) ----------

def page_config(c):
    title, action = st.columns([3.5, 1], vertical_alignment="bottom")
    with title:
        ui.page_header(
            "SYSTEM", "Cấu hình",
            "Quản lý workspace, kết nối và nội dung.",
        )
    with action:
        if st.button("Kiểm tra hệ thống", key="sst_action_system_check", use_container_width=True):
            root = stories.current()
            st.toast("Đã kiểm tra thư mục dữ liệu và workspace." if root and root.is_dir() and Path(paths.home()).is_dir()
                     else "Kiểm tra lại đường dẫn dữ liệu và workspace.")
    tab_workspace, tab_providers, tab_presets, tab_audio, tab_website, tab_cta, tab_fb = st.tabs(
        ["Workspace", "Providers", "Presets", "Âm thanh", "Website", "CTA", "Facebook"],
        default=st.session_state.get("studio_settings_tab","Workspace"))
    with tab_cta:
        from studio_catalog import cta_settings
        cta_settings(stories.current())
    with tab_fb:
        ui.settings_card("FBPageManager", "Thư mục kết nối trên máy")
        st.code(str(studio_data.manager()), language=None)
        st.caption("Đặt FBPM_ROOT trong môi trường để đổi thư mục. Khởi động lại ứng dụng sau khi thay đổi.")
        ui.nav_button(st, "Quản lý Fanpage", "pages", "studio_pages")
    with tab_workspace:
        country_ui.editor(stories.current())
        with st.expander("Thư mục và dữ liệu workspace", expanded=not stories.current()):
            ws_main, ws_health = st.columns(2)
            with ws_main.container(key="ws-main", border=True):
                page_workspace(c)
            with ws_health.container(key="ws-health", border=True):
                ui.settings_card("Workspace", "Kiểm tra thư mục")
                ui.render_workspace_health()
        if notice := st.session_state.pop("workspace_notice", None):
            st.toast(notice)
        history, listing, storage = st.columns(3)
        if listing.button("Danh sách story", use_container_width=True, disabled=not stories.current() or not stories.list_story_ids(stories.current())):
            workspace_stories()
        recent = stories.recents()
        if recent:
            with history.expander("Workspace gần đây"):
                choice = st.selectbox(
                    "Chọn workspace",
                    [w["path"] for w in recent],
                    format_func=lambda p: f"{country.label(country.get(p), Path(p).name)} · {len(stories.list_story_ids(Path(p)))} story",
                )
                w1, w2 = st.columns(2)
                if w1.button("Chuyển workspace"):
                    stories.set_current(choice)
                    st.rerun()
                if w2.button("Mở folder") and hasattr(os, "startfile") and Path(choice).is_dir():
                    os.startfile(choice)  # noqa: S606 — Windows only
        with storage.expander("Nơi lưu dữ liệu"):
            st.caption(
                f"Mọi cấu hình nằm ngoài thư mục code, trong `{paths.home()}` — "
                f"`{paths.DATA}/fb_tool.db` (Providers, Presets), `{paths.DATA}/workspaces.json` (folder data đã dùng), "
                f"`{paths.DATA}/{paths.REFS}` (ảnh đang stage), `{paths.DATA}/{audio.AUDIO_DIR}` (bộ sưu tập tiếng), "
                f"`{paths.DATA}/news_sites.json` (website đăng báo), `.env` (API key), `{paths.LOGS}`. "
                "Bài viết thì nằm trong **workspace** do bạn chọn (tab Workspace). "
                "Đổi chỗ lưu bằng biến môi trường Windows `FB_TOOL_HOME` (không đặt trong .env)."
            )
        if (ws := stories.current()) and (archives := studio_data.archives(ws)):
            with st.expander("Khôi phục story"):
                item=st.selectbox("Thư mục lưu trữ", archives)
                if st.button("Khôi phục"):
                    try:
                        studio_data.restore(ws,item)
                        st.session_state["workspace_notice"]="Đã khôi phục story"
                        st.rerun()
                    except (ValueError,OSError) as e:
                        st.error(str(e))
    with tab_providers:
        page_providers(c)
    with tab_presets:
        page_presets(c)
    with tab_audio:
        page_audio(c, embedded=True)
    with tab_website:
        with st.container(key="site-list", border=True):
            page_website()


# P37b: tab "Website (đăng báo)" dưới Cấu hình — anh tự thêm/xóa site để News modal dùng.
# Trước (P28a) 2 URL hardcoded trong grid.py; nay anh quản lý ở đây, lưu DATA/news_sites.json.
def page_website():
    import news_sites as ns
    if studio_ui.local_server():
        import blogbio_publisher as publisher
        ws = stories.current()
        if ws:
            try:
                current = publisher.blog_suffix(ws)
            except (OSError, ValueError) as exc:
                st.error(str(exc))
                current = ""
            with st.form(f"blog_suffix_{ws}"):
                suffix = st.text_input("Hậu tố link BlogBio · " + Path(ws).name, current, placeholder="p999")
                st.caption("Áp dụng cho bài B5 mới của workspace này. Ví dụ …/ten-bai-123456789abc-p999. Để trống để tắt.")
                if st.form_submit_button("Lưu hậu tố"):
                    try:
                        publisher.save_suffix(ws, suffix)
                        st.success("Đã lưu hậu tố cho bài mới.")
                    except (OSError, ValueError) as exc:
                        st.error(str(exc))
        _blogbio_settings()
    sites = ns.load()
    adding = ui.catalog_header("Chromium", "Đăng qua trình duyệt", "Thêm site", "site")
    if adding:
        with st.form("news_site_add", clear_on_submit=True):
            n1, n2 = st.columns(2)
            lbl = n1.text_input("Tên * (hiện trong modal News)", placeholder="US News PV247")
            url = n2.text_input("URL * (host trang đăng báo)", placeholder="https://usnewspv247.danhngon.pro")
            if st.form_submit_button("Lưu website"):
                if not lbl.strip():
                    st.error("Tên site không được để trống.")
                elif not url.strip():
                    st.error("URL site không được để trống.")
                else:
                    ns.add(lbl.strip(), url.strip())
                    st.session_state["show_site_form"] = False
                    st.rerun()
    ui.catalog_rows([(site["label"], site["url"], "Đã cấu hình", "done") for site in sites])
    if sites:
        with st.expander("Quản lý website"):
            for i, s in enumerate(sites):
                site, remove = st.columns([5, 1], vertical_alignment="center")
                site.write(s["label"])
                site.caption(s["url"])
                key = f"news_site_del_{i}_{s['label']}"
                if remove.button("Xóa", key=key):
                    ns.remove(s["label"], s["url"])
                    st.success(f"Đã xóa '{s['label']}'.")
                    st.rerun()


def _blogbio_settings():
    import blogbio_sites as bs
    profiles = bs.catalog()
    with st.container(border=True):
        ui.settings_card("BlogBio API", "Đăng trực tiếp sau B4 · Chọn website trong Stories → B5", f"{len(profiles)} website")
        if profiles:
            selected = st.selectbox("Website BlogBio", [s["value"] for s in profiles], key="bb_site")
            profile = next(s for s in profiles if s["value"] == selected)
            if profile["hold"]:
                st.warning(profile["hold"])
                if st.button("Đã kiểm tra quyền · Tiếp tục", key="bb_resume"):
                    bs.hold(selected, profile["id"], "")
                    grid.UTILITIES.wake.set()
                    st.rerun()
            else:
                st.caption("Đã lưu token bằng tài khoản Windows. Quyền đăng được xác minh khi gửi bài.")
        with st.expander("Xem tất cả site và token"):
            if not studio_ui.local_server():
                st.info("Chỉ xem token trên máy local.")
            elif not profiles:
                st.info("Chưa có website BlogBio nào.")
            else:
                st.warning("Token sẽ hiển thị dạng đầy đủ trên màn hình này. Đóng phần này sau khi kiểm tra.")
                reveal = st.checkbox("Hiện đầy đủ token", key="bb_reveal_all_tokens")
                if reveal:
                    for item in profiles:
                        try:
                            token = bs.token_for(item["value"], item["id"])
                        except (ValueError, OSError, TypeError):
                            token = "Không đọc được token"
                        st.code(
                            f"{item['label']}\n{item['value']}\nToken: {token}",
                            language=None,
                        )
                else:
                    st.caption("Bật “Hiện đầy đủ token” để xem token của từng site.")
        with st.expander("Thêm website hoặc thay token"):
            with st.form("bb_add", clear_on_submit=True):
                address = st.text_input("Website HTTPS", placeholder="https://example.blogbio.app")
                secret = st.text_input("Token BlogBio", type="password")
                update = st.checkbox("Thay token nếu website đã có và yêu cầu chọn lại trong B5")
                if st.form_submit_button("Lưu token"):
                    try:
                        if not secret.strip():
                            st.error("Chưa nhập token.")
                        elif bs.save_many([(address,secret.strip())], replace=update):
                            st.rerun()
                        else:
                            st.warning("Website đã có token.")
                    except (ValueError, TypeError, OSError):
                        st.error("Không lưu được. Kiểm tra tên miền, token và quyền ghi.")
        if profiles:
            with st.expander("Gỡ website BlogBio"):
                if st.checkbox(f"Gỡ token của {selected}",key="bb_remove_"+profile["id"]):
                    if st.button("Gỡ khỏi StoryTool",key="bb_delete"):
                        bs.remove(selected,profile["id"])
                        st.rerun()


# ---------- page: Grid ----------

def page_grid(c):
    schedule, new = ui.heading("STORY GRID", "Stories",
                      "Nhập link hoặc lưu nội dung để bắt đầu.", actions=2)
    ui.nav_button(schedule, "Lịch đăng", "calendar", "sst-schedule")
    ui.nav_button(new, "Tạo story", "create", "sst-new", True)
    grid.render(ga.build_ctx(c, require_root()))


NAV = {"Tạo bài": page_create, "Grid": page_grid, "Cấu hình": page_config}


def _run_app():
    if studio_ui.local_server():
        studio_ui.start_calendar(studio_ui.calendar_path(), studio_data.manager())
        grid.UTILITIES.start()
    view = ui.sidebar_nav()
    ui.render_topline(view)
    if MIGRATED:
        st.toast(f"Đã chuyển {len(MIGRATED)} mục cũ sang {paths.home()}", icon="📁")
    connection = conn()
    try:
        if view == "overview" and ui.MOCK_UI:
            ui.render_overview()
        elif view == "presets":
            ui.page_header("SẢN XUẤT","Presets","Quản lý prompt theo chủ đề")
            page_presets(connection)
        elif view == "stories":
            if stories.current() is None:
                st.warning("Chưa chọn **workspace** — vào **Cấu hình ▸ Workspace** để mở folder chứa story trước đã.")
            else:
                page_grid(connection)
        elif view == "create":
            page_create(connection)
        elif view == "assets":
            ui.render_assets()
        elif view == "audio":
            page_audio(connection)
        elif view == "settings":
            page_config(connection)
        else:
            studio_ui.render(view)
    finally:
        connection.close()


if __name__ == "__main__":
    _run_app()

"""End-to-end checks against a disposable install. No real manager CLI is used."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(port, ws):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "msedge"))
        p = browser.new_page(viewport={"width": 1099, "height": 909})
        p.set_default_timeout(7500)
        p.goto(f"http://127.0.0.1:{port}/?view=overview")

        def nav(key):
            p.locator(f".st-key-sst_nav_{key} button").first.click()
            expect(p.locator(f".st-key-sst_nav_{key} button[kind=primary]").first).to_be_visible()
            expect(p.locator(".stException")).to_have_count(0)

        def click(name):
            p.get_by_role("button", name=name, exact=True).first.click()

        expect(p.locator(".cs-metrics")).to_contain_text("1/2")
        for key in [
            "stories",
            "create",
            "assets",
            "audio",
            "presets",
            "accounts",
            "pages",
            "history",
            "stock",
            "auto",
            "follow",
            "repost",
            "reports",
            "sync",
            "settings",
            "admin",
            "overview",
            "calendar",
        ]:
            nav(key)
            if key == "follow":
                section = p.locator(".st-key-follow_schedule")
                minutes = section.get_by_role("spinbutton").nth(0)
                workers = section.get_by_role("spinbutton").nth(1)
                expect(minutes).to_have_value("60", timeout=15000)
                expect(workers).to_have_value("4")
                minutes.fill("45")
                minutes.press("Enter")
                workers.fill("2")
                workers.press("Enter")
                section.get_by_text("Chọn tất cả", exact=False).click()
                expect(section).to_contain_text("1 hồ sơ · tối đa 1 luồng thực tế")
                section.locator(".st-key-follow_save button").click()
                expect(p.get_by_role("dialog")).to_contain_text("1 Trang · mỗi 45 phút · tối đa 2 luồng")
                p.keyboard.press("Escape")
                expect(p.get_by_role("dialog")).to_have_count(0)
        expect(p.locator(".stException")).to_have_count(0)
        assert len(browser.contexts[0].pages) == 1
        nav("accounts")
        main = p.locator("main")
        expect(main.get_by_role("radio", name="ixBrowser")).to_be_checked()
        expect(main.get_by_role("button", name="Quét hồ sơ này")).to_be_disabled()
        expect(main.get_by_role("button", name="Quét Chrome và GPM")).to_have_count(0)

        def check_command(button, command, execute=False):
            click(button)
            dialog = p.locator("[role=dialog]")
            expect(dialog.locator("code")).to_have_text(command)
            if execute:
                click("Xác nhận thực hiện")
                expect(main).to_contain_text("Kết quả quét")
                expect(main).not_to_contain_text("Mock " + command)
            else:
                p.keyboard.press("Escape")
            expect(dialog).to_have_count(0)

        check_command("Quét tất cả tài khoản", "scan --ixbrowser")
        click("Quét hồ sơ ixBrowser")
        expect(main).to_contain_text("Hồ sơ ixBrowser · 2 hồ sơ")
        main.get_by_role("combobox").first.click()
        p.get_by_role("option", name="#42 · Demo").click()
        expect(main.get_by_role("button", name="Quét hồ sơ này")).to_be_enabled()
        check_command("Kiểm tra kết nối", "ix-check --profile 42 --facebook")
        main.get_by_text("Liên kết tài khoản đã có", exact=True).click()
        check_command("Liên kết hồ sơ", "ix-link 1 42")
        check_command("Quét hồ sơ này", "scan --ixbrowser --profile 42", execute=True)
        expect(main).to_contain_text("Tài khoản đã lưu · 2")
        expect(main.locator(".cs-list b").first).to_have_text("New Account")
        remove = main.locator(".st-key-remove_account_2 button:visible")
        remove.click()
        expect(p.locator("[role=dialog]")).to_contain_text("New Account")
        click("Hủy")
        expect(p.locator("[role=dialog]")).to_have_count(0)
        expect(remove).to_have_count(1)
        expect(main).to_contain_text("Tài khoản đã lưu · 2")
        remove.click()
        click("Xác nhận xóa")
        expect(main).to_contain_text("Tài khoản đã lưu · 1")
        expect(main.locator(".cs-list b").first).to_have_text("Test")
        main.get_by_text("GPMLogin", exact=True).click()
        check_command("Quét tài khoản", "scan --gpm")
        main.get_by_text("Chrome", exact=True).click()
        check_command("Quét tài khoản", "scan")
        nav("pages")
        main.get_by_text("Quét Fanpage trên ixBrowser", exact=True).click()
        check_command("Quét tất cả tài khoản", "scan --ixbrowser", execute=True)
        page_list = main.locator(".st-key-saved_pages")
        expect(page_list.locator(".cs-list b")).to_have_text(["New Page", "Demo"])
        remove_page = page_list.locator(".st-key-remove_fanpage_new button:visible")
        remove_page.click()
        expect(p.locator("[role=dialog]")).to_contain_text("New Page")
        click("Hủy")
        expect(p.locator("[role=dialog]")).to_have_count(0)
        expect(page_list.locator(".cs-list b")).to_have_count(2)
        remove_page.click()
        click("Xác nhận gỡ")
        expect(page_list.locator(".cs-list b")).to_have_text(["Demo"])
        main.get_by_text("Đã ngừng · 2", exact=True).click()
        expect(page_list.locator(".cs-list b")).to_have_text(["New Page", "Old Page"])
        expect(main.get_by_role("button", name="Lập lịch cho Trang")).to_have_count(0)
        nav("stories")
        frame = p.frame_locator("iframe[title*='fb_story_grid']")
        expect(frame.locator("#wsbtn .wsflag")).to_have_attribute("alt", "PL")
        expect(frame.locator("td.id .wsflag").first).to_be_visible()
        frame.locator("button.transfer").click()
        frame.get_by_text("Tiện ích", exact=True).click()
        expect(frame.get_by_text("Tự động xử lý · Đang bật", exact=True)).to_be_visible()
        expect(frame.locator(".utility-cards")).to_contain_text("Theo dõi 1 story", timeout=12000)
        frame.locator(".overlay.io .act").last.click()
        expect(frame.locator(".overlay.io")).to_have_count(0)
        toggle = frame.locator("#pipeToggle")
        expect(frame.locator("#queuerun")).to_have_count(0)
        expect(toggle).to_have_text("Tạm dừng")
        toggle.click()
        expect(toggle).to_have_text("Tiếp tục")
        expect(frame.locator("#pipeline")).to_contain_text("Đang tạm dừng")
        expect(frame.locator("#pipeDrafts")).to_have_count(0)
        toggle.click()
        expect(toggle).to_have_text("Tạm dừng")
        expect(frame.locator("#pipeManual")).to_have_count(0)
        expect(frame.locator("td.q, th.q, #queuemarkposted, #queueerr, #pipeTrial, .dropbar")).to_have_count(0)
        expect(frame.locator("#pipeline #pipeToggle")).to_have_count(1)
        expect(p.locator(".st-key-sst_nav_queue")).to_have_count(0)
        frame.locator("#newsbtn").click()
        expect(frame.locator(".newsmodal select")).to_have_value("https://news.invalid")
        p.once("dialog", lambda dialog: dialog.accept())
        frame.locator("#b5toggle").click()
        expect(frame.locator("#b5toggle")).to_have_text("Tắt B5", timeout=10000)
        frame.locator(".newsmodal .mhead button[data-icon=cross]").click()
        expect(frame.locator("#newsbtn")).to_have_text("B5 Auto")
        frame.locator("td.steps").get_by_text("B5", exact=True).first.click()
        frame.locator("#b5toggle").click()
        expect(frame.locator("#b5toggle")).to_have_text("Bật đăng tự động")
        frame.locator(".newsmodal .mhead button[data-icon=cross]").click()
        expect(frame.locator("tr[draggable=true]")).to_have_count(0)
        frame.locator("#b4queueaudio").click()
        audio_dialog = frame.locator(".modal.audmodal")
        audio_dialog.locator("[data-mode=fixed]").click()
        expect(audio_dialog.locator("select")).to_be_visible()
        audio_dialog.locator("[data-mode=shuffle]").click()
        expect(audio_dialog.locator("select")).to_be_hidden()
        audio_dialog.locator("input[type=number]").fill("18")
        audio_dialog.locator("input[type=checkbox]").check()
        audio_dialog.locator(".primary").click()
        expect(frame.locator(".b4aud")).to_have_count(1)
        frame.locator("#b4queueaudio").click()
        expect(audio_dialog.locator("[data-mode=shuffle]")).to_have_attribute("aria-pressed", "true")
        expect(audio_dialog.locator("input[type=number]")).to_have_value("18")
        audio_dialog.locator("[data-icon=cross]").click()
        frame.locator("button[data-step=b3]").first.dblclick()
        detail = frame.locator(".story-detail")
        expect(detail.locator(".md")).to_contain_text("First SEO article")
        detail.locator(".prompt-toggle").click()
        expect(detail.locator(".prompt-panel")).to_have_count(0)
        detail.locator(".prompt-toggle").click()
        expect(detail.locator(".prompt-panel")).to_have_count(1)
        detail.get_by_role("button", name="Sửa", exact=True).click()
        expect(detail.locator("textarea")).to_have_value("First SEO article")
        detail.locator(".mhead [data-icon=cross]").click()
        frame.locator("[title*='Thao tác khác']").first.click()
        frame.get_by_text("Lập lịch Facebook").first.click()
        expect(p.locator("[role=dialog] textarea").first).to_have_value("First caption")
        p.locator("[role=dialog] textarea").first.fill("Approved draft")
        click("Xem trước")
        expect(p.locator("[role=dialog]")).to_contain_text("Approved draft")
        expect(p.get_by_role("button", name="Xác nhận lịch")).to_be_enabled()
        click("Lưu nháp")
        expect(p.locator("[data-testid=stExpander]").first).to_contain_text("Nháp")
        p.reload()
        p.locator("[data-testid=stExpander] summary").first.click()
        expect(p.locator("[data-testid=stExpander]").first).to_contain_text("Approved draft")
        click("Bỏ bản này")
        expect(p.locator("[data-testid=stExpander]").first).to_contain_text("Đã hủy")
        nav("stock")
        expect(p.locator("main")).to_contain_text("Kho story")
        expect(main.locator(".ws-item img")).to_have_attribute("alt", "PL")
        expect(p.locator("main")).to_contain_text("First caption")
        click("Xem Reel")
        expect(p.get_by_role("dialog").locator("video")).to_have_count(1)
        p.keyboard.press("Escape")
        expect(p.get_by_role("dialog")).to_have_count(0)
        click("Lập lịch")
        expect(p.locator("[role=dialog] textarea").first).to_have_value("First caption")
        expect(p.locator("[role=dialog]")).to_contain_text("B4 · video.mp4")
        click("Xem trước")
        expect(p.locator("[role=dialog] video")).to_have_count(1)
        click("Lưu nháp")
        expect(p.locator("main")).to_contain_text("Nháp")
        import stories
        stories.update_story(ws, "story_001", link="https://example.org/blog/first")
        nav("auto")
        expect(main.locator(".reel-line").first).to_contain_text("First caption")
        main.get_by_role("tab", name="Hằng ngày").click()
        expect(main.get_by_text("Nơi đăng", exact=True)).to_be_visible()
        click("CTA · Tắt")
        expect(p.get_by_role("tab", name="CTA")).to_have_attribute("aria-selected", "true")
        main.get_by_role("textbox", name="Mỗi dòng một CTA").fill("Læs mere 👇")
        click("Lưu CTA")
        expect(main).to_contain_text("1 CTA")
        click("Mở Autopost")
        main.get_by_role("tab", name="Hằng ngày").click()
        expect(main.get_by_role("checkbox", name="Nội dung do AI tạo")).not_to_be_checked()
        clock = main.get_by_role("combobox", name="Khung giờ")
        from datetime import datetime, timedelta
        for count, delta in enumerate((3, 5), 1):
            clock.fill((datetime.now() + timedelta(hours=delta)).strftime("%H:27"))
            clock.press("Enter")
            expect(main.locator(".ap-pool")).to_contain_text(f"{count} lượt")
        clock.press("Escape")
        expect(main.locator(".ap-table")).to_contain_text("First caption")
        click("Bật lịch hằng ngày")
        click("Xác nhận và bật lịch")
        expect(main.locator(".ap-live")).to_contain_text("Đang bật")
        click("Tạm dừng")
        expect(main.locator(".ap-live")).to_have_count(0)
        main.get_by_role("tab", name="Theo lô").click()
        expect(main.get_by_role("checkbox", name="Nội dung do AI tạo")).not_to_be_checked()
        expect(main.locator(".ap-table")).to_contain_text("First caption")
        click("Bỏ chọn")
        expect(main.locator(".ap-table")).to_have_count(0)
        click("Chọn hết")
        expect(main.locator(".ap-table")).to_contain_text("Demo")
        click("Xem trước lịch")
        expect(p.locator("[role=dialog]")).to_contain_text("First caption")
        expect(p.locator("[role=dialog]")).to_contain_text("Læs mere 👇")
        expect(p.locator("[role=dialog]")).to_contain_text("https://example.org/blog/first")
        click("Xác nhận 1 lịch")
        expect(
            p.locator("[data-testid=stExpander]").filter(has_text="Đã lên lịch").first
        ).to_be_visible()
        p.locator("[data-testid=stExpander]").filter(has_text="Đã lên lịch").first.locator(
            "summary"
        ).click()
        click("Hủy lịch")
        expect(p.locator("[data-testid=stExpander]").filter(has_text="Đã lên lịch")).to_have_count(0)
        nav("admin")
        click("Sao lưu mã")
        click("Xác nhận thực hiện")
        expect(p.locator("main")).to_contain_text("Fixture OK")
        click("Khám phá")
        search = p.get_by_role("textbox", name="Tìm tính năng hoặc lệnh")
        search.fill("Providers")
        search.press("Enter")
        results = p.locator("[role=dialog]").get_by_role("button", name="Cấu hình", exact=True)
        expect(results).to_have_count(1)
        results.click()
        expect(p.get_by_role("tab", name="Providers")).to_have_attribute("aria-selected", "true")
        nav("overview")
        p.set_viewport_size({"width": 390, "height": 844})
        expect(p.locator("#stSidebar")).to_be_hidden()
        p.locator(".st-key-studio_menu button:visible").first.click()
        expect(p.locator("#stSidebar")).to_be_visible()
        p.locator(".st-key-sst_nav_admin button:visible").first.click()
        expect(p.locator("#stSidebar")).to_be_hidden()
        expect(p.locator("h1").first).to_have_text("Bảo trì")
        assert p.locator("main").evaluate("e=>e.scrollWidth<=e.clientWidth")
        import stories
        ws = stories.current()
        drafts = [stories.create_story(ws, input_text=f"Trial {i}")["id"] for i in range(7)]
        p.set_viewport_size({"width": 1158, "height": 909})
        nav("stories")
        expect(frame.locator("td.id").first).to_contain_text(drafts[-1])
        toggle.click()
        expect(toggle).to_have_text("Tiếp tục")
        p.reload()
        expect(toggle).to_have_text("Tiếp tục")
        toggle.click()
        expect(toggle).to_have_text("Tạm dừng")
        assert not any(stories.load_story(ws, sid).get("auto_run") for sid in drafts)
        frame.locator("button.transfer").click()
        frame.get_by_text("Tiện ích", exact=True).click()
        expect(frame.locator("#legacyDrafts")).to_contain_text("7 bản nháp cũ")
        p.once("dialog", lambda dialog: dialog.accept())
        frame.locator("#legacyDrafts").click()
        expect(frame.locator("#legacyDrafts")).to_have_count(0)
        expect(frame.locator(".utility-cards")).to_contain_text("Bản nháp của workspace tự chạy")
        expect(frame.locator("#pipeline")).to_contain_text("Còn 7 bài", timeout=15000)
        assert all(stories.load_story(ws, sid).get("auto_run") for sid in drafts)
        verify_profiles(p, ws, nav, click)
        verify_transfer(p, ws, nav, click)
        browser.close()


def verify_profiles(page, ws, nav, click):
    """Two isolated browser identities, four distinct pages and a preview-only batch."""
    import io
    import stories

    manager = Path(os.environ["FBPM_ROOT"])
    assert (manager / "tools/fbpm.py").read_text().find("FakeIx") >= 0
    accounts, allowed = [], {}
    for uid, profile in (("7", 7), ("8", 8)):
        accounts.append(dict(fb_uid=uid, fb_name="Account " + uid, browser="ixbrowser", ixbrowser_id=profile))
        for suffix in ("a", "b"):
            slug = "page-" + uid + suffix
            allowed[slug] = uid
            folder = manager / "pages" / slug
            folder.mkdir()
            (folder / "page.json").write_text(json.dumps(dict(
                slug=slug, name=slug, url="https://example.org/" + slug, fb_uid=uid,
                chrome_profile={"ixbrowser_id": profile},
            )))
    (manager / "config/profiles.json").write_text(json.dumps({"accounts": accounts}))
    (manager / "config/page-allowlist.json").write_text(json.dumps(allowed))
    import workspace_country as country
    import studio_data
    snap = studio_data.snapshot(manager)
    country.configure(ws, "Poland", "PL", "Polski", True, [snap.pages[k] for k in allowed],
                      country.registry()["revision"])
    for n in range(3):
        sid = stories.create_story(ws, link=f"https://example.org/blog/{n}")["id"]
        stories.save_step_text(ws, sid, "b1", f"Caption {n}")
        stories.save_step_text(ws, sid, "b3", f"Article {n}")
        stories.save_image(ws, sid, ws / "story_001/image.png", method="fixture")
        stories.save_video(ws, sid, io.BytesIO(f"reel {n}".encode()))
    nav("calendar")
    click("Làm mới")
    nav("auto")
    page.get_by_role("tab", name="Theo lô").click()
    table = page.locator(".ap-table")
    expect(table.locator("span:nth-child(3)")).to_have_count(4)
    assert [s.splitlines()[0] for s in table.locator("span:nth-child(3)").all_inner_texts()] == [
        "page-7a", "page-8a", "page-7b", "page-8b",
    ]
    page.locator(".st-key-ap_targets").get_by_role("button", name="Bỏ chọn").first.click()
    expect(table).not_to_contain_text("Account 7")
    expect(table).to_contain_text("Account 8")
    click("Chọn hết")
    expect(table).to_contain_text("Account 7")
    click("Xem trước lịch")
    expect(page.locator("[role=dialog]")).to_contain_text("4 Fanpage · 2 hồ sơ")
    page.keyboard.press("Escape")


def verify_transfer(page, ws, nav, click):
    import stories
    import workspace_country as country

    second = stories.set_current(ws.parent / "second")
    nav("settings")
    page.get_by_role("tab", name="Workspace", exact=True).click()
    editor = page.locator(".st-key-country_editor")
    editor.get_by_role("textbox", name="Tên workspace").fill("Germany")
    editor.get_by_role("combobox", name="Quốc gia", exact=True).fill("Germany")
    page.get_by_role("option").filter(has_text="Germany").first.click()
    expect(editor.get_by_role("textbox", name="Ngôn ngữ mặc định")).to_have_value("Deutsch")
    selection = editor.get_by_role("combobox", name="Fanpage liên kết")
    selection.fill("page-7a")
    page.get_by_role("option").filter(has_text="page-7a").first.click()
    page.keyboard.press("Escape")
    expect(editor.locator(".country-card")).to_contain_text("1 Trang")
    click("Lưu cấu hình")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Poland")
    expect(dialog).to_contain_text("Germany")
    assert not country.get(second)
    click("Xác nhận chuyển Fanpage")
    expect(dialog).to_have_count(0)
    expect(page.locator("#stSidebar .country-flag")).to_have_attribute("alt", "DE")
    assert len(country.get(ws)["pages"]) == 3 and len(country.get(second)["pages"]) == 1
    nav("auto")
    page.get_by_role("tab", name="Hằng ngày").click()
    targets = page.locator(".st-key-ap_targets")
    expect(targets).to_contain_text("page-7a")
    expect(targets).not_to_contain_text("page-7b")
    nav("settings")
    page.get_by_role("tab", name="Workspace", exact=True).click()
    editor.get_by_text("Tạm dừng", exact=True).click()
    click("Lưu cấu hình")
    click("Xác nhận lưu")
    expect(dialog).to_have_count(0)
    nav("auto")
    expect(page.locator("main")).to_contain_text("Workspace đang tạm dừng")
    nav("stories")
    grid = page.frame_locator("iframe[title*='fb_story_grid']")
    expect(grid.locator("#pipeToggle")).to_be_disabled()
    expect(grid.locator("#pipeline")).to_contain_text("Bật lại workspace")
    stories.set_current(ws)


def main():
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        root = Path(temp)
        os.environ["FB_TOOL_HOME"] = str(root / "app")
        os.environ["FBPM_ROOT"] = str(root / "manager")
        import stories
        import news_sites

        news_sites.save([{"label": "Test", "url": "https://news.invalid"}])

        ws = stories.set_current(stories.validate_root(root / "workspace"))
        import audio
        import grid_actions

        folder = audio.root() / "Demo"
        folder.mkdir()
        for name in ("first.mp3", "second.mp3"):
            (folder / name).write_bytes(b"fixture")
        grid_actions.set_pref_audio(ws, collection="Demo", seconds=10)
        story = stories.create_story(ws, topic="Test")
        stories.update_story(
            ws,
            story["id"],
            source="https://www.facebook.com/example/posts/42",
            queued=True,  # Existing B4 audio settings remain editable after the UI change.
            b0={"state": "pending", "pending": {"caption": "Offline auto B0"}},
        )
        stories.save_step_text(ws, story["id"], "b1", "First caption")
        stories.save_step_text(ws, story["id"], "b3", "First SEO article")
        manager = root / "manager"
        import io

        image = root / "fixture.png"
        image.write_bytes(b"fixture image")
        stories.save_image(ws, story["id"], image, method="fixture")
        stories.save_video(ws, story["id"], io.BytesIO(b"fixture"))
        for name, obj in [
            (
                "pages/demo/page.json",
                {"slug": "demo", "name": "Demo", "fb_uid": "1", "url": "https://example.org/1"},
            ),
            (
                "pages/old/page.json",
                {
                    "slug": "old",
                    "name": "Old Page",
                    "fb_uid": "1",
                    "page_id": "9",
                    "url": "https://example.org/9",
                },
            ),
            ("config/page-allowlist.json", {"demo": "1"}),
            ("config/settings.json", {}),
            ("config/profiles.json", {"accounts": [{"fb_uid": "1", "fb_name": "Test"}]}),
        ]:
            file = manager / name
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(json.dumps(obj), encoding="utf8")
        import workspace_country as country
        country.configure(ws, "Poland", "PL", "Polski", True,
                          [dict(url="https://example.org/1")], 0)
        (manager / "tools").mkdir()
        (manager / "tools/fbpm.py").write_text(
            """import sys, json
from pathlib import Path
from contextlib import nullcontext
def queue_lock(*args): return nullcontext()
def now(): return "2026-12-30 11:40:21"
class FakeIx:
    def profiles(self):
        return [{"id":7,"name":"Demo"},{"id":42,"name":"Demo"}]
def ix_client(): return FakeIx()
def page_meta(slug): return {}
def in_scope(meta): return True
def is_crosspost(folder,post): return False
def _validate(folder,post):
    assert post["text"]=="First caption" and post["video"].endswith("video.mp4")
    assert post["source"]=="sstorytool"
    return {}
if __name__=="__main__":
    if sys.argv[1:] == ["snapshot"]:
        print("Fixture OK")
    else:
        assert sys.argv[1:] in (["scan","--ixbrowser"],["scan","--ixbrowser","--profile","42"])
        file = Path("config/profiles.json")
        config = json.loads(file.read_text())
        config["accounts"].append({"fb_uid":"2","fb_name":"New Account","browser":"ixbrowser",
                                   "ixbrowser_id":42,"scanned_at":now()})
        file.write_text(json.dumps(config))
        if sys.argv[1:] == ["scan", "--ixbrowser"]:
            page = Path("pages/new/page.json")
            page.parent.mkdir(parents=True)
            page.write_text(json.dumps(dict(slug="new",name="New Page",fb_uid="2",
                                           page_id="42",url="https://example.org/42")))
            Path("config/page-allowlist.json").write_text(json.dumps({"demo":"1","new":"2"}))
        print("Mock",*sys.argv[1:])
"""
        )
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(Path(__file__).with_name("app.py")),
                "--server.port",
                str(port),
                "--server.address",
                "127.0.0.1",
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            verify(port, ws)
            deadline = time.time() + 20
            while time.time() < deadline:
                current = stories.load_story(ws, story["id"])
                if stories.input_text(ws, story["id"]) == "Offline auto B0" and current["b0"]["state"] == stories.DONE:
                    break
                time.sleep(0.25)
            assert stories.input_text(ws, story["id"]) == "Offline auto B0"
            assert current["b0"]["state"] == stories.DONE, current["b0"]
            assert stories.step_text(ws, story["id"], "b1") == "First caption"
            print(
                "PASS · 18 routes, automatic Stories pause/resume, country flags, transfer and pause, daily activation, draft review, batch approval, persistence, cancellation, isolated CLI"
            )
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()

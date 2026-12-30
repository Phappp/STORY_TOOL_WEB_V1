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


def verify(port):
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
            "queue",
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
        frame.locator("button.transfer").click()
        frame.get_by_text("Tiện ích", exact=True).click()
        expect(frame.get_by_text("Tự động xử lý · Đang bật", exact=True)).to_be_visible()
        expect(frame.locator(".utility-cards")).to_contain_text("Theo dõi 1 story", timeout=12000)
        frame.get_by_role("button", name="Tắt tự động").click()
        expect(frame.get_by_role("button", name="Quét link ảnh")).to_be_visible()
        frame.get_by_role("button", name="Bật tự động").click()
        expect(frame.get_by_role("button", name="Tắt tự động")).to_be_visible()
        frame.locator(".overlay.io .act").last.click()
        expect(frame.locator(".overlay.io")).to_have_count(0)
        expect(frame.locator("#queuerun")).to_be_disabled()
        expect(frame.locator("#queuemarkposted")).to_be_disabled()
        expect(frame.locator("#queueerr")).to_be_disabled()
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
        frame.locator('button[title="Thêm vào cuối hàng đợi"]').first.click()
        expect(frame.locator("#queuerun")).to_have_text("Chạy 1")
        expect(frame.locator("#queuerun")).to_be_enabled()
        expect(frame.locator("#queuemarkposted")).to_be_enabled()
        frame.locator("button.q.on").first.click()
        expect(frame.locator("#queuerun")).to_be_disabled()
        expect(frame.locator("#queuemarkposted")).to_be_disabled()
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
        expect(p.locator("main")).to_contain_text("First caption")
        click("Lập lịch")
        expect(p.locator("[role=dialog] textarea").first).to_have_value("First caption")
        expect(p.locator("[role=dialog]")).to_contain_text("B4 · video.mp4")
        click("Xem trước")
        expect(p.locator("[role=dialog] video")).to_have_count(1)
        click("Lưu nháp")
        expect(p.locator("main")).to_contain_text("Nháp")
        nav("auto")
        p.get_by_text("Chọn 1 bài đầu", exact=True).click()
        click("Xem trước lịch")
        expect(p.locator("[role=dialog]")).to_contain_text("First caption")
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
        p.locator("[role=dialog]").get_by_role("button", name="Cấu hình", exact=True).first.click()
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
        browser.close()


def main():
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        root = Path(temp)
        os.environ["FB_TOOL_HOME"] = str(root / "app")
        os.environ["FBPM_ROOT"] = str(root / "manager")
        import stories
        import news_sites

        news_sites.save([{"label": "Test", "url": "https://news.invalid"}])

        ws = stories.set_current(stories.validate_root(root / "workspace"))
        story = stories.create_story(ws, topic="Test")
        stories.update_story(
            ws,
            story["id"],
            source="https://www.facebook.com/example/posts/42",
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
            verify(port)
            deadline = time.time() + 20
            while time.time() < deadline:
                current = stories.load_story(ws, story["id"])
                if stories.input_text(ws, story["id"]) == "Offline auto B0" and current["b0"]["state"] == stories.DONE:
                    break
                time.sleep(0.25)
            assert stories.input_text(ws, story["id"]) == "Offline auto B0"
            assert stories.load_story(ws, story["id"])["b0"]["state"] == stories.DONE
            assert stories.step_text(ws, story["id"], "b1") == "First caption"
            print(
                "PASS · 19 routes, story media, draft review, batch approval, persistence, cancellation, isolated CLI"
            )
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()

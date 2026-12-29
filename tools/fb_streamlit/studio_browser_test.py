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

        expect(p.locator(".cs-metrics")).to_contain_text("1/1")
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
        nav("stories")
        frame = p.frame_locator("iframe[title*='fb_story_grid']")
        expect(frame.locator("#queuerun")).to_be_disabled()
        expect(frame.locator("#queuemarkposted")).to_be_disabled()
        expect(frame.locator("#queueerr")).to_be_disabled()
        frame.locator('button[title="Thêm vào cuối hàng đợi"]').first.click()
        expect(frame.locator("#queuerun")).to_have_text("Chạy 1")
        expect(frame.locator("#queuerun")).to_be_enabled()
        expect(frame.locator("#queuemarkposted")).to_be_enabled()
        frame.locator("button.q.on").first.click()
        expect(frame.locator("#queuerun")).to_be_disabled()
        expect(frame.locator("#queuemarkposted")).to_be_disabled()
        frame.locator("[title*='Thao tác khác']").first.click()
        frame.get_by_text("Lập lịch Facebook").first.click()
        p.get_by_text("Chữ", exact=True).last.click()
        expect(p.locator("[role=dialog] textarea").first).to_have_value("First caption")
        p.locator("[role=dialog] textarea").first.fill("Approved draft")
        click("Xem trước")
        expect(p.locator("[role=dialog]")).to_contain_text("Approved draft")
        expect(p.get_by_role("button", name="Xác nhận lịch")).to_be_disabled()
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

        ws = stories.set_current(stories.validate_root(root / "workspace"))
        story = stories.create_story(ws, topic="Test")
        stories.save_step_text(ws, story["id"], "b1", "First caption")
        manager = root / "manager"
        import io

        stories.save_video(ws, story["id"], io.BytesIO(b"fixture"))
        for name, obj in [
            (
                "pages/demo/page.json",
                {"slug": "demo", "name": "Demo", "fb_uid": "1", "url": "https://example.org/1"},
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
            """import sys
def page_meta(slug): return {}
def in_scope(meta): return True
def is_crosspost(folder,post): return False
def _validate(folder,post):
    assert post["text"]=="First caption" and post["video"].endswith("video.mp4")
    assert post["source"]=="sstorytool"
    return {}
if __name__=="__main__":
    assert sys.argv[1:] == ["snapshot"]
    print("Fixture OK")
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
            assert stories.step_text(ws, story["id"], "b1") == "First caption"
            print(
                "PASS · 19 routes, story media, draft review, batch approval, persistence, cancellation, isolated CLI"
            )
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()

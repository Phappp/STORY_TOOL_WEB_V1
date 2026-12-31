"""Follow-up batches. Only selected, unchanged Page bindings can run."""

import base64
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import studio_data as data

GROUP = "--follow-group"
MAX_WORKERS = 16
MAX_MINUTES = 1440


def profile(page):
    browser = page.get("chrome_profile") or {}
    for vendor in ("ixbrowser", "gpm"):
        if browser.get(vendor + "_id"):
            return vendor, str(browser[vendor + "_id"])
    return "chrome", ""


def binding(page):
    identity = (page["slug"], str(page["fb_uid"]), page.get("page_id"), page.get("url"), profile(page))
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:32]


def make_plan(anchor, minutes, workers, pages):
    if type(minutes) is not int or not 1 <= minutes <= MAX_MINUTES:
        raise ValueError("Chu kỳ phải từ 1 đến 1.440 phút.")
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"Chọn từ 1 đến {MAX_WORKERS} luồng.")
    if not pages or any(not p["active"] or p["slug"].startswith("-") for p in pages):
        raise ValueError("Hãy chọn Fanpage đang hoạt động.")
    targets = {p["slug"]: binding(p) for p in pages}
    return dict(anchor=anchor, minutes=minutes, workers=workers, targets=targets)


def encode(plan):
    raw = json.dumps(plan, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode(token):
    plan = json.loads(base64.urlsafe_b64decode(token))
    if not isinstance(plan, dict) or not isinstance(plan.get("targets"), dict) or not plan["targets"]:
        raise ValueError("Lịch Follow-up không hợp lệ.")
    if type(plan.get("workers")) is not int or not 1 <= plan["workers"] <= MAX_WORKERS:
        raise ValueError("Số luồng không hợp lệ.")
    return plan


def run_batch(root, plan):
    pages = data.snapshot(root, posts=False).pages
    groups = {}
    failed = []
    for slug, expected in plan["targets"].items():
        page = pages.get(slug)
        if not page or not page["active"] or binding(page) != expected:
            failed.append(slug)
            continue
        groups.setdefault(profile(page), []).append(slug)

    def scan(slugs):
        errors = []
        for slug in slugs:
            try:
                data.run(root, ["studio-follow", slug, "--scheduled"],
                         payload={"binding": plan["targets"][slug]})
            except (OSError, ValueError, subprocess.TimeoutExpired):
                errors.append(slug)
        return errors

    # A process per Page keeps FBPageManager session state isolated.
    with ThreadPoolExecutor(max_workers=plan["workers"]) as pool:
        for errors in pool.map(scan, groups.values()):
            failed.extend(errors)
    if failed:
        raise ValueError("Không quét được Fanpage: " + ", ".join(failed))

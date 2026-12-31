"""Opt-in recurring Reel slots. Only the local calendar owns the approved rules."""

import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import stories
import studio_data as data
import studio_jobs as jobs
import workspace_country as country
from studio_planning import catalog, profiles, reservations


def times(values):
    result = set()
    for value in values:
        if not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", value.strip()):
            raise ValueError("Nhập giờ theo định dạng HH:MM, ví dụ 08:30.")
        result.add(value.strip().zfill(5))
    return sorted(result)


def upcoming(hours, now):
    for offset in (0, 1):
        for hhmm in hours:
            hour, minute = map(int, hhmm.split(":"))
            dt = (now + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if now < dt <= now + timedelta(days=1):
                yield dt


def _read(path):
    file = path.with_suffix(".daily.json")
    if not file.exists():
        return {}
    doc = json.loads(file.read_text(encoding="utf8"))
    if not isinstance(doc, dict):
        raise ValueError("Không đọc được cấu hình lịch hằng ngày.")
    return doc


def _key(root, ws):
    return str(root.resolve()) + "|" + str(ws.resolve())


def current(path, root, ws):
    return _read(path).get(_key(root, ws), {})


def identity(page):
    return {**{field: page.get(field) for field in ("slug", "fb_uid", "page_id", "url")},
            "profile": jobs.profile_key(page)}


def targets(snapshot, slugs):
    groups = profiles(snapshot)
    selected = set(slugs)
    lists = [[slug for slug in group["pages"] if slug in selected] for group in groups.values()]
    if not selected or sum(map(len, lists)) != len(selected):
        raise ValueError("Chọn Fanpage đang hoạt động và cho phép Autopost.")
    return [identity(snapshot.pages[group[i]]) for i in range(max(map(len, lists)))
            for group in lists if i < len(group)]


def configure(path, root, ws, destinations, hours, ai, *, version="", enabled=True):
    hours = times(hours)
    if not hours or not destinations:
        raise ValueError("Cần ít nhất một Fanpage và một khung giờ.")
    if enabled:
        snapshot = data.snapshot(root, posts=False)
        if not ws.is_dir() or destinations != targets(snapshot, [p["slug"] for p in destinations]):
            raise ValueError("Workspace hoặc hồ sơ đã thay đổi. Vui lòng chọn lại.")
        cfg = country.get(ws)
        scopes = {p["slug"]: country.authorization(ws, p, cfg) for p in destinations}
    key = _key(root, ws)
    # Both Windows worker and Studio serialize rule changes with the calendar writer.
    with jobs.store(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rules = _read(path)
        previous = rules.get(key, {})
        if previous.get("version", "") != version:
            raise ValueError("Lịch đã thay đổi. Hãy tải lại trang.")
        rules[key] = {
            "manager": str(root.resolve()), "workspace": str(ws.resolve()),
            "version": uuid.uuid4().hex, "enabled": bool(enabled), "hours": hours,
            "destinations": destinations, "ai": bool(ai),
            "scopes": scopes if enabled else previous.get("scopes", {}),
            "since": int(time.time() // 60 + 1) * 60,
            "cursor": previous.get("cursor", 0) if previous.get("destinations") == destinations else 0,
            "last": previous.get("last", {}),
        }
        stories._write_json(path.with_suffix(".daily.json"), rules)


def linked(rule, cfg):
    return {dest["slug"] for dest in rule["destinations"]
            if country.allowed(cfg, dest)
            and rule.get("scopes", {}).get(dest["slug"]) == country.authorization(rule["workspace"], dest, cfg)}


def pick_page(rule, snapshot, reserved, stamp, eligible=None):
    groups = profiles(snapshot)
    destinations = rule["destinations"]
    quota = int(snapshot.settings.get("daily_quota", 3))
    gap = 60 * max(1, int(snapshot.settings.get("account_gap_minutes", 3)))
    day = datetime.fromtimestamp(stamp, jobs.VN).date()
    counts, busy = {}, set()
    for job in reserved:
        if job["state"] not in ("planned", "sent", "running", "review"):
            continue
        slug = job["slug"]
        if datetime.fromtimestamp(job["at"], jobs.VN).date() == day:
            counts[slug] = counts.get(slug, 0) + 1
        if abs(job["at"] - stamp) < gap:
            busy.add(str(job["owner"]))
    for offset in range(len(destinations)):
        index = (rule.get("cursor", 0) + offset) % len(destinations)
        bound = destinations[index]
        slug = bound["slug"]
        if eligible is not None and slug not in eligible:
            continue
        group = groups.get(bound["profile"])
        if not group or slug not in group["pages"] or identity(snapshot.pages[slug]) != bound:
            continue
        if str(bound["fb_uid"]) not in busy and counts.get(slug, 0) < quota:
            return index, bound, group["label"]
    return None


def _prepare(path, root, rule, stamp):
    ws = Path(rule["workspace"])
    if not ws.is_dir():
        return None, "Không tìm thấy workspace."
    cfg = country.get(ws)
    if not cfg.get("active"):
        return None, "Workspace chưa cấu hình hoặc đã tạm dừng."
    snapshot = data.snapshot(root)
    available = linked(rule, cfg)
    if not available:
        return None, "Liên kết Trang đã thay đổi. Hãy xác nhận lại lịch."
    schedule = [j for j in jobs.list_jobs(path) if j["manager"] == rule["manager"]]
    page = pick_page(rule, snapshot, reservations(snapshot, schedule), stamp, available)
    if not page:
        return None, "Không có Trang đủ quyền, hạn mức hoặc thời gian nghỉ."
    index, bound, label = page
    used = {j["digest"] for j in schedule if j["state"] in ("planned", "running", "sent", "review")}
    used.update(p.get("digest") for p in snapshot.posts if p.get("status") in ("posted", "posting"))
    for item in catalog(ws, schedule):
        if item["state"] != "ready":
            continue
        job = jobs.prepare(root, ws, item["sid"], bound["slug"], "reel", item["caption"], stamp, rule["ai"])
        if job["origin"]["binding"] != rule["scopes"][bound["slug"]]["binding"]:
            raise ValueError("Liên kết Trang đã thay đổi.")
        if job["digest"] in used:
            continue
        if (job["owner"], job["page_id"], job["url"]) != (bound["fb_uid"], bound["page_id"], bound["url"]):
            raise ValueError("Trang đã thay đổi.")
        job.update(batch_profile=bound["profile"], profile_label=label, daily_slot=True)
        rule["cursor"] = (index + 1) % len(rule["destinations"])
        return job, ""
    return None, "Không còn Reel sẵn sàng."


def claim_due(path, root, now):
    """Claim only the current local minute, once across workers and restarts."""
    stamp = int(now // 60) * 60
    clock = datetime.fromtimestamp(stamp, jobs.VN).strftime("%H:%M")
    for key, rule in _read(path).items():
        if (rule["manager"] != str(root.resolve()) or not rule["enabled"]
                or stamp < rule["since"] or clock not in rule["hours"]
                or rule["last"].get("at", 0) >= stamp):
            continue
        try:
            job, note = _prepare(path, root, rule, stamp)
        except (ValueError, OSError, stories.WorkspaceError) as exc:
            job, note = None, str(exc)
        with jobs.store(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            rules = _read(path)
            live = rules.get(key)
            if not live or live["version"] != rule["version"] or live["last"].get("at", 0) >= stamp:
                continue
            if job:
                # Fixed occurrence id protects against replay even after a partial file restore.
                job["id"] = hashlib.sha256(f"{key}|{stamp}".encode()).hexdigest()[:32]
                try:
                    jobs._write(conn, job, "planned")
                except ValueError as exc:
                    note, job = str(exc), None
                else:
                    conn.execute("UPDATE schedule SET state='running' WHERE id=?", (job["id"],))
                    live["cursor"] = rule["cursor"]
            live["last"] = {"at": stamp, "note": note, "job": job["id"] if job else ""}
            stories._write_json(path.with_suffix(".daily.json"), rules)
        if job:
            return job
    return None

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


def batch_progress(schedule, first_id):
    """Show the latest attempt for each destination, retaining the initial schedule."""
    first = next((j for j in schedule if j["id"] == first_id), None)
    if not first:
        return []
    batch_id = first.get("daily_batch")
    attempts = {j["retry_of"]: j for j in schedule if j.get("retry_of")}
    rows = [j for j in schedule if j.get("daily_batch") == batch_id] if batch_id else [first]
    return [attempts.get(j["id"], j) for j in sorted(rows, key=lambda j: j["at"])]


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


def pick_pages(rule, snapshot, reserved, stamp, eligible=None):
    """Pick one destination for every selected Fanpage at a daily slot.

    A daily slot represents a fanpage batch, not a single post. Pages that share
    one Facebook account are staggered by the configured account gap so the
    batch stays within the same slot without tripping the account rate limit.
    """
    groups = profiles(snapshot)
    destinations = rule["destinations"]
    if not destinations:
        return []
    quota = int(snapshot.settings.get("daily_quota", 3))
    gap = 60 * max(1, int(snapshot.settings.get("account_gap_minutes", 3)))
    day = datetime.fromtimestamp(stamp, jobs.VN).date()
    counts = {}
    for job in reserved:
        if job["state"] not in ("planned", "sent", "running", "review"):
            continue
        slug = job["slug"]
        if datetime.fromtimestamp(job["at"], jobs.VN).date() == day:
            counts[slug] = counts.get(slug, 0) + 1
    selected = []
    cutoff = slot_end(stamp, rule.get("hours", []))
    local = list(reserved)
    for offset in range(len(destinations)):
        index = (rule.get("cursor", 0) + offset) % len(destinations)
        bound = destinations[index]
        slug = bound["slug"]
        if eligible is not None and slug not in eligible:
            continue
        group = groups.get(bound["profile"])
        if not group or slug not in group["pages"] or identity(snapshot.pages[slug]) != bound:
            continue
        if counts.get(slug, 0) >= quota:
            continue
        candidate = stamp
        while True:
            conflicts = [
                int(item["at"])
                for item in local
                if str(item["owner"]) == str(bound["fb_uid"])
                and abs(int(item["at"]) - candidate) < gap
            ]
            if not conflicts:
                break
            candidate = ((max(conflicts) + gap + 59) // 60) * 60
        if candidate >= cutoff:
            continue
        selected.append({
            "index": index,
            "bound": bound,
            "label": group["label"],
            "at": candidate,
        })
        local.append({"state": "planned", "slug": slug, "owner": bound["fb_uid"], "at": candidate})
        counts[slug] = counts.get(slug, 0) + 1
    return selected


def pick_page(rule, snapshot, reserved, stamp, eligible=None):
    """Compatibility helper for callers that need only the first destination."""
    groups = profiles(snapshot)
    destinations = rule["destinations"]
    quota = int(snapshot.settings.get("daily_quota", 3))
    gap = 60 * max(1, int(snapshot.settings.get("account_gap_minutes", 3)))
    day = datetime.fromtimestamp(stamp, jobs.VN).date()
    counts, busy = {}, set()
    for job in reserved:
        if job["state"] not in ("planned", "sent", "running", "review"):
            continue
        if datetime.fromtimestamp(job["at"], jobs.VN).date() == day:
            counts[job["slug"]] = counts.get(job["slug"], 0) + 1
        if abs(job["at"] - stamp) < gap:
            busy.add(str(job["owner"]))
    for offset in range(len(destinations)):
        index = (rule.get("cursor", 0) + offset) % len(destinations)
        bound = destinations[index]
        slug = bound["slug"]
        group = groups.get(bound["profile"])
        if (eligible is not None and slug not in eligible) or not group:
            continue
        if slug not in group["pages"] or identity(snapshot.pages[slug]) != bound:
            continue
        if str(bound["fb_uid"]) not in busy and counts.get(slug, 0) < quota:
            return index, bound, group["label"]
    return None


def slot_end(stamp, hours):
    start = datetime.fromtimestamp(stamp, jobs.VN)
    midnight = (start + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    boundary = min(midnight, next(upcoming(sorted(hours), start), midnight))
    return int(boundary.timestamp())


def batch_deadline(stamp, hours, batch, settings):
    """Budget serial uploads separately from the mandatory post-publication rest."""
    gap = 60 * max(1, int(settings.get("account_gap_minutes", 3)))
    # The calendar runs one upload at a time, including across browser profiles.
    finish = stamp
    available = {}
    for job in sorted(batch, key=lambda item: item["at"]):
        owner = job["owner"]
        finish = max(finish, job["at"], available.get(owner, stamp)) + 300
        available[owner] = finish + gap
    return min(slot_end(stamp, hours) - 1, int(finish))


def _prepare_batch(path, root, rule, stamp):
    ws = Path(rule["workspace"])
    if not ws.is_dir():
        return None, "Không tìm thấy workspace.", rule.get("cursor", 0)
    cfg = country.get(ws)
    if not cfg.get("active"):
        return None, "Workspace chưa cấu hình hoặc đã tạm dừng.", rule.get("cursor", 0)
    snapshot = data.snapshot(root)
    available = linked(rule, cfg)
    if not available:
        return None, "Liên kết Trang đã thay đổi. Hãy xác nhận lại lịch.", rule.get("cursor", 0)
    schedule = [j for j in jobs.list_jobs(path) if j["manager"] == rule["manager"]]
    placements = pick_pages(rule, snapshot, reservations(snapshot, schedule), stamp, available)
    if not placements:
        return None, "Không có Trang đủ quyền, hạn mức hoặc thời gian nghỉ.", rule.get("cursor", 0)
    used = {j["digest"] for j in schedule if j["state"] in ("planned", "running", "sent", "review")}
    used.update(p.get("digest") for p in snapshot.posts if p.get("status") in ("posted", "posting"))
    batch = []
    for item in catalog(ws, schedule):
        if item["state"] != "ready":
            continue
        placement = placements[len(batch)] if len(batch) < len(placements) else None
        if placement is None:
            break
        bound = placement["bound"]
        job = jobs.prepare(
            root, ws, item["sid"], bound["slug"], "reel", item["caption"], placement["at"], rule["ai"]
        )
        if job["digest"] in used:
            continue
        if job["origin"]["binding"] != rule["scopes"][bound["slug"]]["binding"]:
            raise ValueError("Liên kết Trang đã thay đổi.")
        if (job["owner"], job["page_id"], job["url"]) != (bound["fb_uid"], bound["page_id"], bound["url"]):
            raise ValueError("Trang đã thay đổi.")
        job.update(
            batch_profile=bound["profile"],
            profile_label=placement["label"],
            daily_slot=True,
        )
        batch.append(job)
        used.add(job["digest"])
    if not batch:
        return None, "Không còn Reel sẵn sàng.", rule.get("cursor", 0)
    batch_id = hashlib.sha256(f"{rule['manager']}|{rule['workspace']}|{stamp}".encode()).hexdigest()[:32]
    deadline = batch_deadline(stamp, rule["hours"], batch, snapshot.settings)
    for job in batch:
        job.update(daily_batch=batch_id, daily_deadline=deadline)
    last_index = placements[len(batch) - 1]["index"]
    next_cursor = (last_index + 1) % len(rule["destinations"])
    note = "" if len(batch) == len(placements) else f"Đã xếp {len(batch)}/{len(placements)} Fanpage vì kho Reel chưa đủ."
    return batch, note, next_cursor


def _prepare(path, root, rule, stamp):
    """Compatibility helper for one-job callers."""
    result = _prepare_batch(path, root, rule, stamp)
    if not result or not result[0]:
        return None, result[1] if result else "Không còn Reel sẵn sàng."
    return result[0][0], result[1]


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
            batch, note, next_cursor = _prepare_batch(path, root, rule, stamp)
        except (ValueError, OSError, stories.WorkspaceError) as exc:
            batch, note, next_cursor = None, str(exc), rule.get("cursor", 0)
        with jobs.store(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            rules = _read(path)
            live = rules.get(key)
            if not live or live["version"] != rule["version"] or live["last"].get("at", 0) >= stamp:
                continue
            first = None
            if batch:
                written = []
                try:
                    for job in batch:
                        # Fixed occurrence ids protect against replay after a partial restore.
                        job["id"] = hashlib.sha256(
                            f"{key}|{stamp}|{job['slug']}|{job['sid']}".encode()
                        ).hexdigest()[:32]
                        jobs._write(conn, job, "planned")
                        written.append(job["id"])
                    first = min(batch, key=lambda job: job["at"])
                    if first["at"] <= now:
                        conn.execute("UPDATE schedule SET state='running' WHERE id=?", (first["id"],))
                except ValueError as exc:
                    if written:
                        conn.executemany("DELETE FROM schedule WHERE id=?", [(key,) for key in written])
                    note, first = str(exc), None
                else:
                    live["cursor"] = next_cursor
            live["last"] = {
                "at": stamp,
                "note": note,
                "job": first["id"] if first else "",
                "count": len(batch) if batch else 0,
            }
            stories._write_json(path.with_suffix(".daily.json"), rules)
        if first and first["at"] <= now:
            return first
    return None

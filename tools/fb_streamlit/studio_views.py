"""Vietnam-time Reel measurements and daily Telegram summaries."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import paths
import studio_data as data

VN = timezone(timedelta(hours=7))


def connect():
    db = sqlite3.connect(paths.data_dir() / "reel_views.sqlite3", timeout=15)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS samples(
            page TEXT, reel TEXT, at TEXT, views INTEGER, comments INTEGER,
            PRIMARY KEY(page,reel,at));
        CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY);
    """)
    return db


def stamp(value):
    if isinstance(value, str):
        t = datetime.fromisoformat(value)
    elif isinstance(value, datetime):
        t = value
    else:
        raise ValueError("Invalid timestamp")
    return (t.astimezone(VN) if t.tzinfo else t).strftime("%Y-%m-%d %H:%M:%S")


def record(db, posts):
    with db:
        for p in posts:
            f = p.get("followup") or {}
            if (p.get("source") != "sstorytool" or p.get("type") != "reel"
                    or p.get("status") != "posted" or not p.get("verified")
                    or type(f.get("views")) is not int or not f.get("last_check")):
                continue
            try:
                at = stamp(f["last_check"])
            except (AttributeError, TypeError, ValueError):
                continue
            db.execute("INSERT OR IGNORE INTO samples VALUES(?,?,?,?,?)",
                       (p["slug"], p["folder"], at, f["views"], f.get("comments")))


def summary(db, posts, pages, now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    limits = [stamp(start), stamp(now - timedelta(days=7))]
    rows = {}
    for p in posts:
        slug = p["slug"]
        if (slug not in pages or p.get("source") != "sstorytool" or p.get("type") != "reel"
                or p.get("status") != "posted" or not p.get("verified")
                or (p.get("followup") or {}).get("status") == "expired"):
            continue
        row = rows.setdefault(slug, dict(name=pages[slug]["name"], total=0, count=0,
                                         measured=0, gains=[0, 0], partial=[False, False], oldest=""))
        row["count"] += 1
        def latest(limit):
            return db.execute("SELECT at,views FROM samples WHERE page=? AND reel=? AND at<=?"
                              " ORDER BY at DESC LIMIT 1", (slug, p["folder"], limit)).fetchone()

        current = latest(stamp(now))
        if not current:
            row["partial"] = [True, True]
            continue
        at, views = current
        row["oldest"] = min(row["oldest"] or at, at)
        row["total"] += views
        row["measured"] += 1
        for i, limit in enumerate(limits):
            if at < limit:
                row["partial"][i] = True
                continue
            if p.get("posted_at") and stamp(p["posted_at"]) >= limit:
                row["gains"][i] += views
                continue
            base = latest(limit)
            if not base or datetime.fromisoformat(limit) - datetime.fromisoformat(base[0]) > timedelta(hours=2):
                row["partial"][i] = True
                continue
            row["gains"][i] += views - base[1]
    return sorted(rows.values(), key=lambda r: -r["total"])


def display(row):
    gains = ["—" if missing else f"{n:+,}".replace(",", ".")
             for n, missing in zip(row["gains"], row["partial"])]
    return {"Fanpage": row["name"], "Reel có số liệu": f'{row["measured"]}/{row["count"]}',
            "Hiện tại": f'{row["total"]:,}'.replace(",", ".") if row["measured"] else "—",
            "Hôm nay": gains[0], "7 ngày": gains[1],
            "Mốc cũ nhất": row["oldest"][:16] or "—"}


def message(rows, now, started):
    title = "Tổng kết tuần · " if now.weekday() == 6 else ""
    lines = [f"📈 {title}Reel StoryTool · {now:%d/%m %H:%M} VN",
             "Hiện tại  |  Hôm nay  |  7 ngày qua",
             "— thiếu dữ liệu · ⚠ chưa cập nhật đủ lượt này"]
    if rows and all(r["measured"] for r in rows):
        total = sum(r["total"] for r in rows)
        lines.append(f"Tổng đã đo · {len(rows)} Page · {total:,} lượt xem".replace(",", "."))
    for row in rows:
        d = display(row)
        stale = row["oldest"] < started or row["measured"] < row["count"]
        lines.append(f'{"⚠ " if stale else ""}{row["name"]} · {d["Reel có số liệu"]} Reel\n'
                     f'{d["Hiện tại"]}  |  {d["Hôm nay"]}  |  {d["7 ngày"]}')
    return "\n\n".join(lines)


def scheduled(root, plan, started, now=None):
    from studio_follow import binding

    snap = data.snapshot(root)
    pages = {k: p for k, p in snap.pages.items()
             if p["active"] and plan["targets"].get(k) == binding(p)}
    now = now or datetime.now(VN)
    with closing(connect()) as db:
        record(db, [p for p in snap.posts if p["slug"] in pages])
        if now.hour < 21:
            return
        rows = summary(db, snap.posts, pages, now)
        for offset in range(0, len(rows), 20):
            key = f'{root}|{plan["anchor"]}|{now.date()}|{offset}'
            with db:
                if db.execute("INSERT OR IGNORE INTO sent VALUES(?)", (key,)).rowcount:
                    text = message(rows[offset:offset+20], now, stamp(started))
                    data.run(root, ["tg"], payload={"message": text})

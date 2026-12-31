"""Shared inventory and Page selection for Studio and the headless scheduler."""

from datetime import datetime, timedelta

import stories
import studio_cta as cta
import studio_data as data
import studio_jobs as jobs
import workspace_country as country


def catalog(ws, schedule):
    """One inventory for the stock screen and the Reel batch picker."""
    if not ws:
        return []
    workspace = str(ws.resolve())
    cfg = country.get(ws)
    require_blog = bool(cta.choices(ws))
    used = {
        j["sid"]: j
        for j in reversed(schedule)
        if j["workspace"] == workspace and j["state"] in ("planned", "running", "review", "sent")
    }
    result = []
    for sid in stories.list_story_ids(ws):
        story = stories.load_story(ws, sid)
        state = used.get(sid, {}).get("state")
        if not state and story.get("status") == "posted":
            state = "sent"
        if not state and country.matches(cfg, story) and jobs.reel_readiness(ws, sid, story=story, require_blog=require_blog)[0]:
            state = "ready"
        result.append({
            "sid": sid,
            "origin": story.get("origin", {}),
            "state": state or "incomplete",
            "caption": stories.step_text(ws, sid, "b1").strip() if state == "ready" else "",
            "blog": cta.blog_link(story),
        })
    return result


def profiles(snapshot, cfg=None):
    groups = {}
    for slug, page in snapshot.pages.items():
        if cfg is not None and not country.allowed(cfg, page):
            continue
        if not page["active"] or page.get("autopost") is False or page.get("publish_block_reason"):
            continue
        account = snapshot.accounts[page["fb_uid"]]
        key = jobs.profile_key(page)
        browser, number = key.split(":", 1)
        if account.get("browser") == "ixbrowser" or browser == "ixbrowser":
            if browser != "ixbrowser" or str(account.get("ixbrowser_id")) != number:
                continue
        name = account.get("fb_name") or account.get("profile_name") or str(page["fb_uid"])
        provider = {"ixbrowser": "ixBrowser", "gpm": "GPM", "account": "Facebook"}[browser]
        label = f"{name} · {provider} #{number}"
        group = groups.setdefault(key, {"label": label, "pages": []})
        group["pages"].append(slug)
    return groups


def reservations(snapshot, schedule):
    """Count manager posts, replacing any matching Studio reservation with its real time."""
    posted = {}
    for post in snapshot.posts:
        if post.get("status") not in ("posted", "posting"):
            continue
        try:
            stamp = datetime.strptime(data.post_time(post)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        page = snapshot.pages[post["slug"]]
        posted[post["folder"], post["slug"]] = {
            "slug": post["slug"], "owner": page["fb_uid"], "state": "sent",
            "at": int(stamp.replace(tzinfo=jobs.VN).timestamp()),
        }
    return list(posted.values()) + [
        j for j in schedule if ("studio-" + j["id"], j["slug"]) not in posted
    ]


def slots(start, interval, pages, count, quota, gap, schedule):
    """Interleave profiles, then rotate pages. Pick the first available destination."""
    if not pages or interval < 1 or quota < 1:
        return
    groups = {}
    for page in pages:
        groups.setdefault(jobs.profile_key(page), []).append(page)
    counts, by_owner = {}, {}
    occupied = set()

    def reserve(slug, owner, dt):
        key = (slug, dt.date())
        counts[key] = counts.get(key, 0) + 1
        by_owner.setdefault(str(owner), []).append(dt)
        occupied.add(dt.replace(second=0, microsecond=0))

    for job in schedule:
        if job["state"] in ("planned", "running", "sent", "review"):
            reserve(job["slug"], job["owner"], datetime.fromtimestamp(job["at"], jobs.VN))

    # Start each profile with its least-used pages, including earlier batches today.
    for group in groups.values():
        group.sort(key=lambda page: counts.get((page["slug"], start.date()), 0))
    order = [group[i] for i in range(max(map(len, groups.values())))
             for group in groups.values() if i < len(group)]

    def available(page, dt):
        while True:
            if counts.get((page["slug"], dt.date()), 0) >= quota:
                dt = datetime.combine(dt.date() + timedelta(days=1), start.timetz())
            elif dt in occupied or any(
                abs((dt - other).total_seconds()) < max(1, gap) * 60
                for other in by_owner.get(str(page["fb_uid"]), ())
            ):
                dt += timedelta(minutes=1)
            else:
                return dt

    cursor = start
    for _ in range(count):
        stamp, index = min((available(page, cursor), i) for i, page in enumerate(order))
        page = order.pop(index)
        order.append(page)
        reserve(page["slug"], page["fb_uid"], stamp)
        yield page["slug"], int(stamp.timestamp())
        cursor = stamp + timedelta(minutes=interval)

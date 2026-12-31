"""Dispatch only StoryTool snapshots through the manager's Page browser or Page API."""

import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import studio_data as data
import studio_graph
import studio_jobs as jobs


def limits(s, job, now):
    today = now.strftime("%Y-%m-%d")
    count = 0
    gap = timedelta(minutes=s.settings.get("account_gap_minutes", 3))
    for p in s.posts:
        same = p["slug"] == job["slug"]
        if p.get("status") not in ("posted", "posting"):
            continue
        stamp = data.post_time(p)
        if same and stamp.startswith(today):
            count += 1
        if (
            s.pages[p["slug"]]["fb_uid"] == job["owner"]
            and p.get("posted_at")
            and datetime.strptime(p["posted_at"][:19], "%Y-%m-%d %H:%M:%S") + gap > now
        ):
            raise ValueError("Khoảng nghỉ tài khoản.")
        if p.get("digest") == job["digest"] and not (same and job.get("repost") and p.get("verified")):
            raise ValueError("Nội dung trùng.")
    if count >= s.settings.get("daily_quota", 3):
        raise ValueError("Hết hạn mức.")


def account_gap_wait(s, job, now):
    """Return seconds until this account can receive the next daily Reel."""
    gap = timedelta(minutes=s.settings.get("account_gap_minutes", 3))
    latest = None
    for post in s.posts:
        if post.get("status") not in ("posted", "posting") or not post.get("posted_at"):
            continue
        page = s.pages.get(post.get("slug"))
        if not page or str(page.get("fb_uid")) != str(job["owner"]):
            continue
        try:
            stamp = datetime.strptime(post["posted_at"][:19], "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            continue
        latest = stamp if latest is None or stamp > latest else latest
    if latest is None:
        return 0.0
    return max(0.0, (latest + gap - now).total_seconds())


def prepare(fbpm, root, job):
    jobs.check(root, job)
    slug = job["slug"]
    if job.get("kind") != "reel":
        raise ValueError("StoryTool chỉ chuyển B4 sang Facebook Reel.")
    meta = fbpm.page_meta(slug)
    folder = root / "pages" / slug / "posts" / ("studio-" + job["id"])
    post = {
        "type": "reel" if job["kind"] == "reel" else "feed",
        "source": "sstorytool",
        "story_id": job["sid"],
        "workspace": job["workspace"],
        "origin": job["origin"],
        "digest": job["digest"],
        "text": job["caption"],
        "ai_generated": job["ai"],
        "page_id": job["page_id"],
    }
    if job["kind"] == "reel":
        post["video"] = job["media"]
        post["followup"] = {
            "origin": job["origin"],
            "status": "waiting" if job["comment"] else "metrics",
            "ep2_text": job["comment"],
            "full_url": job["link"],
        }
    elif job["kind"] == "photo":
        post["media"] = [job["media"]]
    if job.get("repost"):
        post["repost_root"] = job["repost"]
    if (
        folder.exists()
        or folder.resolve().parent.parent != (root / "pages" / slug).resolve()
        or not fbpm.in_scope(meta)
        or meta.get("publish_block_reason")
        or fbpm.is_crosspost(folder, post)
        or post.get("publish_block_reason")
    ):
        raise ValueError("Trang hoặc bài bị chặn.")
    params = fbpm._validate(folder, post)
    return folder, post, params


def dispatch(fbpm, root, job):
    slug = job["slug"]
    meta = fbpm.page_meta(slug)
    cp = meta.get("chrome_profile") or {}
    worker = job["owner"] if cp.get("gpm_id") or cp.get("ixbrowser_id") else "chrome"
    with fbpm.queue_lock(f"cycle-{worker}", "content-studio"):
        with fbpm.queue_lock("category", slug):
            try:
                folder, post, params = prepare(fbpm, root, job)
                s = data.snapshot(root)
                deadline = float(job.get("daily_deadline", job["at"] + 60))
                if time.time() > deadline:
                    sys.exit("STUDIO_EXPIRED")
                if time.time() < job["at"]:
                    raise ValueError("Chưa đến giờ.")
                try:
                    limits(s, job, datetime.now())
                except ValueError as exc:
                    if not (job.get("daily_slot") and str(exc) == "Khoảng nghỉ tài khoản."):
                        raise
                    wait = account_gap_wait(s, job, datetime.now())
                    if time.time() + wait > deadline:
                        sys.exit("STUDIO_REST_EXPIRED")
                    time.sleep(wait + 0.05)
                    s = data.snapshot(root)
                    limits(s, job, datetime.now())
                if time.time() > deadline:
                    sys.exit("STUDIO_EXPIRED")
                if job["kind"] == "reel":
                    params.update(
                        fbpm._target(slug),
                        action="post",
                        text=post["text"],
                        marker=fbpm.marker_of(post["text"]),
                        ai_label=job["ai"],
                        dry_run=False,
                        need=fbpm.caption_rank(slug, folder, post)["need"],
                    )
                    if job["comment"]:
                        params["first_comment"] = job["comment"]
                    if s.settings.get("bulk_warmup", True) and fbpm.WARMUP_VIDEO.exists():
                        params["bulk_warmup"] = str(fbpm.WARMUP_VIDEO.resolve())
                folder.mkdir(parents=True, exist_ok=False)
            except (ValueError, OSError):
                sys.exit("STUDIO_BLOCKED")
            fbpm.set_status(folder, post, "posting")
        try:
            if job["kind"] == "reel":
                with fbpm.gpm_session():
                    r = fbpm.harness(params, profile=fbpm.profile_of(slug))
                fbpm._remember_page_id(slug, r)
                if r.get("first_comment_done"):
                    post["followup"]["ep2_commented_at"] = fbpm.now()
                    if not job["link"]:
                        post["followup"]["status"] = "metrics"
            else:

                def persist(result):
                    post.update(
                        graph_id=result.get("post_id") or result.get("id"), object_id=result.get("id")
                    )
                    fbpm.write_json(folder / "post.json", post)

                r = studio_graph.publish(job, persist)
        except Exception as e:
            fbpm.log(slug, folder.name, post["type"], "post", "review", type(e).__name__)
            if job["kind"] == "reel":
                fbpm.handle_error(slug, str(e))
            raise
        fbpm.set_status(
            folder,
            post,
            "posted",
            posted_at=fbpm.now(),
            verified=r.get("verified", False),
            url=r.get("url"),
            ai_label=r.get("ai_label"),
            live_text=post["text"],
        )
        fbpm.log(slug, folder.name, post["type"], "post", "posted", r.get("url") or "")
        from notify import posted

        posted(meta, folder.name, r.get("url"), title=job["sid"])
        if str(r.get("first_comment_error")).startswith("CHECKPOINT"):
            fbpm.handle_error(slug, r["first_comment_error"])


def main():
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root / "tools"))
    import fbpm

    job = json.load(sys.stdin)
    if sys.argv[1:] == ["check"]:
        try:
            prepare(fbpm, root, job)
        except (ValueError, OSError):
            sys.exit("STUDIO_BLOCKED")
    elif len(sys.argv) == 3 and sys.argv[1] == "post":
        if not jobs.approved(Path(sys.argv[2]), job):
            sys.exit("STUDIO_BLOCKED")
        dispatch(fbpm, root, job)
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()

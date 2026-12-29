"""One-shot validation and submission in the FBPageManager interpreter context."""

import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path


def identify_series(video, used):
    manifest = json.loads((video.parent / "manifest.json").read_text(encoding="utf-8-sig"))
    category = manifest.get("category") or video.parent.parent.name
    key = f"local:{category}/{video.parent.name}"
    uid = str(manifest.get("run_id") or "").upper()
    if key in used or uid and "uid:" + uid in used:
        raise ValueError("Bộ đã dùng.")
    return key


def main():
    import studio_jobs as jobs

    root = Path.cwd().resolve()
    sys.path.insert(0, str(root / "tools"))
    import autopost
    import fbpm

    job = json.load(sys.stdin)
    jobs.check(root, job)
    slug = job["slug"]
    name = "studio-" + job["id"]
    folder = root / "pages" / slug / "posts" / name
    post = {
        "type": "reel",
        "status": "ready",
        "source": "sstorytool",
        "text": job["caption"],
        "video": job["source"],
        "ai_generated": job["ai"],
        "history": [{"at": fbpm.now(), "status": "ready"}],
    }
    if (
        not folder.resolve().is_relative_to((root / "pages" / slug).resolve())
        or not fbpm.in_scope(fbpm.page_meta(slug))
        or fbpm.publish_block_reason(folder, post)
    ):
        sys.exit("STUDIO_BLOCKED")
    fbpm._validate(folder, post)
    video = Path(job["source"])
    try:
        post["series"] = identify_series(video, autopost.used_series())
    except (ValueError, OSError):
        sys.exit("STUDIO_BLOCKED")
    if sys.argv[1:] != ["post"]:
        return
    owner = autopost._worker_key(fbpm.page_meta(slug))
    with fbpm.queue_lock(f"cycle-{owner}", "content-studio"):
        with fbpm.queue_lock("category", slug):
            try:
                jobs.check(root, job)
                identify_series(video, autopost.used_series())
            except (ValueError, OSError):
                sys.exit("STUDIO_BLOCKED")
            cfg = autopost.settings()
            last = autopost.last_post_of_account(job["owner"])
            if (
                not job["at"] <= time.time() <= job["at"] + 60
                or autopost.posted_today(slug) >= cfg["daily_quota"]
                or (last and datetime.now() < last + timedelta(minutes=cfg["account_gap_minutes"]))
                or fbpm.publish_block_reason(folder, post)
            ):
                sys.exit("STUDIO_BLOCKED")
            folder.mkdir(parents=True, exist_ok=False)
            fbpm.write_json(folder / "post.json", post)
        with fbpm.gpm_session():
            fbpm.post_one(slug, name)


if __name__ == "__main__":
    main()

"""Fixed manager actions. Telegram secrets and text arrive on stdin only."""

import json
import sys
import tempfile
from html import escape
from pathlib import Path
from types import SimpleNamespace

import studio_data as data
import studio_graph as graph


def page_action(fbpm, root, cmd, slug, name, payload):
    meta = data.page(root, slug)
    folder = root / "pages" / slug / "posts" / name
    post = data.story_post(root, slug, name)
    if not fbpm.in_scope(meta) or post["type"] != "feed" or post["page_id"] != meta.get("page_id"):
        raise ValueError("Sai Trang hoặc định dạng.")
    page = str(meta["page_id"])
    key = post["graph_id"]
    with graph.api(page) as client:
        graph.identity(client, page)
        verified = graph.verify(client, page, key)
        if cmd == "page-verify":
            fbpm.set_status(
                folder, post, "posted", posted_at=post.get("posted_at") or fbpm.now(), **verified
            )
        elif post.get("status") != "posted" or not post.get("verified"):
            raise ValueError("Cần xác minh bài trước.")
        elif cmd == "page-delete":
            if client.delete(key).raise_for_status().json().get("success") is not True:
                raise ValueError("Không xác nhận được kết quả.")
            fbpm.set_status(folder, post, "deleted", deleted_at=fbpm.now())
        elif cmd == "page-edit" and payload["message"].strip() and not post.get("media"):
            text = payload["message"].strip()
            if (
                client.post(key, data={"message": text}).raise_for_status().json().get("success")
                is not True
            ):
                raise ValueError("Không xác nhận được kết quả.")
            fbpm.set_status(folder, post, "posted", text=text, live_text=text, edited_at=fbpm.now())
        else:
            raise ValueError("Thao tác không hợp lệ.")
    fbpm.log(slug, name, "feed", cmd, post["status"])


def follow(fbpm, autopost, root, slug, dry):
    page = data.page(root, slug)
    if not fbpm.in_scope(page):
        raise ValueError("Trang ngoài phạm vi.")
    with fbpm.queue_lock("cycle-" + str(autopost._worker_key(page)), "followup"), fbpm.gpm_session():
        meta = fbpm.page_meta(slug)
        if data.page(root, slug)["fb_uid"] != page["fb_uid"] or not fbpm.in_scope(meta):
            raise ValueError("Tài khoản quản lý đã thay đổi.")
        entries = {}
        items = []
        for d, p in autopost.tracked_posts(slug):
            if p.get("source") != "sstorytool" or not p.get("verified") or p["type"] != "reel":
                continue
            if data.story_post(root, slug, d.name) != p:
                raise ValueError("Bài đã thay đổi.")
            f = p["followup"]
            if f.get("status") == "waiting":
                item = autopost.followup_item(d, p)
                # The preview approves the literal URL, never a manager-wide caption template.
                item["link"] = f.get("full_url") or None
            else:
                item = {
                    "key": d.name,
                    "marker": fbpm.live_marker(p),
                    "read_only": True,
                    "own_comments": sum(
                        bool(f.get(k))
                        for k in ("ep2_commented_at", "link_commented_at", "link_replied_at")
                    ),
                    "ep2_done": True,
                    "link_done": True,
                    "reply_done": True,
                    "nth": fbpm.caption_rank(slug, d, p)["nth"],
                }
            entries[d.name] = (d, p, item)
            items.append(item)
        if not items:
            print("Không có Reel cần theo dõi.")
            return
        try:
            r = fbpm.harness(
                {
                    "action": "followup",
                    **fbpm._target(slug),
                    "items": items,
                    "threshold": autopost.settings()["followup_threshold"],
                    "dry_run": dry,
                },
                profile=fbpm.profile_of(slug),
            )
        except Exception as e:
            if not dry:
                fbpm.handle_error(slug, str(e))
            raise
        for res in r["items"]:
            d, p, item = entries[res["key"]]
            print(
                p["story_id"],
                res.get("views"),
                res.get("comments"),
                "·",
                res.get("error") or ("OK" if res.get("found") else "Chưa thấy"),
            )
            if dry:
                continue
            if res.get("found"):
                p["followup"].update(
                    last_check=fbpm.now(), views=res.get("views"), comments=res.get("comments")
                )
            if not item.get("read_only"):
                if not p["followup"].get("full_url"):
                    res.pop("no_link", None)
                autopost.followup_result(meta, d, p, res, r.get("fatal"))
                if p["followup"].get("ep2_commented_at") and not p["followup"].get("full_url"):
                    p["followup"]["status"] = "metrics"
            fbpm.write_json(d / "post.json", p)
        if r.get("fatal"):
            if not dry:
                fbpm.handle_error(slug, r["fatal"])
            sys.exit(1)


def main():
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root / "tools"))
    import fbpm

    cmd, *args = sys.argv[1:]
    if cmd.startswith("page-"):
        page_action(fbpm, root, cmd, *args, json.load(sys.stdin) if cmd == "page-edit" else None)
        return
    import autopost

    if cmd == "telegram":
        autopost.cmd_telegram(SimpleNamespace(**json.load(sys.stdin)))
    elif cmd == "tg":
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "message.txt"
            file.write_text(escape(json.load(sys.stdin)["message"]), encoding="utf8")
            autopost.cmd_tg(SimpleNamespace(file=str(file)))
    elif cmd == "studio-follow":
        follow(fbpm, autopost, root, args[0], "--dry-run" in args)
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()

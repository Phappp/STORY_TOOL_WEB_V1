"""Fixed manager actions. Telegram secrets and text arrive on stdin only."""

import json
import re
import shutil
import sys
import tempfile
from contextlib import ExitStack
from html import escape
from pathlib import Path
from types import SimpleNamespace

import studio_data as data
import studio_graph as graph
import workspace_country as country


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


def follow(fbpm, autopost, root, slug, dry, expected=None):
    page = data.page(root, slug)
    if not fbpm.in_scope(page):
        raise ValueError("Trang ngoài phạm vi.")
    with fbpm.queue_lock("cycle-" + str(autopost._worker_key(page)), "followup"), fbpm.gpm_session():
        meta = fbpm.page_meta(slug)
        current = data.page(root, slug)
        if expected is not None:
            from studio_follow import binding

            if binding(current) != expected or binding(page) != expected:
                raise ValueError("Liên kết Fanpage đã đổi. Hãy cập nhật lịch Follow-up.")
        if current["fb_uid"] != page["fb_uid"] or not fbpm.in_scope(meta):
            raise ValueError("Tài khoản quản lý đã thay đổi.")
        entries = {}
        items = []
        for d, p in autopost.tracked_posts(slug):
            if p.get("source") != "sstorytool" or not p.get("verified") or p["type"] != "reel":
                continue
            if data.story_post(root, slug, d.name) != p:
                raise ValueError("Bài đã thay đổi.")
            f = p["followup"]
            if f.get("status") == "waiting" and country.post_allowed(p, page):
                item = autopost.followup_item(d, p)
                if f.get("ep2_text") and not item.get("ep2_done"):
                    item["ep2"] = f["ep2_text"]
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
        if not dry:
            from contextlib import closing
            import studio_views

            with closing(studio_views.connect()) as db:
                studio_views.record(db, [dict(post, slug=slug, folder=folder.name)
                                         for folder, post, _ in entries.values()])
        if r.get("fatal"):
            if not dry:
                fbpm.handle_error(slug, r["fatal"])
            sys.exit(1)


def replace_json(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def remove_selection(fbpm, root, cmd, key, payload):
    """Revoke one Page or all selections for a removed account. Keep Page history."""
    import studio_jobs as jobs

    profiles = root / "config/profiles.json"
    allowlist = root / "config/page-allowlist.json"
    calendar = Path(payload["calendar"])
    single_page = cmd == "remove-fanpage"
    with fbpm.queue_lock("profiles", cmd), ExitStack() as stack:
        if calendar.is_file():
            db = stack.enter_context(jobs.store(calendar))
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute(
                """SELECT 1 FROM schedule WHERE state IN ('planned', 'running')
                   AND json_extract(body, '$.manager')=?
                   AND CAST(json_extract(body, ?) AS TEXT)=? LIMIT 1""",
                (str(root), "$.slug" if single_page else "$.owner", key),
            ).fetchone()
            if pending:
                sys.exit("ACCOUNT_BUSY")
        allowed = json.loads(allowlist.read_text(encoding="utf-8-sig"))
        if data.account_version(root) != payload["version"]:
            sys.exit("ACCOUNT_CHANGED")
        if single_page:
            page = data.snapshot(root, posts=False).pages.get(key)
            if (
                not page
                or not page["active"]
                or allowed.get(key) != payload["owner"]
                or page.get("page_id") != payload["page_id"]
            ):
                sys.exit("ACCOUNT_CHANGED")
            del allowed[key]
            replace_json(allowlist, allowed)
            return
        uid = key
        config = data.read(profiles)
        accounts = config["accounts"]
        keep = [a for a in accounts if str(a["fb_uid"]) != uid]
        if len(keep) != len(accounts) - 1:
            sys.exit("ACCOUNT_CHANGED")
        remaining = {slug: owner for slug, owner in allowed.items() if str(owner) != uid}
        if remaining != allowed:
            replace_json(allowlist, remaining)
        try:
            replace_json(profiles, dict(config, accounts=keep, updated_at=fbpm.now()))
        except Exception:
            if remaining != allowed:
                replace_json(allowlist, allowed)
            raise


def remove_fanpages(fbpm, root, payload):
    """Move selected inactive Page folders to recoverable trash and remove their selections."""
    import studio_jobs as jobs

    slugs = list(dict.fromkeys(str(slug) for slug in payload.get("slugs") or []))
    if not slugs:
        sys.exit("NO_PAGES")
    pages_path = root / "pages"
    allowlist_path = root / "config/page-allowlist.json"
    calendar = Path(payload["calendar"])
    expected = payload.get("pages") or {}
    with fbpm.queue_lock("profiles", "remove-fanpages"), ExitStack() as stack:
        if data.account_version(root) != payload["version"]:
            sys.exit("ACCOUNT_CHANGED")
        state = data.snapshot(root, posts=False)
        sources = []
        for slug in slugs:
            meta = state.pages.get(slug)
            wanted = expected.get(slug) or {}
            source = pages_path / slug
            if (
                not meta
                or meta["active"]
                or str(meta.get("fb_uid")) != str(wanted.get("fb_uid"))
                or str(meta.get("page_id")) != str(wanted.get("page_id"))
                or source.resolve().parent != pages_path.resolve()
                or not source.is_dir()
            ):
                sys.exit("ACCOUNT_CHANGED")
            sources.append((slug, source))
        if calendar.is_file():
            db = stack.enter_context(jobs.store(calendar))
            db.execute("BEGIN IMMEDIATE")
            marks = ",".join("?" for _ in slugs)
            pending = db.execute(
                f"""SELECT 1 FROM schedule WHERE state IN ('planned', 'running')
                    AND json_extract(body, '$.manager')=?
                    AND json_extract(body, '$.slug') IN ({marks}) LIMIT 1""",
                (str(root), *slugs),
            ).fetchone()
            if pending:
                sys.exit("ACCOUNT_BUSY")
        allowed = json.loads(allowlist_path.read_text(encoding="utf-8-sig"))
        stamp = re.sub(r"[^0-9]+", "", fbpm.now()) or "removed"
        trash = root / ".trash" / "removed-pages"
        trash.mkdir(parents=True, exist_ok=True)
        moved = []
        try:
            for slug, source in sources:
                destination = trash / f"{stamp}-{slug}"
                suffix = 1
                while destination.exists():
                    destination = trash / f"{stamp}-{slug}-{suffix}"
                    suffix += 1
                shutil.move(str(source), str(destination))
                moved.append((source, destination))
            replace_json(allowlist_path, {k: v for k, v in allowed.items() if k not in slugs})
        except Exception:
            for source, destination in reversed(moved):
                if destination.exists() and not source.exists():
                    shutil.move(str(destination), str(source))
            raise
        print(f"Đã gỡ {len(slugs)} Fanpage khỏi tool; dữ liệu được lưu trong .trash/removed-pages")


def main():
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root / "tools"))
    import fbpm

    cmd, *args = sys.argv[1:]
    if cmd == "brand":
        import page_brand
        payload = json.load(sys.stdin)
        return page_brand.execute(fbpm, payload["ws"], *args, payload)
    if cmd in ("remove-account", "remove-fanpage"):
        remove_selection(fbpm, root, cmd, args[0], json.load(sys.stdin))
        return
    if cmd == "remove-fanpages":
        remove_fanpages(fbpm, root, json.load(sys.stdin))
        return
    if cmd == "ix-profiles":
        # Reuse the manager's loopback-only API and lock. Never open a browser here.
        profiles = fbpm.ix_client().profiles()
        print(json.dumps([{"id": p["id"], "name": p["name"]} for p in profiles]))
        return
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
        expected = json.load(sys.stdin)["binding"] if "--scheduled" in args else None
        follow(fbpm, autopost, root, args[0], "--dry-run" in args, expected)
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()

"""Advance eligible stories from their durable outputs, one stage at a time."""

import logging
import time
from collections import Counter
from contextlib import closing

import db
import grid_actions as ga
import grid_b5
import grid_runner as gr
import news_runner as news
import providers
import stories
import workspace_country as country


def enabled(root):
    return ga.pipeline_enabled(ga.load_prefs(root))


def draft_scope(root, workspace):
    # A copied folder must not start publishing under a different workspace.
    return {"root": str(root.resolve()), "workspace_id": workspace.get("workspace_id", ""),
            "country": workspace.get("country", "")}


@stories.serialized
def enable_drafts(root, version):
    workspace = country.get(root)
    if (stories.current() != root or not workspace.get("active", True)
            or not enabled(root) or version != grid_b5.config(root).get("version", "")):
        return "Workspace hoặc website đã thay đổi. Hãy kiểm tra lại."
    prefs = ga.load_prefs(root)
    prefs["auto_drafts"] = draft_scope(root, workspace)
    return ga.save_prefs(root, prefs)


def candidate(story):
    return bool(
        story.get("created_at")
        and "queued" not in story
        and not story.get("auto_run")
        and not story.get("auto_attempts")
        and not story.get("link")
        and not story.get("web_publish")
        and not story.get("_corrupt")
        and story.get("status") == "draft"
    )


@stories.serialized
def enroll(root, sid, created_at=None):
    """Enroll an eligible draft once, never a removed or replaced story."""
    story = stories.load_story(root, sid)
    if not candidate(story) or (created_at is not None and story["created_at"] != created_at):
        return False
    if created_at is not None:
        workspace = country.get(root)
        prefs = ga.load_prefs(root)
        if (stories.current() != root or not workspace.get("active", True)
                or not ga.pipeline_enabled(prefs) or not country.matches(workspace, story)
                or prefs.get("auto_drafts") != draft_scope(root, workspace)):
            return False
    token = time.time()
    stories.update_story(root, sid, queued=True, queued_at=token, auto_run=token)
    return True


def active(story):
    return bool(
        story.get("auto_run")
        and story.get("auto_run") == story.get("queued_at")
        and story.get("status") == "draft"
        and not story.get("_corrupt")
        and grid_b5.eligible(story)
    )


def next_steps(root, sid, story):
    block = story.get("b0") or {}
    if (
        block.get("pending")
        or block.get("state") == stories.RUNNING
        or not stories.input_text(root, sid).strip()
    ):
        return ["b0"]
    folder = root / sid
    states = {s: stories.step_state(story, folder, s) for s in stories.STEPS}
    if states["b1"] != stories.DONE:
        return ["b1"]
    missing = [s for s in ("b2", "b3") if states[s] != stories.DONE]
    return missing or (["b4"] if stories.video_state(story, folder) != stories.DONE else ["b5"])


def blocked(root, sid, story, step):
    if step in story.get("auto_attempts", {}):
        return True
    if step in stories.STEPS:
        return stories.step_state(story, root / sid, step) != stories.PENDING
    return step == "b4" and stories.video_state(story, root / sid) != stories.PENDING


@stories.serialized
def claim(root, event):
    """Revalidate after waiting for a slot. Never replay a paid/uncertain attempt on restart."""
    sid = event["id"]
    token, step = event["auto_run"]
    if stories.current() != root or not enabled(root):
        return False
    story = stories.load_story(root, sid)
    if not active(story) or token != story["auto_run"] or step not in next_steps(root, sid, story):
        return False
    if blocked(root, sid, story, step):
        return False
    if step == "b5" and (
        event["ticket"].epoch != news.RUNNER.cancel_epoch
        or event["ticket"].version != grid_b5.config(root).get("version")
    ):
        return False
    attempts = dict(story.get("auto_attempts", {}))
    attempts[step] = time.time()
    stories.update_story(root, sid, auto_attempts=attempts)
    return True


# Only an explicit CLI quota rejection is safe to resubmit. A timeout, refusal,
# missing output or interrupted publication still requires review.
_quota_checks = {}


def quota_denied(story, step):
    block = story.get(step) or {}
    return (step in stories.STEPS and step in (story.get("auto_attempts") or {})
            and block.get("state") == stories.ERROR
            and str(block.get("detail", "")).startswith("Codex CLI đã hết hạn mức."))


def quota_until(name, failed_at):
    now = time.time()
    checked, due = _quota_checks.get(name, (0, 0))
    if due > now and failed_at <= checked:
        return due
    usage = providers.codex_usage(home=providers.codex_home_for(name))
    windows = usage.get("windows") or []
    limits = [w for w in windows if w["used"] >= 100]
    if (usage.get("source") == "LIVE" and windows and not limits and not usage.get("reached")
            and usage.get("ordinary_allowed") is not False and now >= failed_at + 60):
        return 0
    resets = [w["resets_at"] for w in limits if isinstance(w.get("resets_at"), (float, int))]
    due = max(resets, default=0) + 10
    if due <= now or usage.get("source") != "LIVE":
        due = now + 300
    _quota_checks[name] = (now, due)
    return due


@stories.serialized
def _release_denial(root, sid, previous, step):
    story = stories.load_story(root, sid)
    if (not active(story) or not enabled(root) or stories.current() != root
            or previous["auto_run"] != story["auto_run"] or previous[step] != story[step]
            or not quota_denied(story, step) or stories.step_state(story, root / sid, step) != stories.ERROR
            or (story[step].get("file_fp") or "")):
        return story
    attempts = dict(story["auto_attempts"])
    del attempts[step]
    block = dict(story[step], state=stories.PENDING, detail="")
    return stories.update_story(root, sid, auto_attempts=attempts, **{step: block})


def tick(root, ids, runner):
    workspace = country.get(root)
    if not workspace.get("active", True):
        return {}
    snap = runner.snapshot()
    if snap["paused"] or not enabled(root) or stories.current() != root:
        return {}
    busy = snap["flow_by_root"].get(str(root), {})
    with closing(db.connect()) as conn:
        ctx = ga.build_ctx(conn, root)
    names = {p["name"] for p in ctx.providers.values()}
    setup = ga.audio_setup(root)
    cfg = grid_b5.config(root)
    needs = {}
    for step in stories.STEPS:
        if not ctx.presets:
            needs[step] = "Tạo preset"
        elif not ctx.defaults.get(step) or not set(ctx.defaults[step]) <= names:
            needs[step] = "Chọn provider"
    if not ga.audio_ok(setup):
        needs["b4"] = "Chọn bộ âm thanh" if setup["ffmpeg"]["found"] else "Thiếu FFmpeg"
    if not cfg.get("automatic"):
        needs["b5"] = "Xác nhận website" if cfg else "Chọn website"
    elif reason := grid_b5.unavailable(cfg):
        needs["b5"] = reason
    counts, waiting = Counter(), Counter()
    # Limit outstanding work. The dispatcher resolves a provider for every pending AI task.
    capacity = Counter({s: max(2, len(names) * 2) for s in stories.STEPS})
    capacity.update(b4=2, b5=1)
    for flow in busy.values():
        capacity.subtract(flow.keys())
    records, denied = {}, {}
    for sid in ids:
        try:
            story = stories.load_story(root, sid)
            if not active(story) or not country.matches(workspace, story):
                continue
            records[sid] = story
            for step in stories.STEPS:
                if quota_denied(story, step) and stories.step_state(story, root / sid, step) == stories.ERROR:
                    name = story[step].get("provider")
                    if name in names:
                        denied[name] = max(denied.get(name, 0), float(story[step].get("updated_at", 0)))
        except (OSError, ValueError, stories.WorkspaceError, TypeError, AttributeError):
            waiting["Kiểm tra dữ liệu"] += 1
    cooldowns = {name: quota_until(name, stamp) for name, stamp in denied.items()}
    for sid, story in records.items():
        try:
            if sid in busy or sid in snap["inline"]:
                counts.update(busy.get(sid, {}).keys())
                continue
            steps = next_steps(root, sid, story)
            ready, tickets = [], {}
            for step in steps:
                if step in stories.STEPS:
                    pool = ga.provider_pool(ctx, story, step)
                    delayed = next((p for p in pool if cooldowns.get(p)), None)
                    if delayed:
                        when = time.strftime("%d/%m %H:%M", time.localtime(cooldowns[delayed]))
                        waiting[f"{delayed} · Kiểm tra lại hạn mức lúc {when}"] += 1
                        continue
                    if quota_denied(story, step) and cooldowns.get(story[step].get("provider")) == 0:
                        story = _release_denial(root, sid, story, step)
                if step == "b0":
                    waiting["Chờ nguồn B0"] += 1
                elif blocked(root, sid, story, step):
                    waiting[f"Kiểm tra {step.upper()}"] += 1
                elif step in stories.STEPS:
                    if ga.preset_for(ctx, story) is None:
                        waiting["Tạo preset"] += 1
                    elif not pool or not set(pool) <= names:
                        waiting[f"Chọn provider {step.upper()}"] += 1
                    else:
                        ready.append(step)
                elif step in needs:
                    waiting[needs[step]] += 1
                elif step == "b4":
                    if ga.b4_skip_reason(root, sid, setup):
                        waiting["Kiểm tra video B4"] += 1
                    else:
                        ready.append(step)
                elif news.RUNNER.snapshot()["login"].get("state") in ("opening", "open"):
                    waiting["Đóng cửa sổ đăng nhập"] += 1
                else:
                    tickets = grid_b5.plan(root, [sid], cfg["version"], automatic=True)
                    if sid in tickets:
                        ready.append(step)
            ready = [key for key in ready if capacity[key] > 0]
            if ready:
                runner.submit(
                    gr.Job(
                        {},
                        root,
                        ids=[sid],
                        steps=ready,
                        name=f"Tự động · {sid}",
                        b5=tickets,
                        auto_run=story["auto_run"],
                    )
                )
                counts.update(ready)
                capacity.subtract(ready)
        except (OSError, ValueError, stories.WorkspaceError, TypeError, AttributeError):
            logging.getLogger(__name__).exception("Could not advance %s", sid)
            waiting["Kiểm tra dữ liệu"] += 1
    return {"needs": needs, "counts": dict(counts), "waiting": dict(waiting), "remaining": len(records)}

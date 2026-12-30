"""Advance newly created stories from their durable outputs, one stage at a time."""

import logging
import time
from collections import Counter
from contextlib import closing

import db
import grid_actions as ga
import grid_b5
import grid_runner as gr
import news_runner as news
import stories


def enabled(root):
    return ga.load_prefs(root).get("auto_tools", True) is True


def candidate(story):
    return bool(
        story.get("created_at")
        and "queued" not in story
        and not story.get("auto_run")
        and not story.get("link")
        and not story.get("web_publish")
        and not story.get("_corrupt")
        and story.get("status") == "draft"
    )


@stories.serialized
def enroll(root, sid, created_at=None):
    """Enroll new stories and explicitly selected drafts, never a removed/replaced row."""
    story = stories.load_story(root, sid)
    if not candidate(story) or (created_at is not None and story["created_at"] != created_at):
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


def tick(root, ids, runner):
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
    for sid in ids:
        try:
            story = stories.load_story(root, sid)
            if not active(story):
                continue
            if sid in busy or sid in snap["inline"]:
                counts.update(busy.get(sid, {}).keys())
                continue
            steps = next_steps(root, sid, story)
            ready, tickets = [], {}
            for step in steps:
                if step == "b0":
                    waiting["Chờ nguồn B0"] += 1
                elif blocked(root, sid, story, step):
                    waiting[f"Kiểm tra {step.upper()}"] += 1
                elif step in stories.STEPS:
                    pool = ga.provider_pool(ctx, story, step)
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
    return {"needs": needs, "counts": dict(counts), "waiting": dict(waiting)}

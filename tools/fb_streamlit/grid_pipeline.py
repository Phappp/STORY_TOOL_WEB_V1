"""Advance eligible stories from their durable outputs, one stage at a time."""

import logging
import hashlib
import json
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
        and (grid_b5.eligible(story) or grid_b5.retry_due(story) is not None)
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
    if step == "b5" and (due := grid_b5.retry_due(story)):
        return time.time() < due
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
    fields = {}
    if step == "b5" and story.get("web_publish"):
        ticket = event["ticket"]
        if not ticket.retry_at or ticket.check(root, sid, story):
            return False
        fields["cover_retries"] = story.get("cover_retries", 0) + 1
    attempts = dict(story.get("auto_attempts", {}))
    attempts[step] = time.time()
    stories.update_story(root, sid, auto_attempts=attempts, **fields)
    return True


# Only an explicit CLI quota rejection is safe to resubmit. A timeout, refusal,
# missing output or interrupted publication still requires review.
_quota_checks = {}
STALE_RETRY_SECONDS = 5 * 60


def stalled_attempt(root, sid, story, step, now=None):
    """A pending/running step with an old attempt marker is safe to release once.

    A worker that is still alive is excluded by ``scan_errors`` before this helper is
    called. The age guard prevents the manual retry button from interrupting a task
    that has only been waiting briefly for a provider slot.
    """
    if step not in stories.STEPS or stories.step_state(story, root / sid, step) not in (
        stories.PENDING,
        stories.RUNNING,
    ):
        return False
    state = stories.step_state(story, root / sid, step)
    try:
        attempt = float((story.get("auto_attempts") or {}).get(step, 0))
    except (TypeError, ValueError):
        return False
    # A pending step with an attempt marker has already been claimed but never
    # completed. It is safe to release immediately when the runner no longer
    # reports the story as busy. A running step gets the longer guard because
    # provider calls may legitimately take several minutes.
    if state == stories.PENDING:
        return bool(attempt)
    return bool(attempt and (time.time() if now is None else now) - attempt >= STALE_RETRY_SECONDS)


def quota_denied(story, step):
    block = story.get(step) or {}
    return (step in stories.STEPS and step in (story.get("auto_attempts") or {})
            and block.get("state") == stories.ERROR
            and str(block.get("detail", "")).startswith("Codex CLI đã hết hạn mức."))


def quota_until(name, failed_at):
    now = time.time()
    checked, due = _quota_checks.get(name, (0, 0))
    if due > now and failed_at <= checked and now < checked + 600:
        return due
    try:
        usage = providers.codex_usage(home=providers.codex_home_for(name))
    except Exception:
        logging.getLogger(__name__).exception("Quota check failed for %s", name)
        usage = {}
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


def scan_errors(root, runner):
    """Read-only preview. Bind approval to the failed records and publishing destination."""
    workspace = country.get(root)
    cfg = grid_b5.config(root)
    snap = runner.snapshot()
    busy = snap["flow_by_root"].get(str(root), {})
    result = {}
    if stories.current() != root or not workspace.get("active", True):
        return result
    for sid in stories.list_story_ids(root):
        if sid in busy or sid in snap["inline"]:
            continue
        try:
            story = stories.load_story(root, sid)
            if (not country.matches(workspace, story) or story.get("_corrupt")
                    or not story.get("queued") or not story.get("auto_run")
                    or story["auto_run"] != story.get("queued_at")
                    or story.get("link") or story.get("status") != "draft"):
                continue
            attempts = story.get("auto_attempts") or {}
            pub = story.get("web_publish") or {}
            steps = next_steps(root, sid, story)
            if pub:
                if not (steps == ["b5"] and grid_b5.cover_failure(story, scanning=True)
                        and not grid_b5.retry_due(story) and attempts.get("b5", 0) > 0
                        and attempts["b5"] <= pub["at"] and cfg.get("automatic")
                        and cfg.get("method") == "blogbio" and cfg.get("site") == pub.get("site")
                        and cfg.get("site_id") == pub.get("site_id") and not grid_b5.unavailable(cfg)):
                    continue
                retry = ["b5"]
            else:
                retry = [
                    k
                    for k in steps
                    if k in attempts
                    and k in stories.STEPS
                    and not story[k].get("file_fp")
                    and not quota_denied(story, k)
                    and (
                        stories.step_state(story, root / sid, k) == stories.ERROR
                        or stalled_attempt(root, sid, story, k)
                    )
                ]
                if steps == ["b4"] and "b4" in attempts and stories.video_state(story, root / sid) == stories.PENDING:
                    retry.append("b4")
            if retry:
                stamp = hashlib.sha256(json.dumps([story, cfg], sort_keys=True, default=str).encode()).hexdigest()
                result[sid] = (stamp, retry)
        except (OSError, ValueError, TypeError, KeyError, stories.WorkspaceError):
            continue
    return result


def _logged_in(name):
    try:
        return providers._codex_login_state(providers.codex_home_for(name))[0]
    except (providers.ProviderError, OSError, ValueError):
        return False


def login_problem(ctx, plan):
    names = set()
    for sid, (_, steps) in plan.items():
        story = stories.load_story(ctx.root, sid)
        for step in steps:
            if step in stories.STEPS:
                names.update(ga.provider_pool(ctx, story, step))
    for p in ctx.providers.values():
        if p["name"] in names and p["kind"] == "codex_cli":
            if not _logged_in(p["name"]):
                return f"Kiểm tra đăng nhập {p['name']} trong Cấu hình → Providers rồi quét lại."
    return ""


_login_checks = {}


def login_blocked(name, stamp):
    now = time.time()
    checked, ok = _login_checks.get(name, (0, False))
    if checked < stamp or now >= checked + 60:
        ok = _logged_in(name)
        _login_checks[name] = now, ok
    return not ok


@stories.serialized
def release_errors(root, runner, approved):
    if not enabled(root) or runner.snapshot()["paused"]:
        return 0
    current = scan_errors(root, runner)
    count = 0
    for sid, record in approved.items():
        if current.get(sid) != record:
            continue
        story = stories.load_story(root, sid)
        attempts = dict(story["auto_attempts"])
        fields = {}
        for step in record[1]:
            if step == "b5":
                fields.update(cover_retries=0, web_publish=dict(story["web_publish"], retry_approved=True))
            else:
                attempts.pop(step)
                if step in stories.STEPS:
                    block = dict(story[step], state=stories.PENDING, detail="")
                    # A manual retry explicitly overrides the previous provider
                    # capability decision. Without clearing this marker, B2 is
                    # immediately skipped again by ``steps.b2_blocked`` and the
                    # retry button appears to do nothing.
                    if step == "b2":
                        block.pop("blocked", None)
                    fields[step] = block
        stories.update_story(root, sid, auto_attempts=attempts, **fields)
        count += 1
    return count


def scan_and_retry(ctx, runner, version):
    root = ctx.root
    if not enabled(root) or runner.snapshot()["paused"] or not country.get(root).get("active", True):
        return "Đang tạm dừng. Bấm Tiếp tục trước khi quét."
    if stories.current() != root or grid_b5.config(root).get("version", "") != version:
        return "Workspace hoặc website đã đổi. Hãy tải lại trang."
    plan = scan_errors(root, runner)
    if not plan:
        return "Không có bài lỗi đủ điều kiện chạy lại."
    if problem := login_problem(ctx, plan):
        return problem
    count = release_errors(root, runner, plan)
    return f"Đã đưa {count}/{len(plan)} bài lỗi vào xử lý." + (
        " Bỏ qua bài đã thay đổi hoặc đang bận." if count < len(plan) else "")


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
    records, denied, login_errors = {}, {}, {}
    for sid in ids:
        try:
            story = stories.load_story(root, sid)
            if not active(story) or not country.matches(workspace, story):
                continue
            records[sid] = story
            for step in stories.STEPS:
                block = story.get(step) or {}
                name = block.get("provider")
                if (name in names and block.get("state") == stories.ERROR
                        and "not logged in" in str(block.get("detail", "")).lower()
                        and str(block.get("detail", "")).startswith("Codex CLI")):
                    login_errors[name] = max(login_errors.get(name, 0), float(block.get("updated_at", 0)))
                if quota_denied(story, step) and stories.step_state(story, root / sid, step) == stories.ERROR:
                    name = story[step].get("provider")
                    if name in names:
                        denied[name] = max(denied.get(name, 0), float(story[step].get("updated_at", 0)))
        except (OSError, ValueError, stories.WorkspaceError, TypeError, AttributeError):
            waiting["Kiểm tra dữ liệu"] += 1
    cooldowns = {name: quota_until(name, stamp) for name, stamp in denied.items()}
    offline = {name for name, stamp in login_errors.items() if login_blocked(name, stamp)}
    retries = {}
    for sid, story in records.items():
        try:
            if sid in busy or sid in snap["inline"]:
                counts.update(busy.get(sid, {}).keys())
                continue
            steps = next_steps(root, sid, story)
            if story.get("web_publish"):
                if steps != ["b5"] or "b5" in needs:
                    waiting["Kiểm tra B5"] += 1
                    continue
                pub = story["web_publish"]
                if (cfg.get("site") != pub.get("site") or cfg.get("site_id") != pub.get("site_id")
                        or cfg.get("method") != "blogbio"):
                    waiting["Kiểm tra website B5"] += 1
                    continue
                due = grid_b5.retry_due(story)
                retries[sid] = {"b5": due}
                if due > time.time():
                    waiting["Chờ tải lại ảnh bìa B5"] += 1
                    continue
            ready, tickets = [], {}
            for step in steps:
                if step in stories.STEPS:
                    pool = ga.provider_pool(ctx, story, step)
                    if offline.intersection(pool):
                        waiting["Đăng nhập lại " + ", ".join(sorted(offline.intersection(pool)))] += 1
                        continue
                    delayed = next((p for p in pool if cooldowns.get(p)), None)
                    if delayed:
                        if quota_denied(story, step) and not story[step].get("file_fp"):
                            retries.setdefault(sid, {})[step] = cooldowns[delayed]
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
    return {"needs": needs, "counts": dict(counts), "waiting": dict(waiting),
            "remaining": len(records), "retries": retries}

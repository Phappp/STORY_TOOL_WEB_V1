"""Background maintenance for the currently selected local workspace."""

import logging
import os
import threading
import time

import grid_actions as ga
import grid_pipeline as pipeline
import grid_runner as gr
import stories
import workspace_country as country

INTERVAL = 5


enabled = pipeline.enabled


def _stamp(folder, names=None):
    try:
        with os.scandir(folder) as entries:
            return tuple(
                sorted(
                    (entry.name, stat.st_mtime_ns, stat.st_size)
                    for entry in entries
                    if (names is None or entry.name in names)
                    and entry.is_file(follow_symlinks=False)
                    and (stat := entry.stat(follow_symlinks=False))
                )
            )
    except FileNotFoundError:
        return ()


def source_for(root, sid, story):
    if story.get("auto_run") and not pipeline.active(story):
        return ""
    block = story.get("b0") or {}
    url = ga.clean_url(story.get("source")) or ga.clean_url(block.get("url"))
    if story.get("_corrupt") or not url or not ga.fb_import.is_fb_url(url):
        return ""
    if block.get("state") == stories.RUNNING and ga.b0_state(root, sid, story=story) != ga.STALE:
        return ""
    text = stories.input_text(root, sid)
    if text.strip():
        if ga.steps.text_hash(text) != block.get("input_hash"):
            return ""
        if not block.get("pending") and stories.refs_of(root, sid):
            return ""
    return url


def one_time_b0_repair(root, sid, story) -> bool:
    """Identify a legacy B0 ``done`` record with no actual reference image."""
    block = story.get("b0") or {}
    return bool(
        block.get("state") == stories.DONE
        and not block.get("refs")
        and not stories.refs_of(root, sid)
        and not block.get("auto_repair_once")
        and ga.b0_state(root, sid, story=story) != stories.DONE
    )


def mark_b0_repair(root, sid) -> None:
    """Persist the one-shot repair marker before the worker starts."""
    story = stories.load_story(root, sid)
    block = dict(story.get("b0") or {})
    block["auto_repair_once"] = True
    stories.update_story(root, sid, b0=block)


def clear_b0_repair(root, sid) -> None:
    story = stories.load_story(root, sid)
    block = dict(story.get("b0") or {})
    block.pop("auto_repair_once", None)
    stories.update_story(root, sid, b0=block)


class Utilities:
    def __init__(self, runner):
        self.runner = runner
        self.thread = None
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.root = None
        self.attempts = {}
        self.report = {}
        self.inputs = self.photos = None
        self.revision = 0
        self.draft_mode = False
        self.auto_ids = []
        self.pipeline = {}

    def enroll(self, root, ids):
        if not self.thread or not ids:
            return False
        for sid in ids:
            pipeline.enroll(root, sid)
        self.wake.set()
        return True

    def start(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._watch, name="story-utilities", daemon=True)
                self.thread.start()

    def _watch(self):
        while True:
            try:
                root = stories.current()
                if root:
                    self.tick(root)
                    self.pipeline = pipeline.tick(root, self.auto_ids, self.runner)
            except Exception:
                logging.getLogger(__name__).exception("Workspace utility scan failed")
                self.report = dict(self.report, error=True)
            self.wake.wait(INTERVAL)
            self.wake.clear()

    def status(self, root):
        report = self.report if root == self.root else {}
        workspace = country.get(root)
        prefs = ga.load_prefs(root)
        return dict(report, available=self.thread is not None, enabled=ga.pipeline_enabled(prefs),
                    interval=INTERVAL, auto_drafts=prefs.get("auto_drafts") == pipeline.draft_scope(root, workspace),
                    workspace_paused=not workspace.get("active", True),
                    pipeline=self.pipeline if root == self.root else {})

    def tick(self, root, now=None):
        now = time.monotonic() if now is None else now
        if self.root != root:
            self.report = {}
            self.auto_ids = []
            self.pipeline = {}
            self.inputs = self.photos = None
            self.root = root
        workspace = country.get(root)
        prefs = ga.load_prefs(root)
        if not workspace.get("active", True) or not ga.pipeline_enabled(prefs):
            return
        snap = self.runner.snapshot()
        if snap["paused"]:
            self.report = dict(self.report, paused=True)
            return
        draft_mode = prefs.get("auto_drafts") == pipeline.draft_scope(root, workspace)
        ids = stories.list_story_ids(root)
        fields = {"story.json", stories.INPUT_FILE, stories.CAPTION_FILE, stories.SEO_FILE}
        inputs = {sid: _stamp(root / sid, fields) for sid in ids}
        photos = {sid: _stamp(root / sid / stories.REFS_DIR) for sid in ids}
        busy = snap["flow_by_root"].get(str(root), {})
        if (
            draft_mode == self.draft_mode
            and inputs == self.inputs
            and photos == self.photos
            and not self.report.get("paused")
            and not self.report.get("error")
            and not self.report.get("pending")
        ):
            return
        ctx = ga.Ctx(root, {}, {})
        report = dict(self.report, paused=False, error=False, pending=0, failed=0)
        if photos != self.photos:
            result = ga.scan_ref_urls(ctx)
            report["matched"] = report.get("matched", 0) + result["matched"]
            report["unmatched"] = result["unmatched"]
        if inputs != self.inputs:
            result = ga.scan_refusals(ctx)
            report["refused"] = result["total"]
            report["checked"] = result["checked"]
        auto = {}
        repair_once = set()
        auto_ids = []
        for sid in ids:
            story = stories.load_story(root, sid)
            if draft_mode and pipeline.candidate(story) and country.matches(workspace, story):
                try:
                    has_source = story.get("source") or (story.get("b0") or {}).get("url")
                    if sid in busy or sid in snap["inline"]:
                        report["pending"] += 1
                    elif has_source or stories.input_text(root, sid).strip():
                        if pipeline.enroll(root, sid, story["created_at"]):
                            story = stories.load_story(root, sid)
                except (OSError, ValueError, stories.WorkspaceError):
                    report["failed"] += 1
                    continue
            if pipeline.active(story):
                auto_ids.append(sid)
            if "b0" in busy.get(sid, {}):
                report["pending"] += 1
                continue
            if ((story.get("b0") or {}).get("auto_repair_once")
                    and ga.b0_state(root, sid, story=story) != stories.DONE):
                # The one permitted repair already ran. Keep the missing
                # marker visible for manual review, but do not loop forever.
                self.attempts.pop((root, sid), None)
                continue
            try:
                url = source_for(root, sid, story)
            except ValueError:
                report["failed"] += 1
                continue
            key = (root, sid)
            token = (url, story.get("created_at"))
            previous, count, due = self.attempts.get(key, (None, 0, 0))
            if not url:
                if (story.get("b0") or {}).get("state") == stories.RUNNING:
                    report["pending"] += 1
                    continue
                self.attempts.pop(key, None)
                continue
            if previous != token:
                count, due = 0, 0
            one_shot = one_time_b0_repair(root, sid, story)
            if not one_shot and count >= 3:
                report["failed"] += 1
                continue
            report["pending"] += 1
            if now >= due and sid not in busy and sid not in snap["inline"]:
                auto[sid] = (token, count)
                if one_shot:
                    repair_once.add(sid)
        if auto:
            job = gr.job_for({"source": "b0_batch", "ids": list(auto)}, root)[0][0]
            job.event["auto_sources"] = {sid: token for sid, (token, _) in auto.items()}
            for sid in repair_once:
                # Mark before the worker can call run_b0; its optimistic
                # commit check must see the same metadata as the started run.
                mark_b0_repair(root, sid)
            message = self.runner.submit(job)
            if "đang chờ/chạy" not in message:
                for sid, (token, count) in auto.items():
                    if sid not in repair_once:
                        self.attempts[root, sid] = (token, count + 1, now + (60, 300, 0)[count])
            else:
                for sid in repair_once:
                    clear_b0_repair(root, sid)
        if inputs != self.inputs or photos != self.photos:
            self.revision += 1
        self.draft_mode = draft_mode
        self.inputs, self.photos = inputs, photos
        self.auto_ids = auto_ids
        self.report = dict(report, revision=self.revision, total=len(ids))

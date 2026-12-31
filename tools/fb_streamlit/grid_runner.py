"""Luồng nền chạy bước AI cho grid — một chỗ trống provider là một việc được nhào ra.

Lý do có file này: script Streamlit chỉ gửi frame khi lượt chạy kết thúc, nên nếu bước
B1-B3 chạy ngay trong lượt vẽ thì ô vuông nhảy thẳng từ xám sang xanh lá, không bao giờ
thấy "đang chạy". Ở đây việc nặng nằm ở thread khác, grid chỉ đọc story.json mỗi 2 giây.

P14c đổi đơn vị chạy: TRƯỚC là một thread độc nhất tuần tự từng LƯỢT (⚡ = 1 viên việc gồm
ba bước, nên cả ba ô cùng sáng và 150 bài phải xếp hàng sau một provider); SAU là từng
(task = một B của một bài) và mỗi provider đang gọi AI là một chỗ đã chiếm — còn bộ rảnh
là việc chờ nhảy vào ngay. Các bước của CÙNG một bài vẫn không chồng nhau: B2/B3 chỉ được
nhả xuống sau khi B1 của bài đó xong, và một bài chỉ có một lượt việc (xem submit), nên
không bao giờ có hai thread cùng ghi một story.json.

Runner không đụng Streamlit: executor do grid.py đưa vào (event, root -> dòng log), còn test
thì nối executor giả. sqlite connection không dùng xuyên thread được nên mỗi thread tự mở
kết nối riêng.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

import steps
import stories
import workspace_country as country

# Event nào là việc dài (gọi AI, tải ảnh) -> giao thread nền, không chạy trong lượt vẽ.
HEAVY_SOURCES = ("run_step", "run_all", "b0_run", "batch_run", "b0_batch")
ALL_STEPS = ("b1", "b2", "b3")
# B0 không dùng provider AI nào (nó tải từ Facebook) nên không có "bộ" để chiếm — gom hết B0
# vào MỘT chỗ chung để cú import 150 link không spawn 150 lượt yt-dlp cùng lúc.
B0_SLOT = "B0 (trích link)"
# P25c: ghép video B4 (ffmpeg) cũng không phải bước AI — một chỗ chung, bài ghép nối tiếp như B0.
MERGE_SLOT = "B4 (ghép video)"
NEWS_SLOT = "B5 (đăng báo)"
TICK = 1.0  # nhịp thử lại khi còn việc nhưng chưa bộ nào rảnh

_GA = None  # grid_actions nạp MỘT lần rồi giữ tham chiếu, xem actions()


def actions():
    """Lấy grid_actions — nhưng chỉ `import` một lần trong đời process.

    Nhịp tick và nhịp cấp phát từng `import grid_actions` ngay giữa vòng lặp, và Streamlit gỡ
    module khỏi sys.modules mỗi khi file trên đĩa đổi (file watcher). Vướng đúng lúc đó là
    KeyError: 'providers' bật lên trong snapshot(), `claim` trả lỗi giả -> một B của bài bị đánh
    lỗi oan dù không có gì sai. Giữ tham chiếu module đang chạy còn an toàn hơn dựng cái mới
    giữa lượt; code mới thì vẫn vào sạch khi khởi động lại app.
    """
    global _GA
    if _GA is None:
        import grid_actions as ga

        _GA = ga
    return _GA


def _step_name(step: str) -> str:
    return steps.STEP_LABEL.get(step, step.upper())


def free_provider(root: Path, sid: str, step: str, busy: set[str]) -> tuple[str, str]:
    """Bộ chạy sẽ giao cho việc này — chữ kỹ ở grid_actions.free_provider.

    B0 và B4 không dùng provider AI nên mỗi thứ chiếm một chỗ chung: rảnh là chạy, bận thì chờ.
    """
    if step == "b0":
        return ("" if B0_SLOT in busy else B0_SLOT), ""
    if step == "b4":
        return ("" if MERGE_SLOT in busy else MERGE_SLOT), ""
    if step == "b5":
        return ("" if NEWS_SLOT in busy else NEWS_SLOT), ""
    return actions().free_provider(root, sid, step, busy)


@dataclass(eq=False)  # so bằng identity: hai việc trùng nội dung vẫn là hai viên khác nhau
class Job:
    """Một phần việc anh giao: event gốc, folder workspace, những bài và bước nào nó gồm.

    Job là đơn vị *giao việc* (hủy/nhãn/đếm), còn đơn vị *chạy* là Task bên dưới.
    """

    event: dict
    root: Path
    ids: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    name: str = ""
    counted: bool = False  # batch: nhãn kèm số bài, rút bài là số phải đổi theo
    # P25c: sid -> lý do KHÔNG ghép B4 ("" = ghép được). job_for quyết một lần cho cả loạt.
    b4: dict[str, str] = field(default_factory=dict)
    b5: dict = field(default_factory=dict)  # server-issued tickets for this run only
    auto_run: float | None = None
    origin: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.name} · {len(self.ids)} bài" if self.counted else self.name


@dataclass(eq=False)
class Task:
    """Một bước của một bài — thứ thật sự chiếm một provider."""

    sid: str
    step: str
    job: Job
    provider: str = ""
    dep: str = ""  # bước phải xong trước (b2/b3 chờ b1 của chính bài này)
    chained: bool = False  # ⚡/hàng đợi (khác ▶ lẻ): B2 đã biết là hết cửa thì được bỏ qua

    @property
    def label(self) -> str:
        prefix = country.flag(self.job.origin.get("country", ""))
        return f"{prefix} {self.sid} · {_step_name(self.step)}".lstrip()


def tasks_for(job: Job) -> list[Task]:
    """Việc anh giao -> những bước sẽ chạy.

    ⚡/hàng đợi là một DÂY CHUYỀN cho mỗi bài: B1 chạy trước, B2/B3 xếp chờ ngay sau nó (hai
    bước này không cần nhau nên được nhả cùng lúc, mỗi bước chiếm một bộ). Việc lẻ (bấm một ô)
    chỉ có đúng một bước — không ai được nhân ba việc lên chỉ vì anh bấm một cái.

    P15a: ⚡/hàng đợi BỎ QUA bước đã xanh lá của chính bài đó (file đã có kết quả) — chạy lại là
    ghi đè anh đang dùng và tốn thêm một lượt AI. B1 đã xong thì B2/B3 không còn gì để chờ,
    xuống thẳng hàng đợi ready thay vì khóa trong `_hold` mãi mãi.

    P25c: B4 (ghép ảnh + tiếng) là bước CUỐI của dây chuyền, và chỉ vào dây chuyền khi job.b4
    nói bài đó ghép được — prefs/ffmpeg/bộ sưu tập không có thì không ai giao việc ffmpeg cả.
    """
    chained = list(job.steps) == list(ALL_STEPS)
    tasks: list[Task] = []
    for sid in job.ids:
        if not chained:
            tasks += [Task(sid=sid, step=step, job=job) for step in job.steps]
            continue
        done = steps.skipped_done(job.root, sid)
        keep = [step for step in ALL_STEPS if step not in done]
        if "b1" in keep:
            tasks.append(Task(sid=sid, step="b1", job=job, chained=True))
            tasks += [Task(sid=sid, step=step, job=job, dep="b1", chained=True) for step in keep if step != "b1"]
        else:
            tasks += [Task(sid=sid, step=step, job=job, chained=True) for step in keep]
        if job.b4.get(sid, "chưa xét") == "":
            # dep "b3" chỉ là cái mốc: B2/B3 xong lệch nhau, nên `_finish` nhả B4 khi bài hết
            # việc AI (xem _finish). Cả ba B đã xanh lá thì không có gì để chờ -> chạy ngay.
            tasks.append(Task(sid=sid, step="b4", job=job, dep="b3" if keep else "", chained=True))
        if sid in job.b5:
            wait = bool(keep) or job.b4.get(sid) == ""
            tasks.append(Task(sid=sid, step="b5", job=job, dep="pipeline" if wait else "", chained=True))
    return tasks


class Runner:
    """Bộ lập lịch: hàng đợi việc theo từng B + bảng provider đang bị chiếm.

    Một thread NHẬN việc (dispatcher) và N thread CHẠY việc — nhiều tới đúng số bộ rảnh,
    không đặt trần. Grid chỉ gọi snapshot(), không ghi gì thêm.
    """

    def __init__(self, executor, claim=None):
        self.executor = executor    # test thay được để không gọi AI thật
        self.claim = claim or free_provider  # (root, sid, step, busy) -> (bộ, lý do lỗi)
        self._cv = threading.Condition()
        self._jobs: list[Job] = []
        self._ready: list[Task] = []   # tới lượt, đang tìm bộ rảnh
        self._hold: list[Task] = []    # còn chờ bước trước của chính bài (b2/b3 đợi b1)
        self._slots: dict[str, Task] = {}  # provider đang bị chiếm -> việc của nó
        self._threads: set[threading.Thread] = set()
        self._thread: threading.Thread | None = None
        self._stopping = False
        self._paused = False
        self._inline: set[tuple[str, str]] = set()  # (workspace, bài) trang khác đang chạy ngay tại chỗ
        self._lines: list[str] = []
        # P43a: (workspace, bài) -> còn mấy việc chưa xong. Khóa có workspace vì hai workspace
        # thường trùng story_001: so sid trần là chặn nhầm / tô nhầm bài của workspace kia.
        self._open: dict[tuple[str, str], int] = {}
        self.done = 0
        self.total = 0
        # P43a: tiến độ theo từng workspace — để đang ở B vẫn thấy A chạy tới đâu.
        self._prog: dict[str, dict[str, int]] = {}

    # ---------- grid gọi, luôn ở thread chính ----------
    @staticmethod
    def _ws(root) -> str:
        """Khóa workspace trong sổ tiến độ: đường dẫn tuyệt đối của folder data."""
        return str(root or "")

    def in_flight(self, root=None) -> set[str]:
        """Mọi id đang có việc chờ/chạy — tính cả bài trang Tạo bài đang giữ.

        `root` giới hạn vào ĐÚNG một workspace: đang ở B mà A chạy `story_001` thì B vẫn giao
        được `story_001` của mình (hai folder khác nhau, hai lượt AI khác nhau).
        """
        want = None if root is None else self._ws(root)
        ids = {sid for ws, sid in self._inline if want is None or ws == want}
        return ids | {sid for ws, sid in self._open if want is None or ws == want}

    def claim_inline(self, ids: list[str], root=None) -> list[str]:
        """Xin chạy ngay ở trang khác. Trả về id đang bận — khóa file chỉ chống ghi chồng, còn đây là
        chặn hai nơi cùng gọi AI cho MỘT bài (tốn tiền, kết quả đè nhau)."""
        with self._cv:
            wanted = [str(i) for i in ids if str(i)]
            busy = [sid for sid in wanted if sid in self.in_flight(root)]
            if not busy:
                self._inline.update((self._ws(root), sid) for sid in wanted)
            return busy

    def release_inline(self, ids: list[str], root=None) -> None:
        with self._cv:
            ws = self._ws(root)
            self._inline.difference_update((ws, str(i)) for i in ids)

    def submit(self, job: Job) -> str:
        """Nhận một việc; trả dòng nói rõ đã nhận hay từ chối để grid in ra ngay."""
        ids = [str(i) for i in job.ids if str(i)]
        if not ids:
            return "Việc rỗng — không có bài nào để chạy."
        job.ids = ids
        cfg = country.get(job.root)
        if cfg and not cfg["active"]:
            return "Workspace đang tạm dừng."
        job.origin = country.origin(cfg)
        tasks = tasks_for(job)
        chained = list(job.steps) == list(ALL_STEPS)
        with self._cv:
            ws = self._ws(job.root)
            busy = [sid for sid in ids if sid in self.in_flight(ws)]
            if busy:
                where = ("trang Tạo bài" if any((ws, s) in self._inline for s in busy)
                         else "luồng nền")
                return f"{', '.join(busy)}: đang chờ/chạy trong {where} — xong bài này hãy bấm lại."
            if chained and not tasks:
                # P15a: bài đã xanh lá hết thì KHÔNG giữ chỗ — giữ là bài bị khóa "đang chờ" vĩnh viễn.
                return (f"{', '.join(ids)}: mọi bước đã xong (xanh lá) — ⚡ không chạy lại. "
                        f"Muốn chạy lại một B thì mở bài và bấm ▶ ở ô đó.")
            # Bài nào bị bỏ qua hết B thì coi như xong ngay tại chỗ: nó không có viên việc nào
            # nên _finish sẽ không bao giờ gọi nó — để nó trong _open là luồng nền báo bận mãi.
            done_now = [sid for sid in ids if chained and not any(t.sid == sid for t in tasks)]
            keep = [sid for sid in ids if sid not in done_now]
            if not self._open and not self._slots:
                self.done, self.total = len(done_now), len(ids)
            else:
                self.done += len(done_now)
                self.total += len(ids)
            busy_roots = {r for r, _ in self._open} | {self._ws(t.job.root) for t in self._slots.values()}
            prog = self._prog.setdefault(ws, {"done": 0, "total": 0})
            if ws not in busy_roots:
                prog["done"], prog["total"] = len(done_now), len(ids)  # workspace này vừa bắt đầu loạt mới
            else:
                prog["done"] += len(done_now)
                prog["total"] += len(ids)
            if len(self._prog) > 40:  # nhiều workspace mở trong ngày: quên bảng của workspace đã cạn
                for stale in [w for w in self._prog if w not in busy_roots and w != ws]:
                    self._prog.pop(stale, None)
            for sid in keep:
                key = (ws, sid)
                self._open[key] = self._open.get(key, 0) + sum(1 for t in tasks if t.sid == sid)
            job.ids = keep
            if isinstance(job.event.get("ids"), list):  # cancel/executor chỉ thấy bài thật sự chạy
                job.event["ids"] = keep
            self._jobs.append(job)
            self._ready += [t for t in tasks if not t.dep]
            self._hold += [t for t in tasks if t.dep]
            self._ensure_thread()
            self._cv.notify_all()
        n = len(tasks)
        # "bỏ qua N B" chỉ nói về B1-B3: B4 không bao giờ xanh lá sẵn trong cùng nghĩa đó, nó có
        # lý do riêng (job.b4) và `b4_notes` in ra từng lý do.
        skipped = len(ALL_STEPS) * len(ids) - sum(1 for t in tasks if t.step in ALL_STEPS) if chained else 0
        tail = f" — bỏ qua {skipped} B đã xong (xanh lá)" if skipped else ""
        if done_now:
            tail += f" ({len(done_now)} bài đã xanh lá cả 3 B)"
        if self._paused:
            return (f"Luồng nền đang DỪNG — {job.label} ({n} việc{tail}) xếp chờ, bấm ▶ Chạy tiếp để làm.")
        return f"Đã giao cho luồng nền: {job.label} — {n} việc{tail}, bộ nào rảnh là nhảy vào."

    def snapshot(self) -> dict:
        """Ảnh trạng thái cho grid vẽ: bước nào của bài nào đang chạy, chờ gì, tới đâu.

        P43a: thêm `flow_by_root` + `workspaces` — đang ở workspace B vẫn thấy A chạy tới đâu,
        và `mark_flow` không còn tô nhầm khi hai workspace cùng có `story_001`.
        """
        with self._cv:
            flow: dict[str, dict[str, str]] = {}
            flow_by_root: dict[str, dict[str, dict[str, str]]] = {}
            for task in self._slots.values():
                flow.setdefault(task.sid, {})[task.step] = "running"
                flow_by_root.setdefault(self._ws(task.job.root), {}).setdefault(task.sid, {})[task.step] = "running"
            for task in self._ready + self._hold:
                flow.setdefault(task.sid, {}).setdefault(task.step, "waiting")
                flow_by_root.setdefault(self._ws(task.job.root), {}).setdefault(task.sid, {})[task.step] = "waiting"
            running = [t.label for t in self._slots.values()]
            spaces: dict[str, dict] = {}
            # Gồm cả workspace VỪA chạy xong (busy False, done=total) để nút hover không nháy mất
            # số cuối; `other_workspaces` chỉ lấy busy nên danh sách vẫn sạch.
            for ws in list(flow_by_root) + [w for w in self._prog if w not in flow_by_root]:
                prog = self._prog.get(ws) or {}
                run = [t.label for t in self._slots.values() if self._ws(t.job.root) == ws]
                wait = sum(1 for t in self._ready + self._hold if self._ws(t.job.root) == ws)
                spaces[ws] = {"busy": ws in flow_by_root, "running": run, "waiting": wait,
                              "done": int(prog.get("done") or 0), "total": int(prog.get("total") or 0)}
            return {
                "busy": bool(self._slots or self._ready or self._hold),
                "running": bool(self._slots),
                "paused": self._paused,
                "current": running[0] if running else "",
                "running_labels": running,
                "slots": {name: task.label for name, task in self._slots.items()},
                "waiting": [t.label for t in self._ready + self._hold],
                "queued": len(self._ready) + len(self._hold),
                "done": self.done,
                "total": self.total,
                "running_ids": sorted({t.sid for t in self._slots.values()}),
                "waiting_ids": sorted({t.sid for t in self._ready + self._hold}),
                "inline": sorted({sid for _, sid in self._inline}),
                "flow": flow,
                "flow_by_root": flow_by_root,
                "workspaces": spaces,
                "lines": len(self._lines),
            }

    def new_lines(self, seen: int) -> tuple[list[str], int]:
        """Chỉ lấy dòng mới sinh ra kể từ lần đọc trước, để log không in lại kết quả cũ."""
        with self._cv:
            return self._lines[seen:], len(self._lines)

    def pause(self) -> int:
        """Phanh: việc ĐANG chạy vẫn chạy cho xong (không cắt giữa lượt gọi AI), việc còn lại nằm nguyên."""
        with self._cv:
            self._paused = True
            self._cv.notify_all()
            return len(self._ready) + len(self._hold)

    def resume(self) -> int:
        with self._cv:
            self._paused = False
            self._ensure_thread()
            self._cv.notify_all()
            return len(self._ready) + len(self._hold)

    def cancel(self, ids: list[str], root=None) -> list[str]:
        """Rút bài khỏi những việc CHƯA bắt đầu trong luồng nền.

        Việc đang chạy thì không cắt: bước AI giữa chừng bỏ dở sẽ để lại story.json dở dang
        và vẫn tốn tiền. Trả về dòng log thật cho từng id, id nào chưa có việc thì im.

        `root` = workspace đang mở; bỏ trống thì rút theo sid ở mọi workspace (test dùng).
        """
        lines: list[str] = []
        ws = None if root is None else self._ws(root)

        def mine(any_root) -> bool:
            return ws is None or any_root == ws

        with self._cv:
            for sid in {str(i) for i in ids if str(i)}:
                if any(t.sid == sid and mine(self._ws(t.job.root)) for t in self._slots.values()):
                    lines.append(f"{sid}: đang chạy dở trong luồng nền — không cắt giữa lượt AI; "
                                 f"muốn dừng cả loạt bấm ⏸ Dừng.")
                    continue
                if any(s == sid and mine(r) for r, s in self._inline):
                    # trang Tạo bài đang chạy bài này NGAY TẠI CHỖ: khóa là của nó, ở đây không có
                    # quyền nhả (nhả là hai nơi cùng ghi một folder story).
                    lines.append(f"{sid}: bỏ khỏi hàng đợi, nhưng trang Tạo bài đang chạy bài này "
                                 f"ngay tại chỗ — khóa chạy vẫn còn nguyên tới khi trang đó xong.")
                    continue
                touched = [t for t in self._ready + self._hold if t.sid == sid and mine(self._ws(t.job.root))]
                if not touched:
                    continue
                self._ready = [t for t in self._ready if t not in touched]
                self._hold = [t for t in self._hold if t not in touched]
                for job in self._jobs:
                    if not mine(self._ws(job.root)):
                        continue
                    job.ids = [i for i in job.ids if i != sid]
                    raw = job.event.get("ids")
                    if isinstance(raw, list):  # event batch mang ids — phải sửa cả hai nơi
                        job.event["ids"] = [i for i in raw if i != sid]
                self._jobs = [j for j in self._jobs if j.ids]
                roots = {self._ws(t.job.root) for t in touched}
                for r in roots:
                    key = (r, sid)
                    self._open.pop(key, None)
                    prog = self._prog.get(r)
                    if prog:  # bài bị rút không tính vào "xong" của workspace đó
                        prog["total"] = max(int(prog.get("total") or 0) - 1, int(prog.get("done") or 0))
                self.total = max(self.total - 1, self.done)
                lines.append(f"{sid}: đã rút {len(touched)} việc chưa bắt đầu trong luồng nền.")
            self._cv.notify_all()
        return lines

    def stop(self, timeout: float = 5.0) -> None:
        """Dừng cho test; thread là daemon nên đóng app không phải chờ nó."""
        with self._cv:
            self._stopping = True
            self._cv.notify_all()
        deadline = timeout
        for th in list(self._threads) + ([self._thread] if self._thread else []):
            th.join(timeout=max(deadline, 0.1))
            deadline -= 0.05

    # ---------- phần chạy trong thread nền ----------
    def _ensure_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="fbgrid-dispatcher", daemon=True)
        self._thread.start()

    def _log(self, lines: list[str]) -> None:
        self._lines += [line for line in lines if line]

    def _loop(self) -> None:
        while True:
            with self._cv:
                while not self._stopping and (self._paused or not self._ready):
                    self._cv.wait()  # pause() giữ việc lại đây, resume() mới đi tiếp
                if self._stopping:
                    return
                batch = list(self._ready)
                busy = set(self._slots)
            # NGOÀI KHÓA: chọn bộ phải mở DB + đọc story.json — giữ khóa lúc IO là grid freezing.
            # Dispatcher là người DUY NHẤT cấp phát nên không ai tranh chỗ của nó.
            starts: list[tuple[Task, str]] = []
            fails: list[tuple[Task, str]] = []
            for task in batch:
                try:
                    name, why = self.claim(task.job.root, task.sid, task.step, busy)
                except Exception as exc:  # bộ lập lịch không được chết vì một bài hỏng
                    name, why = "", f"{type(exc).__name__}: {exc}"
                if name:
                    starts.append((task, name))
                    busy.add(name)
                elif why:  # lý do thật (mất bài, chưa có provider) — thử lại cũng vậy, báo và bỏ
                    fails.append((task, why))
            with self._cv:
                if self._stopping:
                    return
                for task, why in fails:
                    if task in self._ready:
                        self._ready.remove(task)
                    self._fail(task, why)
                for task, name in starts:
                    if task not in self._ready or name in self._slots:
                        continue  # bị cancel hoặc bộ đó vừa bị chiếm giữa chừng — để nhịp sau
                    self._ready.remove(task)
                    task.provider = name
                    self._slots[name] = task
                    th = threading.Thread(target=self._run_task, args=(task,), daemon=True,
                                         name=f"fbgrid-{task.sid}-{task.step}")
                    self._threads.add(th)
                    th.start()
                if self._ready and not starts:
                    # còn việc mà nhịp này không mở ra được chỗ nào (mọi bộ trong pool đang bận)
                    # -> chờ nhả hoặc nhịp sau, KHÔNG quay vòng: spin ăn hết CPU và làm grid trễ.
                    self._cv.wait(TICK)

    def _run_task(self, task: Task) -> None:
        # B4 (P25c) là ffmpeg ghép, không gọi AI: event chạy lại đúng nút "b4_merge" một-một của P25b,
        # nên toàn bộ luật "video tải tay thì bỏ qua + log" ở merge_b4 vẫn nguyên, thread nền chỉ là ống.
        event = ({"source": "b0_run", "id": task.sid} if task.step == "b0"
                 else {"source": "b4_merge", "id": task.sid} if task.step == "b4"
                 else {"source": "run_step", "id": task.sid, "step": task.step, "provider": task.provider,
                       # ⚡ sinh ra từng việc lẻ theo B — executor không tự biết nó là chuỗi hay anh bấm ▶,
                       # mà B2 đã khóa thì chỉ chuỗi mới được bỏ qua (P17c).
                       "chained": task.chained})
        try:
            if task.step == "b5":
                event = {"source": "b5_publish", "id": task.sid, "ticket": task.job.b5[task.sid]}
            if task.step == "b0" and task.job.event.get("auto_sources"):
                event["auto_source"] = task.job.event["auto_sources"][task.sid]
            if task.job.auto_run:
                event["auto_run"] = (task.job.auto_run, task.step)
                event["chained"] = True
            cfg = country.get(task.job.root)
            if cfg:
                country.check_story(task.job.root, stories.load_story(task.job.root, task.sid), cfg)
            lines = self.executor(event, task.job.root) or []
        except Exception as exc:  # thread nền không được chết âm thầm
            lines = [f"{task.label}: luồng nền dừng vì lỗi — {type(exc).__name__}: {exc}"]
        with self._cv:
            self._log([line for line in lines if line])
            self._slots.pop(task.provider, None)
            self._threads.discard(threading.current_thread())
            self._finish(task)
            self._cv.notify_all()

    def _fail(self, task: Task, why: str) -> None:
        """Việc không bao giờ giao được (bài mất folder, chưa có provider) -> nói rõ rồi bỏ CẢ BÀI.

        Phải bỏ luôn những việc đang chờ của bài đó: b1 hỏng thì b2/b3 xếp sau nó không bao giờ tới
        lượt, để lại là luồng nền báo "đang chạy" mãi và khóa bài đó luôn. Không tính là một bài xong
        — bài chưa chạy mà đếm 'xong' là nói dối tiến độ.
        """
        self._log([f"{task.label}: không giao được việc — {why}"])
        ws = self._ws(task.job.root)
        self._ready = [t for t in self._ready if not (t.sid == task.sid and self._ws(t.job.root) == ws)]
        self._hold = [t for t in self._hold if not (t.sid == task.sid and self._ws(t.job.root) == ws)]
        self._open.pop((ws, task.sid), None)
        live = {t.sid for t in self._ready + self._hold} | {t.sid for t in self._slots.values()}
        self._jobs = [j for j in self._jobs if any(i in live for i in j.ids)]

    def _finish(self, task: Task) -> None:
        """Một việc kết thúc: nhả các việc chờ nó, bài hết việc thì tính một bài xong.

        P43a: mọi phép so ở đây phải kèm workspace — hai workspace cùng `story_001` là chuyện
        thường, so sid trần là B1 của A nhả B4 của B.
        """
        ws = self._ws(task.job.root)

        def same(t) -> bool:
            return t.sid == task.sid and self._ws(t.job.root) == ws

        if task.step == "b1" and task.dep == "":
            moved = [t for t in self._hold if same(t) and t.dep == "b1"]
            self._hold = [t for t in self._hold if t not in moved]
            self._ready += moved
        # P25c: B4 chờ CẢ dây chuyền chứ không chỉ B3 — B2 và B3 xong lệch nhau, còn B3 có thể
        # đã xanh lá từ trước nên không có việc nào để "xong sau nó". Nhả B4 khi bài này không
        # còn việc AI nào đang chờ/chạy: nhả sớm là ffmpeg chạy trước khi ảnh B2 được ghi.
        others = [t for t in self._ready + self._hold + list(self._slots.values())
                  if same(t) and t.step not in ("b4", "b5")]
        if not others:
            moved = [t for t in self._hold if same(t) and t.step == "b4"]
            self._hold = [t for t in self._hold if t not in moved]
            self._ready += moved
            if not moved and not any(same(t) and t.step == "b4"
                                     for t in self._ready + list(self._slots.values())):
                publish = [t for t in self._hold if same(t) and t.step == "b5"]
                self._hold = [t for t in self._hold if t not in publish]
                self._ready += publish
        live = {t.sid for t in self._ready + self._hold} | {t.sid for t in self._slots.values()}
        self._jobs = [j for j in self._jobs if any(i in live for i in j.ids)]
        key = (ws, task.sid)
        left = self._open.get(key, 0) - 1
        if left > 0:
            self._open[key] = left
        else:
            self._open.pop(key, None)
            self.done += 1
            prog = self._prog.setdefault(ws, {"done": 0, "total": 0})
            prog["done"] = int(prog.get("done") or 0) + 1


def _ids_text(ids: list[str], cap: int = 6) -> str:
    return ", ".join(ids[:cap]) + (f" … +{len(ids) - cap}" if len(ids) > cap else "")


def b4_notes(job: Job) -> list[str]:
    """B4 bị bỏ ở bài nào và VÌ SAO — nhất là video anh tải tay hoặc tự chọn nguồn ảnh B0,
    thứ hàng loạt không được đè.

    In sau dòng "Đã giao cho luồng nền" của chính việc đó, gộp theo lý do để 150 bài cũng chỉ
    vài dòng. Bài ghép được (lý do "") không nhắc tới.
    """
    skip = {sid: why for sid, why in (job.b4 or {}).items() if why}
    if not skip:
        return []
    # P45a: video ghép từ ảnh B0 cũng là lựa chọn CỐ Ý của anh -> cùng nhóm "không đụng" với video
    # tải tay, cùng lời khuyên (mở bài, bấm ghép hai lần).
    manual = [sid for sid, why in skip.items()
              if "TẢI TAY" in why or "ghép từ ảnh B0" in why]
    lines = []
    if manual:
        lines.append(f"🎬 B4 không đụng video tải tay / ghép từ ảnh B0 ({len(manual)} bài): "
                     f"{_ids_text(manual)} — muốn ghép đè thì mở bài, bấm 🎬 hai lần.")
    groups: dict[str, list[str]] = {}
    for sid, why in skip.items():
        if sid not in manual:
            groups.setdefault(why, []).append(sid)
    for why, sids in groups.items():
        lines.append(f"🎬 B4 bỏ qua {len(sids)} bài — {why}: {_ids_text(sids)}.")
    return lines


def job_for(event: dict, root: Path) -> tuple[list[Job], list[str]]:
    """Chuyển event grid thành việc nền.

    P14c bỏ luôn cảnh cắt batch thành "N lượt": đơn vị chạy là từng B của từng bài nên 150 bài
    là 150 dây chuyền nhỏ, bộ rảnh tới đâu hút tới đó — không còn MAX_BATCH đứng giữa.

    P25c: ⚡ và hàng đợi ghép B4 luôn — nhưng chỉ bài nào thật sự ghép được (`ga.b4_plan`), và
    lý do bỏ qua đi kèm job để `b4_notes` in ra sau dòng "Đã giao".
    """
    source = str(event.get("source") or "")
    sid = str(event.get("id") or "")
    step = str(event.get("step") or "")
    if source == "run_step":
        if step == "b5":
            return [], ["B5 chỉ tự đăng khi chạy bài trong hàng đợi."]
        return [Job(event=event, root=root, ids=[sid], steps=[step],
                    name=f"{sid} · {_step_name(step)}")], []
    if source == "run_all":
        plan = actions().b4_plan(root, [sid])
        tail = " + B4" if plan.get(sid) == "" else ""
        return [Job(event=event, root=root, ids=[sid], steps=list(ALL_STEPS),
                    name=f"{sid} · ⚡ đủ B1-B3{tail}", b4=plan)], []
    if source == "b0_run":
        return [Job(event=event, root=root, ids=[sid], steps=["b0"], name=f"{sid} · B0 trích link")], []
    if source in ("batch_run", "b0_batch"):
        raw = event.get("ids")
        ids = [str(i) for i in raw if str(i)] if isinstance(raw, (list, tuple)) else []
        if not ids:
            return [], ["Chưa chọn bài nào để chạy."]
        steps = ["b0"] if source == "b0_batch" else list(ALL_STEPS)
        plan = actions().b4_plan(root, ids) if source == "batch_run" else {}
        name = "B0 trích link" if source == "b0_batch" else "⚡ đủ B1-B3"
        if plan and any(why == "" for why in plan.values()):
            name += " + B4"
        return ([Job(event={"source": source, "ids": ids}, root=root, ids=ids, steps=steps,
                     name=name, counted=True, b4=plan)], [])
    return [], []

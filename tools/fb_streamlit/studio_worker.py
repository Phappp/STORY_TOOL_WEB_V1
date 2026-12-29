"""Opt-in per-install Windows jobs. Never register or post on import."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$name = $env:SST_TASK_NAME
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and ($existing.Description -ne $env:SST_MARKER)) {throw 'Foreign task'}
switch ($env:SST_OPERATION) {
    'status' { if ($existing) { Write-Output $existing.State } else { Write-Output 'Off' } }
    'stop' { if ($existing) { Unregister-ScheduledTask -TaskName $name -Confirm:$false } }
    'start' {
        if ($existing) {throw 'Already registered'}
        $action = New-ScheduledTaskAction -Execute $env:SST_PYTHON -Argument $env:SST_ARGS
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(15) -RepetitionInterval (New-TimeSpan -Minutes ([int]$env:SST_MINUTES))
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
        Register-ScheduledTask -TaskName $name -Description $env:SST_MARKER -Action $action -Trigger $trigger -Settings $settings | Out-Null
    }
    default {throw 'Invalid operation'}
}
"""


def task(operation, root, db, slug="", owner=""):
    if operation not in ("start", "stop", "status"):
        raise ValueError("Lệnh lịch không hợp lệ.")
    script = Path(__file__).resolve()
    signature = hashlib.sha256(str((str(script), str(root), str(db), slug)).encode()).hexdigest()[:18]
    name = "SStoryTool-" + ("Follow-" if slug else "Calendar-") + signature
    python = Path(sys.executable).with_name("pythonw.exe")
    args = ["-X", "utf8", str(script), str(root), str(db), slug, str(owner)]
    env = dict(
        os.environ,
        SST_PYTHON=str(python),
        SST_ARGS=subprocess.list2cmdline(args),
        SST_MINUTES="60" if slug else "1",
        SST_OPERATION=operation,
        SST_TASK_NAME=name,
        SST_MARKER="Studio " + signature,
    )
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
        capture_output=True,
        timeout=40,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if r.returncode:
        raise ValueError("Kiểm tra quyền hoặc tác vụ Windows " + name + ".")
    return r.stdout.decode(errors="replace").strip() or name


def run(root, db, slug, owner):
    import studio_data as data
    import studio_jobs as jobs

    if slug:
        p = data.page(root, slug)
        if str(p["fb_uid"]) != owner:
            raise ValueError("Tài khoản quản lý đã đổi.")
        data.run(root, ["studio-follow", slug])
    else:
        jobs.tick(db, root)


if __name__ == "__main__":
    _, base, file, page, uid = sys.argv
    run(Path(base), Path(file), page, uid)

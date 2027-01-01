"""Opt-in per-install Windows jobs. Never register or post on import."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import studio_follow as follow

LIST = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$tasks = @(Get-ScheduledTask -TaskPath '\' | Where-Object { $_.TaskName -like 'SStoryTool-Follow-*' } | ForEach-Object {
    $info = $_ | Get-ScheduledTaskInfo
    [pscustomobject]@{
        name = $_.TaskName
        marker = $_.Description
        args = $_.Actions[0].Arguments
        state = [string]$_.State
        minutes = [Xml.XmlConvert]::ToTimeSpan($_.Triggers[0].Repetition.Interval).TotalMinutes
        next = if ($info.NextRunTime) { $info.NextRunTime.ToString('HH:mm · dd/MM') } else { '' }
        result = $info.LastTaskResult
    }
})
ConvertTo-Json -InputObject $tasks -Compress
"""

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$name = $env:SST_TASK_NAME
$existing = Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and ($existing.Description -ne $env:SST_MARKER)) {throw 'Foreign task'}
if ($env:SST_PREVIOUS -and (!$existing -or $existing.Actions[0].Arguments -cne $env:SST_PREVIOUS)) {throw 'Schedule changed'}
switch ($env:SST_OPERATION) {
    'status' { if ($existing) { Write-Output $existing.State } else { Write-Output 'Off' } }
    'stop' { if ($existing) { Unregister-ScheduledTask -TaskPath '\' -TaskName $name -Confirm:$false } }
    { $_ -in 'start','update' } {
        if ($existing -and ($_ -eq 'start' -or $existing.State -eq 'Running')) {throw 'Already registered or running'}
        $update = $_ -eq 'update'
        $action = New-ScheduledTaskAction -Execute $env:SST_PYTHON -Argument $env:SST_ARGS
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(15) -RepetitionInterval (New-TimeSpan -Minutes ([int]$env:SST_MINUTES))
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours ([int]$env:SST_HOURS))
        Register-ScheduledTask -Force:$update -TaskName $name -Description $env:SST_MARKER -Action $action -Trigger $trigger -Settings $settings | Out-Null
    }
    default {throw 'Invalid operation'}
}
"""


def identity(root, db, slug):
    script = Path(__file__).resolve()
    signature = hashlib.sha256(str((str(script), str(root), str(db), slug)).encode()).hexdigest()[:18]
    name = "SStoryTool-" + ("Follow-" if slug else "Calendar-") + signature
    return name, "Studio " + signature


def schedules(root, db):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", LIST],
        capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise ValueError("Không đọc được lịch Windows.")
    items = []
    prefix = subprocess.list2cmdline(["-X", "utf8", str(Path(__file__).resolve()), str(root), str(db)]) + " "
    for item in json.loads(result.stdout.decode("utf-8-sig")):
        if not item["args"].startswith(prefix):
            continue
        slug, value = item["args"][len(prefix):].rsplit(" ", 1)
        if slug == follow.GROUP:
            plan = follow.decode(value)
            anchor = plan["anchor"]
            item.update(targets=plan["targets"], workers=plan["workers"])
        else:
            # Old installs scheduled one Page at a time. Upgrade the same task on save.
            anchor = slug.strip('"')
            item.update(targets={anchor: None}, workers=1, owner=value)
        if anchor and identity(root, db, anchor) == (item["name"], item["marker"]):
            item.update(anchor=anchor, minutes=int(item["minutes"]))
            items.append(item)
    return items


def task(operation, root, db, slug="", owner="", *, plan=None, previous=""):
    if operation not in ("start", "stop", "status", "update"):
        raise ValueError("Lệnh lịch không hợp lệ.")
    if operation == "update" and not (plan and previous and slug):
        raise ValueError("Thiếu lịch Follow-up cũ.")
    script = Path(__file__).resolve()
    name, marker = identity(root, db, slug)
    python = Path(sys.executable).with_name("pythonw.exe")
    args = ["-X", "utf8", str(script), str(root), str(db), slug, str(owner)]
    if plan:
        args[-2:] = [follow.GROUP, follow.encode(plan)]
    arguments = subprocess.list2cmdline(args)
    if len(arguments) > 30000:
        raise ValueError("Danh sách Fanpage quá dài. Hãy giảm số Trang.")
    env = dict(
        os.environ,
        SST_PYTHON=str(python),
        SST_ARGS=arguments,
        SST_PREVIOUS=previous,
        SST_HOURS="24" if plan else "1",
        SST_MINUTES=str(plan["minutes"]) if plan else ("60" if slug else "1"),
        SST_OPERATION=operation,
        SST_TASK_NAME=name,
        SST_MARKER=marker,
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

    if slug == follow.GROUP:
        import studio_views as views
        from datetime import datetime

        plan = follow.decode(owner)
        started = datetime.now(views.VN)
        try:
            follow.run_batch(root, plan)
        finally:
            if (root / "pages").is_dir():
                views.scheduled(root, plan, started)
    elif slug:
        p = data.page(root, slug)
        if str(p["fb_uid"]) != owner:
            raise ValueError("Tài khoản quản lý đã đổi.")
        data.run(root, ["studio-follow", slug])
    else:
        import studio_jobs as jobs

        jobs.tick(db, root)


if __name__ == "__main__":
    _, base, file, page, uid = sys.argv
    run(Path(base), Path(file), page, uid)

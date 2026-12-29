"""SStoryTool redesign shell.

This module owns presentation-only work for the redesigned UI. It intentionally
does not read/write story data except for read-only dashboard summaries and does
not alter the existing pipeline, provider, database, or file formats.
"""

from __future__ import annotations

import html
import os
from datetime import datetime
from pathlib import Path

import streamlit as st


MOCK_UI = os.environ.get("SSTORY_UI_MOCK") == "1"

VIEW_LABELS = {
    "overview": "Tổng quan",
    "stories": "Stories",
    "queue": "Hàng đợi",
    "create": "Tạo story",
    "assets": "Media",
    "audio": "Âm thanh",
    "presets": "Presets",
    "accounts": "Tài khoản",
    "pages": "Fanpage",
    "calendar": "Lịch đăng",
    "history": "Lịch sử",
    "stock": "Kho story",
    "auto": "Autopost",
    "follow": "Follow-up",
    "repost": "Auto Repost",
    "reports": "Báo cáo",
    "sync": "Đồng bộ",
    "admin": "Bảo trì",
    "settings": "Cấu hình",
}
VIEW_LEGACY = {
    "overview": "Tạo bài",
    "stories": "Grid",
    "queue": "Grid",
    "create": "Tạo bài",
    "assets": "Grid",
    "audio": "Cấu hình",
    "presets": "Cấu hình",
    "settings": "Cấu hình",
}
LEGACY_VIEW = {"Tạo bài": "create", "Grid": "stories", "Cấu hình": "settings"}

_CSS = r"""<style>
:root {
  --sst-bg:#101317; --sst-deep:#0b0e11; --sst-surface:#171c21; --sst-raised:#1c2229;
  --sst-soft:#20272f; --sst-line:rgba(237,243,246,.10); --sst-line-strong:rgba(237,243,246,.18);
  --sst-text:#f1f3f4; --sst-muted:#929ba4; --sst-muted-strong:#b7c0c6;
  --sst-amber:#f1aa5b; --sst-amber-soft:rgba(241,170,91,.13);
  --sst-cyan:#7bd9db; --sst-cyan-soft:rgba(123,217,219,.13);
  --sst-green:#91d4a0; --sst-green-soft:rgba(145,212,160,.13);
  --sst-red:#f08c87; --sst-red-soft:rgba(240,140,135,.13);
}
.stApp { background:var(--sst-bg)!important; color:var(--sst-text)!important; }
header[data-testid="stHeader"] { display:none!important; }
div[data-testid="stDecoration"], div[data-testid="stStatusWidget"] { display:none!important; }
section[data-testid="stSidebar"] { background:rgba(13,16,19,.96)!important; border-right:1px solid var(--sst-line)!important; }
section[data-testid="stSidebar"] { width:258px!important; min-width:258px!important; transform:translateX(0)!important; }
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] { display:none!important; }
section[data-testid="stSidebar"] > div:first-child { padding:1.4rem 1rem 1rem!important; }
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { overflow-y:auto!important; overflow-x:hidden!important; scrollbar-width:none; }
section[data-testid="stSidebar"] [data-testid="stSidebarContent"]::-webkit-scrollbar { width:0!important; height:0!important; }
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap:.35rem!important; }
section[data-testid="stSidebar"] [data-testid="stElementContainer"] { margin:0!important; padding:0!important; }
html, body, [class*="css"] { -webkit-font-smoothing:antialiased; letter-spacing:-.01em; }
.stApp { font-family:Inter,system-ui,"Segoe UI",sans-serif; }
h1,h2,h3 { color:var(--sst-text)!important; letter-spacing:-.035em!important; }
h1 { font-weight:750!important; }
h2,h3 { font-weight:720!important; }

/* Sidebar */
.sst-brand { display:flex; align-items:center; gap:11px; padding:0 8px 18px; border-bottom:1px solid var(--sst-line); }
.sst-brand-mark { display:grid; width:34px; height:34px; place-items:center; border-radius:11px; background:linear-gradient(140deg,#f8bf6c,#bb6a3c); color:#16100b; font-size:19px; font-weight:900; box-shadow:0 6px 22px rgba(241,170,91,.2); }
.sst-brand-name { margin:0; color:#f8f8f7; font-size:13px; font-weight:800; letter-spacing:.12em; white-space:nowrap; }
.sst-brand-name span { color:var(--sst-amber); }
.sst-brand-version { margin:4px 0 0; color:#6f7982; font-size:10px; font-weight:700; letter-spacing:.11em; white-space:nowrap; }
.sst-workspace { display:flex; align-items:center; gap:10px; margin:24px 2px 20px; padding:10px 9px; border:1px solid var(--sst-line); border-radius:12px; background:rgba(255,255,255,.025); }
.sst-workspace-icon { display:grid; width:29px; height:29px; place-items:center; border-radius:9px; background:linear-gradient(145deg,#273e4d,#1c2c37); color:var(--sst-cyan); font-size:14px; }
.sst-workspace-copy { min-width:0; }
.sst-workspace-copy small,.sst-workspace-copy strong { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.sst-workspace-copy small { color:var(--sst-muted); font-size:10px; }
.sst-workspace-copy strong { margin-top:3px; color:var(--sst-text); font-size:12px; }
.sst-nav-label { padding:8px 12px 7px; color:#68717a; font-size:10px; font-weight:800; letter-spacing:.15em; text-transform:uppercase; }
.sst-nav-anchor { display:flex; align-items:center; gap:12px; min-height:38px; margin:0 0 5px; padding:0 12px; border:1px solid transparent; border-radius:10px; background:transparent; color:var(--sst-muted)!important; font-size:13px; font-weight:650; text-decoration:none!important; transition:background .18s ease,border-color .18s ease,color .18s ease; }
.sst-nav-anchor:hover { border-color:var(--sst-line); background:rgba(255,255,255,.035); color:var(--sst-text)!important; }
.sst-nav-anchor.is-active { border-color:rgba(241,170,91,.17); background:linear-gradient(90deg,rgba(241,170,91,.15),rgba(241,170,91,.035)); color:#f7ddbf!important; }
.sst-nav-icon { display:grid; width:20px; height:20px; place-items:center; color:currentColor; }
.sst-nav-text { flex:1; }
.sst-nav-count { min-width:20px; padding:2px 5px; border-radius:5px; background:rgba(255,255,255,.055); color:#7d8890; font-size:11px; font-weight:700; text-align:center; }
.sst-nav-anchor.is-active .sst-nav-count { background:rgba(241,170,91,.13); color:var(--sst-amber); }
section[data-testid="stSidebar"] div[data-testid="stButton"] { margin:0 0 5px!important; }
section[data-testid="stSidebar"] div[data-testid="stButton"] button { min-height:38px!important; justify-content:flex-start!important; padding:0 12px!important; border:1px solid transparent!important; border-radius:10px!important; background:transparent!important; color:var(--sst-muted)!important; font-size:13px!important; font-weight:650!important; box-shadow:none!important; }
section[data-testid="stSidebar"] div[data-testid="stButton"] button:hover { border-color:var(--sst-line)!important; background:rgba(255,255,255,.035)!important; color:var(--sst-text)!important; transform:none!important; }
section[data-testid="stSidebar"] div[data-testid="stButton"] button[kind="primary"] { border-color:rgba(241,170,91,.28)!important; background:linear-gradient(90deg,rgba(241,170,91,.15),rgba(241,170,91,.035))!important; color:#f7ddbf!important; }
section[data-testid="stSidebar"] [data-testid="stRadio"] { display:none!important; }
.sst-mode { margin-top:max(24px, calc(100vh - 794px)); padding:14px; border:1px solid rgba(123,217,219,.13); border-radius:13px; background:linear-gradient(140deg,rgba(123,217,219,.09),rgba(123,217,219,.02)); }
.sst-mode-top { display:flex; align-items:center; gap:6px; color:#7fa1a4; font-size:10px; font-weight:800; letter-spacing:.13em; }
.sst-live { margin-left:auto; color:var(--sst-cyan); }
.sst-mode strong { display:block; margin-top:12px; color:#dde8e9; font-size:12px; }
.sst-mode p { margin:7px 0 0; color:#78898b!important; font-size:11px!important; line-height:1.5; }
.sst-dot { display:inline-block; width:7px; height:7px; border-radius:50%; background:var(--sst-cyan); box-shadow:0 0 0 3px rgba(123,217,219,.1); }
.sst-sidebar-note { margin:13px 8px 0; color:#5d6870!important; font-size:10px!important; }
.sst-sidebar-spacer { height:166px; flex:1 0 auto; }
section[data-testid="stSidebar"] .st-key-sst_sidebar_collapse div[data-testid="stButton"] > button { min-height:36px!important; border:1px solid var(--sst-line)!important; background:rgba(255,255,255,.025)!important; color:var(--sst-muted)!important; font-size:11px!important; }
section[data-testid="stSidebar"] .st-key-sst_sidebar_collapse div[data-testid="stButton"] > button:hover { border-color:rgba(241,170,91,.35)!important; background:rgba(241,170,91,.08)!important; color:var(--sst-text)!important; }

/* Main shell / page header */
.block-container { max-width:1480px!important; padding-top:0!important; padding-right:3rem!important; padding-left:3rem!important; }
.sst-topline { display:flex; align-items:center; justify-content:space-between; margin-bottom:18px; padding-bottom:12px; border-bottom:1px solid var(--sst-line); color:#6f7a82; font-size:10px; font-weight:800; letter-spacing:.12em; }
.sst-topline strong { color:#c7cdd0; }
.sst-session { display:flex; align-items:center; gap:7px; color:#879197; font-size:10px; letter-spacing:.08em; }
.sst-topbar { display:flex; align-items:center; justify-content:space-between; min-height:78px; margin:0 -3rem 34px; padding:0 3rem; border-bottom:1px solid var(--sst-line); }
.sst-topbar-rule { height:1px; margin:0 -3rem 34px; background:var(--sst-line); }
.sst-topbar-copy { color:#6f7a82; font-size:10px; font-weight:800; letter-spacing:.12em; }
.sst-topbar-copy strong { color:#c7cdd0; }
.sst-topbar-session { color:#879197; font-size:10px; font-weight:800; letter-spacing:.1em; }
.sst-topbar-session .sst-dot { margin-right:7px; }
.sst-topbar-actions { display:flex; align-items:center; gap:10px; }
.sst-top-action { display:grid; width:34px; height:34px; place-items:center; border:1px solid var(--sst-line); border-radius:9px; background:rgba(255,255,255,.025); color:var(--sst-muted); font-size:15px; }
.sst-avatar { display:grid; width:33px; height:33px; place-items:center; border-radius:50%; background:linear-gradient(145deg,#4a3930,#27323a); color:#e5cbb5; font-size:12px; font-weight:800; }
.sst-heading-actions { display:flex; justify-content:flex-end; gap:8px; margin:-10px 0 22px; }
.sst-action-link { display:flex; min-height:34px; align-items:center; justify-content:center; padding:0 12px; border:1px solid var(--sst-line); border-radius:9px; background:rgba(255,255,255,.035); color:var(--sst-muted-strong)!important; font-size:12px; font-weight:750; text-decoration:none!important; white-space:nowrap; }
.sst-action-link:hover { border-color:var(--sst-line-strong); background:rgba(255,255,255,.07); color:var(--sst-text)!important; }
.sst-action-link.is-primary { border-color:#e1a158; background:var(--sst-amber); color:#23170e!important; box-shadow:0 7px 20px rgba(241,170,91,.12); }
.sst-page-head { display:flex; align-items:flex-end; justify-content:space-between; gap:20px; margin-bottom:25px; }
.sst-eyebrow { margin:0 0 9px; color:var(--sst-amber)!important; font-size:10px!important; font-weight:850!important; letter-spacing:.17em!important; text-transform:uppercase; }
.sst-page-head h1 { margin:0; color:#f3f5f5!important; font-size:clamp(28px,3vw,41px)!important; line-height:1.03; }
.sst-page-head p:not(.sst-eyebrow) { max-width:650px; margin:10px 0 0; color:var(--sst-muted)!important; font-size:14px!important; line-height:1.6; }
.sst-subhead { display:flex; align-items:center; justify-content:space-between; gap:14px; margin:22px 0 10px; padding-bottom:7px; border-bottom:1px solid var(--sst-line); }
.sst-subhead strong { color:var(--sst-text); font-size:14px; }
.sst-subhead span { color:var(--sst-muted); font-size:11px; }

/* Streamlit controls */
div[data-testid="stButton"] > button { min-height:38px!important; border:1px solid var(--sst-line)!important; border-radius:9px!important; background:rgba(255,255,255,.035)!important; color:var(--sst-muted-strong)!important; font-size:13px!important; font-weight:750!important; transition:background .18s ease,border-color .18s ease,color .18s ease,transform .18s ease!important; }
div[data-testid="stButton"] > button:hover { border-color:var(--sst-line-strong)!important; background:rgba(255,255,255,.07)!important; color:var(--sst-text)!important; transform:translateY(-1px)!important; }
div[data-testid="stButton"] > button[kind="primary"] { border-color:#e1a158!important; background:var(--sst-amber)!important; color:#23170e!important; box-shadow:0 7px 20px rgba(241,170,91,.12)!important; }
div[data-testid="stButton"] > button[kind="primary"]:hover { background:#f5bb70!important; }
input[type="text"],input[type="number"],textarea,select,div[data-baseweb="input"] input,div[data-baseweb="textarea"] textarea { background:#11161b!important; color:var(--sst-text)!important; border:1px solid var(--sst-line)!important; border-radius:8px!important; }
div[data-baseweb="input"]:focus-within,div[data-baseweb="textarea"]:focus-within,div[data-baseweb="select"]:focus-within { border-color:rgba(241,170,91,.6)!important; box-shadow:0 0 0 3px rgba(241,170,91,.08)!important; }
div[data-baseweb="select"] > div { background:#11161b!important; border:1px solid var(--sst-line)!important; border-radius:8px!important; color:var(--sst-text)!important; }
div[data-baseweb="select"] svg { color:var(--sst-muted)!important; }
div[data-baseweb="popover"] [role="listbox"] { background:var(--sst-raised)!important; border:1px solid var(--sst-line-strong)!important; }
div[data-baseweb="popover"] [role="option"] { color:var(--sst-text)!important; }
div[data-baseweb="popover"] [role="option"]:hover { background:var(--sst-soft)!important; }
div[data-testid="stAlert"] { border-radius:10px!important; border-width:1px!important; }
div[data-testid="stAlert"][data-baseweb="notification"][kind="positive"] { background:var(--sst-green-soft)!important; border-color:rgba(145,212,160,.32)!important; color:var(--sst-green)!important; }
div[data-testid="stAlert"][data-baseweb="notification"][kind="negative"] { background:var(--sst-red-soft)!important; border-color:rgba(240,140,135,.32)!important; color:var(--sst-red)!important; }
div[data-testid="stAlert"][data-baseweb="notification"][kind="warning"] { background:var(--sst-amber-soft)!important; border-color:rgba(241,170,91,.32)!important; color:var(--sst-amber)!important; }
div[data-testid="stAlert"][data-baseweb="notification"][kind="info"] { background:var(--sst-cyan-soft)!important; border-color:rgba(123,217,219,.28)!important; color:var(--sst-cyan)!important; }
div[data-testid="stCodeBlock"],div[data-testid="stExpander"] { background:var(--sst-surface)!important; border:1px solid var(--sst-line)!important; border-radius:12px!important; }
div[data-testid="stCodeBlock"] pre { color:var(--sst-text)!important; }
div[data-testid="stTabs"] [role="tablist"] { display:flex!important; gap:4px!important; padding:5px!important; border:1px solid var(--sst-line)!important; border-radius:11px!important; background:rgba(255,255,255,.02)!important; }
div[data-testid="stTabs"] [role="tab"] { display:flex!important; min-height:34px!important; align-items:center!important; justify-content:center!important; margin:0 2px!important; padding:0 14px!important; border-radius:7px!important; color:var(--sst-muted)!important; font-size:11px!important; font-weight:750!important; white-space:nowrap!important; }
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background:rgba(255,255,255,.07)!important; color:var(--sst-text)!important; }
div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { background:rgba(255,255,255,.07)!important; color:var(--sst-text)!important; }
div[data-testid="stDataFrame"] { border:1px solid var(--sst-line); border-radius:12px; overflow:hidden; }
.stCaption,div[data-testid="stCaptionContainer"] p { color:#68737b!important; }
* { scrollbar-color:#33414b var(--sst-deep); scrollbar-width:thin; }
::-webkit-scrollbar { width:7px; height:7px; }
::-webkit-scrollbar-track { background:var(--sst-deep); }
::-webkit-scrollbar-thumb { background:#33414b; border-radius:4px; }
::-webkit-scrollbar-thumb:hover { background:var(--sst-amber); }

/* Dashboard cards */
.sst-metrics { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin-bottom:16px; }
.sst-metric,.sst-card { border:1px solid var(--sst-line); border-radius:14px; background:linear-gradient(145deg,rgba(255,255,255,.045),rgba(255,255,255,.017)); }
.sst-metric { position:relative; overflow:hidden; min-height:104px; padding:17px 18px; }
.sst-metric::after { position:absolute; right:-23px; bottom:-36px; width:94px; height:94px; border:1px solid rgba(255,255,255,.04); border-radius:50%; content:""; }
.sst-metric-label { display:flex; align-items:center; gap:7px; color:var(--sst-muted); font-size:11px; font-weight:700; }
.sst-metric-value { display:block; margin-top:12px; color:var(--sst-text); font-size:28px; font-weight:700; letter-spacing:-.055em; }
.sst-metric-note { display:block; margin-top:3px; color:#68737b; font-size:10px; }
.sst-metric.is-cyan .sst-metric-value { color:var(--sst-cyan); }.sst-metric.is-amber .sst-metric-value { color:var(--sst-amber); }.sst-metric.is-green .sst-metric-value { color:var(--sst-green); }.sst-metric.is-red .sst-metric-value { color:var(--sst-red); }
.sst-card { padding:18px; margin-bottom:14px; box-shadow:0 7px 20px rgba(0,0,0,.06); }
.sst-card-head { display:flex; align-items:center; justify-content:space-between; gap:14px; padding-bottom:13px; margin-bottom:14px; border-bottom:1px solid var(--sst-line); }
.sst-card-head strong { color:var(--sst-text); font-size:14px; }.sst-card-head span { color:var(--sst-muted); font-size:11px; }.sst-card-head > div > span { display:block; margin-top:4px; }
.sst-card-muted { color:var(--sst-muted)!important; font-size:11px!important; }
.sst-card-grid { display:grid; grid-template-columns:minmax(0,1.45fr) minmax(300px,.85fr); gap:14px; }
.sst-pipeline { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:9px; }
.sst-pipeline-step { position:relative; padding:12px; border:1px solid var(--sst-line); border-radius:10px; background:rgba(255,255,255,.024); }
.sst-pipeline-step.is-done { border-color:rgba(145,212,160,.25); background:var(--sst-green-soft); }.sst-pipeline-step.is-running { border-color:rgba(241,170,91,.36); background:var(--sst-amber-soft); }.sst-pipeline-step.is-review { border-color:rgba(240,140,135,.27); background:var(--sst-red-soft); }
.sst-step-kicker { display:flex; align-items:center; justify-content:space-between; gap:5px; color:var(--sst-muted); font-size:10px; font-weight:800; letter-spacing:.08em; }.sst-step-kicker strong { color:var(--sst-amber); }.sst-step-kicker span { color:var(--sst-muted); }
.sst-pipeline-step strong { display:block; color:var(--sst-amber); font-size:10px; letter-spacing:.08em; }.sst-pipeline-step b { display:block; margin-top:11px; color:var(--sst-text); font-size:13px; }.sst-pipeline-step small { display:block; margin-top:4px; color:var(--sst-muted); font-size:10px; }.sst-progress { height:4px; margin-top:11px; overflow:hidden; border-radius:99px; background:rgba(255,255,255,.08); }.sst-progress i { display:block; height:100%; border-radius:inherit; background:var(--sst-amber); }
.sst-list { display:grid; gap:10px; }.sst-list-row { display:flex; align-items:center; gap:10px; padding:10px 0; border-bottom:1px solid var(--sst-line); }.sst-list-row:last-child { border-bottom:0; }.sst-list-row strong { display:block; color:var(--sst-muted-strong); font-size:11px; }.sst-list-row small { display:block; margin-top:3px; color:#68737b; font-size:10px; }
.sst-badge { display:inline-flex; align-items:center; gap:6px; min-height:22px; padding:0 8px; border-radius:6px; font-size:10px; font-weight:800; white-space:nowrap; }.sst-badge.done { background:var(--sst-green-soft); color:var(--sst-green); }.sst-badge.running { background:var(--sst-amber-soft); color:var(--sst-amber); }.sst-badge.review { background:var(--sst-red-soft); color:var(--sst-red); }.sst-badge.queued { background:var(--sst-cyan-soft); color:var(--sst-cyan); }.sst-badge.neutral { background:rgba(255,255,255,.06); color:#9ba4a8; }
.sst-empty { padding:24px; border:1px dashed var(--sst-line-strong); border-radius:12px; color:var(--sst-muted); text-align:center; }.sst-empty strong { display:block; margin-bottom:6px; color:var(--sst-muted-strong); font-size:13px; }
.sst-activity-list { display:grid; gap:2px; }.sst-activity { display:grid; grid-template-columns:9px minmax(0,1fr) auto; align-items:start; gap:10px; padding:10px 0; border-bottom:1px solid var(--sst-line); }.sst-activity:last-child { border-bottom:0; }.sst-activity-dot { width:7px; height:7px; margin-top:5px; border-radius:50%; background:#64717b; }.sst-activity.is-green .sst-activity-dot { background:var(--sst-green); box-shadow:0 0 0 3px rgba(145,212,160,.1); }.sst-activity.is-amber .sst-activity-dot { background:var(--sst-amber); box-shadow:0 0 0 3px rgba(241,170,91,.1); }.sst-activity strong { display:block; color:var(--sst-muted-strong); font-size:11px; }.sst-activity p { margin:4px 0 0; color:#68737b!important; font-size:10px!important; line-height:1.45; }.sst-activity time { color:#68737b; font-size:10px; white-space:nowrap; }
.sst-card-link { border:0; background:transparent; color:var(--sst-amber); font-size:11px; font-weight:750; cursor:pointer; }
.sst-queue-list { display:grid; gap:8px; }.sst-queue-row { display:flex; align-items:center; gap:10px; padding:10px 0; border-bottom:1px solid var(--sst-line); }.sst-queue-row:last-child { border-bottom:0; }.sst-queue-thumb { width:28px; height:36px; flex:0 0 28px; border-radius:7px; background:linear-gradient(155deg,#c4815b,#4c3032 50%,#1f2029); }.sst-queue-thumb.tone-2 { background:linear-gradient(155deg,#9e725b,#334b58 50%,#1f2029); }.sst-queue-thumb.tone-3 { background:linear-gradient(155deg,#d0a85f,#71443a 50%,#222530); }.sst-queue-copy { min-width:0; flex:1; }.sst-queue-copy strong,.sst-queue-copy span { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }.sst-queue-copy strong { color:var(--sst-muted-strong); font-size:11px; }.sst-queue-copy span { margin-top:3px; color:#68737b; font-size:10px; }.sst-queue-percent { color:var(--sst-muted); font-size:10px; white-space:nowrap; }
.sst-heading-actions div[data-testid="stButton"] > button { min-height:34px!important; padding:0 12px!important; font-size:12px!important; }
.sst-topbar-actions div[data-testid="stButton"] > button { min-width:34px!important; width:34px!important; min-height:34px!important; padding:0!important; border-radius:9px!important; font-size:14px!important; }
.sst-topbar-actions [data-testid="column"] { min-width:34px; }
div[data-testid="stRadio"] div[role="radiogroup"] { gap:5px; padding:5px; border:1px solid var(--sst-line); border-radius:11px; background:rgba(255,255,255,.02); }
div[data-testid="stRadio"] label { min-height:30px; padding:4px 10px; border-radius:7px; color:var(--sst-muted)!important; font-size:11px!important; font-weight:750!important; }
div[data-testid="stRadio"] label:has(input:checked) { background:rgba(255,255,255,.07); color:var(--sst-text)!important; }
div[data-testid="stRadio"] label > div:first-child { display:none; }
@media (max-width:1100px) { .block-container { padding-right:1.5rem!important; padding-left:1.5rem!important; }.sst-metrics { grid-template-columns:repeat(2,minmax(0,1fr)); }.sst-card-grid { grid-template-columns:1fr; }.sst-pipeline { grid-template-columns:repeat(3,minmax(0,1fr)); } }
@media (max-width:700px) { .block-container { padding-right:1rem!important; padding-left:1rem!important; }.sst-page-head { display:block; }.sst-pipeline { grid-template-columns:1fr; }.sst-metrics { grid-template-columns:repeat(2,minmax(0,1fr)); }.sst-topline,.sst-topbar { display:none; } }
</style>"""


def apply_global_css() -> None:
    st.html(_CSS)
    st.html("<style>" + Path(__file__).with_name("shell.css").read_text(encoding="utf-8") + "</style>")
    st.html("<style>" + Path(__file__).with_name("studio.css").read_text(encoding="utf-8") + "</style>")
    if st.session_state.get("sst_sidebar_collapsed"):
        st.html(
            """<style>
            section#stSidebar[data-testid="stSidebar"] { width:78px!important; min-width:78px!important; }
            #stSidebar .st-key-sst-collapse-shell { position:static; width:100%; }
            section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { overflow:hidden!important; padding:1rem .55rem!important; }
            section[data-testid="stSidebar"] .sst-brand { justify-content:center; padding:0 0 16px; }
            section[data-testid="stSidebar"] .sst-brand > div:not(.sst-brand-mark),
            section[data-testid="stSidebar"] .sst-workspace-copy,
            section[data-testid="stSidebar"] .sst-workspace > span,
            section[data-testid="stSidebar"] .sst-nav-label,
            section[data-testid="stSidebar"] .sst-mode,
            section[data-testid="stSidebar"] [class*="st-key-sst_nav_"] button::after,
            section[data-testid="stSidebar"] .sst-sidebar-note { display:none!important; }
            #stSidebar [class*="st-key-sst_nav_"] button > div { position:absolute; clip-path:inset(100%); }
            #stSidebar .sst-workspace { justify-content:center; margin:18px 0 16px; padding:8px; }
            #stSidebar [class*="st-key-sst_nav_"] button { justify-content:center!important; padding:0!important; }
            </style>""",
        )


def _safe(value) -> str:
    return html.escape(str(value or ""))


def page_header(eyebrow: str, title: str, description: str) -> None:
    st.markdown(
        f"<div class='sst-page-head'><div><p class='sst-eyebrow'>{_safe(eyebrow)}</p>"
        f"<h1>{_safe(title)}</h1><p>{_safe(description)}</p></div></div>",
        unsafe_allow_html=True,
    )


def heading(eyebrow, title, description, *, actions=1):
    """Keep the title and native action widgets on one row."""
    with st.container(key="sst-heading"):
        columns = st.columns([max(2, 6 - actions)] + [1.35] * actions, vertical_alignment="bottom", gap="small")
        with columns[0]:
            page_header(eyebrow, title, description)
    return columns[1:]


def nav_button(column, label, view, key, primary=False):
    column.button(label, key=key, type="primary" if primary else "secondary",
                  use_container_width=True, on_click=_set_nav_from_sidebar, args=(view,))


def render_topline(view: str) -> None:
    """Render the compact context bar shared by every redesigned screen."""
    label = VIEW_LABELS.get(view, "SSTORYTOOL")
    import stories as stories_module

    root = stories_module.current()
    total = len(stories_module.list_story_ids(root)) if root else 0
    import studio_ui
    if st.session_state.get("studio_menu_open"):
        st.html("<style>@media(max-width:768px){body section#stSidebar[data-testid=stSidebar]{display:flex!important;visibility:visible!important;position:fixed!important;inset:0 auto 0 0!important;z-index:990!important;background:#0d1013!important;box-shadow:0 0 0 100vw #05080ca8}}</style>")
    st.button("☰", key="studio_menu", help="Menu", on_click=_toggle_menu)
    left, session, finder, search, notice, avatar = st.columns([3.5, 2.3, 1.3, .45, .45, .45], vertical_alignment="center", gap="small")
    with left:
        st.markdown(f"<div class='sst-topbar-copy'>SSTORY TOOL <span style='color:#3f484f'>/</span> <strong>{_safe(label.upper())}</strong></div>", unsafe_allow_html=True)
    with session:
        session_name = "MOCK DATA" if MOCK_UI else "LOCAL SESSION"
        st.markdown(f"<div class='sst-topbar-session'><span class='sst-dot'></span>{session_name} <span style='color:#465159'>|</span> {total} STORIES</div>", unsafe_allow_html=True)
    if finder.button("Khám phá",key="studio_finder",use_container_width=True):
        studio_ui.explore()
    with search:
        st.button("⌕", key="sst_top_search", help="Mở Stories", on_click=_set_nav_from_sidebar, args=("stories",))
    with notice:
        if st.button("•", key="sst_top_notice", help="Làm mới và kiểm tra thông báo"):
            import studio_data
            studio_ui.read_manager.clear()
            snapshot = studio_ui.read_manager(studio_data.manager())
            issues = sum(p.get("status") in ("failed","posting") for p in snapshot.posts)
            st.toast(f"{issues} bài cần đối soát · {len(snapshot.warnings)} cảnh báo dữ liệu")
    with avatar:
        st.markdown("<div class='sst-avatar'>SN</div>", unsafe_allow_html=True)
    st.markdown("<div class='sst-topbar-rule'></div>", unsafe_allow_html=True)


def _legacy_for_view(view: str) -> str:
    return VIEW_LEGACY.get(view, "Tạo bài")


def _set_nav_from_sidebar(view: str) -> None:
    """Update navigation before Streamlit instantiates the compatibility radio widget."""
    legacy = _legacy_for_view(view)
    st.session_state["redesign_view"] = view
    st.session_state["studio_menu_open"] = False
    st.session_state["nav_page"] = legacy
    st.session_state["_nav_radio_last"] = legacy
    st.query_params["view"] = view
    st.query_params["page"] = legacy


def _toggle_menu() -> None:
    st.session_state["studio_menu_open"] = not st.session_state.get("studio_menu_open")
    st.session_state["sst_sidebar_collapsed"] = False


def _toggle_sidebar() -> None:
    if st.session_state.get("studio_menu_open"):
        st.session_state["studio_menu_open"] = False
        return
    st.session_state["sst_sidebar_collapsed"] = not bool(st.session_state.get("sst_sidebar_collapsed"))


def sidebar_nav() -> str:
    """Render the preview navigation while retaining legacy radio keys for compatibility."""
    import stories

    pending = st.session_state.pop("pending_nav", None)
    preexisting_nav = st.session_state.get("nav_page")
    query_view = str(st.query_params.get("view") or "")
    query_page = str(st.query_params.get("page") or "")
    if pending in VIEW_LABELS:
        _set_nav_from_sidebar(pending)
    elif query_view in VIEW_LABELS and pending not in LEGACY_VIEW:
        st.session_state["redesign_view"] = query_view
        st.session_state["nav_page"] = _legacy_for_view(query_view)
        st.session_state["_nav_radio_last"] = _legacy_for_view(query_view)
    elif pending in LEGACY_VIEW:
        st.session_state["redesign_view"] = LEGACY_VIEW[pending]
        st.session_state["nav_page"] = pending
        st.session_state["_nav_radio_last"] = pending
    elif "redesign_view" not in st.session_state:
        st.session_state["redesign_view"] = (
            query_view if query_view in VIEW_LABELS else
            LEGACY_VIEW.get(query_page, LEGACY_VIEW.get(preexisting_nav, "overview"))
        )
    view = st.session_state.get("redesign_view", "overview")
    legacy = _legacy_for_view(view)
    st.session_state.setdefault("nav_page", legacy)
    st.session_state.setdefault("_nav_radio_last", st.session_state["nav_page"])

    root = stories.current()
    ws_name = root.name if root else "Chưa chọn workspace"
    ws_count = len(stories.list_story_ids(root)) if root else 0
    st.sidebar.markdown(
        "<div class='sst-brand'><div class='sst-brand-mark'>S</div><div>"
        "<p class='sst-brand-name'>S<span>STORY</span>TOOL</p>"
        f"<p class='sst-brand-version'>{'MOCK PREVIEW' if MOCK_UI else 'CONTENT STUDIO'}</p></div></div>",
        unsafe_allow_html=True,
    )
    compact = bool(st.session_state.get("sst_sidebar_collapsed"))
    with st.sidebar.container(key="sst-collapse-shell"):
        st.button(
            "›" if compact else "‹",
            help="Mở rộng sidebar" if compact else "Thu gọn sidebar",
            key="sst_sidebar_collapse",
            use_container_width=True,
            on_click=_toggle_sidebar,
        )

    st.sidebar.markdown(
        f"<div class='sst-workspace'><div class='sst-workspace-icon'></div><div class='sst-workspace-copy'>"
        f"<small>WORKSPACE ĐANG MỞ</small><strong title='{_safe(ws_name)}'><span>{_safe(ws_name)}</span> · {ws_count} stories</strong></div><span>›</span></div>",
        unsafe_allow_html=True,
    )

    import grid_actions as ga
    # The grid stores selection on each story. Worker.waiting counts steps, not stories.
    selected = ga._queued_ids(root) if root else []
    st.session_state["sst_selected_stories"] = selected
    queued = len(selected)
    st.html(f"""<style>
        #stSidebar .st-key-sst_nav_stories button::after {{ content:"{ws_count}"; }}
        #stSidebar .st-key-sst_nav_queue button::after {{ content:"{queued}"; }}
    </style>""")
    for group, keys in (("Workspace", ("overview", "stories", "queue")),
                        ("Sản xuất", ("create", "assets", "audio", "presets")),
                        ("Facebook", ("accounts", "pages", "calendar", "history")),
                        ("Tự động hóa", ("stock", "auto", "follow", "repost")),
                        ("Hệ thống", ("reports", "sync", "settings", "admin"))):
        st.sidebar.markdown(f"<div class='sst-nav-label'>{group}</div>", unsafe_allow_html=True)
        for key in keys:
            label = "Thư viện media" if key == "assets" else VIEW_LABELS[key]
            st.sidebar.button(label, key=f"sst_nav_{key}", type="primary" if view == key else "secondary",
                              use_container_width=True, on_click=_set_nav_from_sidebar, args=(key,),
                              help=label if compact else None)

    # Keep the original radio in the session so existing deep links and tests remain valid.
    choice = st.sidebar.radio("Chức năng", ["Tạo bài", "Grid", "Cấu hình"], key="nav_page", label_visibility="collapsed")
    if choice != st.session_state.get("_nav_radio_last"):
        view = LEGACY_VIEW.get(choice, view)
        st.session_state["redesign_view"] = view
    st.session_state["_nav_radio_last"] = choice

    st.query_params["view"] = view
    st.query_params["page"] = _legacy_for_view(view)
    return view


def _status(status: str, label: str) -> str:
    return f"<span class='sst-badge {status}'>{_safe(label)}</span>"


def render_overview(details=False) -> None:
    import grid
    import stories as stories_module

    root = stories_module.current()
    story_rows = stories_module.list_stories(root) if root else []
    total = len(story_rows)
    states = ("b1", "b2", "b3", "b4")
    done = sum(all(row.get(step) == "done" for step in states) for row in story_rows)
    review = sum(any(row.get(step) in {"error", "missing", "stale"} for step in states) for row in story_rows)
    flow = grid.RUNNER.snapshot()["flow_by_root"].get(str(root), {})
    running = sum("running" in steps.values() for steps in flow.values())
    if not details:
        create, refresh = heading("WORKSPACE OVERVIEW", "Tổng quan", "Tiến độ sản xuất", actions=2)
        nav_button(create, "Tạo story", "create", "sst-new", True)
        refresh.button("Làm mới", key="sst-refresh", use_container_width=True)
    metrics = [("Tổng stories", total, "Trong workspace", "cyan"), ("Đang xử lý", running, "Worker local", "amber"),
               ("Đã hoàn tất", done, "Đủ B1 – B4", "green"), ("Cần xem lại", review, "Lỗi hoặc thiếu file", "red")]
    st.markdown("<div class='sst-metrics'>" + "".join(
        f"<div class='sst-metric is-{tone}'><span class='sst-metric-label'><span class='sst-dot'></span>{_safe(label)}</span><strong class='sst-metric-value'>{value}</strong><small class='sst-metric-note'>{_safe(note)}</small></div>"
        for label, value, note, tone in metrics
    ) + "</div>", unsafe_allow_html=True)

    counts = {
        "B0": sum(1 for row in story_rows if row.get("has_input")),
        "B1": sum(1 for row in story_rows if row.get("b1") == "done"),
        "B2": sum(1 for row in story_rows if row.get("image")),
        "B3": sum(1 for row in story_rows if row.get("b3") == "done"),
        "B4": sum(1 for row in story_rows if row.get("video")),
    }
    labels = [("B0", "Import", counts["B0"]), ("B1", "Caption", counts["B1"]), ("B2", "Ảnh", counts["B2"]), ("B3", "SEO", counts["B3"]), ("B4", "Video", counts["B4"])]
    pipeline_parts = []
    for step, title, count in labels:
        progress = round(count / max(total, 1) * 100)
        status = "done" if total and count >= total else ("running" if count else "neutral")
        marker = "✓" if status == "done" else ("!" if status == "review" else "●")
        pipeline_parts.append(
            f"<div class='sst-pipeline-step is-{status}'><div class='sst-step-kicker'><strong>{step}</strong><span>{marker}</span></div>"
            f"<b>{title}</b><small>{count}/{total} đã sẵn sàng</small><div class='sst-progress'><i style='width:{progress}%'></i></div></div>"
        )
    pipeline = "".join(pipeline_parts)
    flow = dict(flow)
    for sid in st.session_state.get("sst_selected_stories", []):
        flow.setdefault(sid, {})
    active = "".join(
        f"<div class='sst-list-row'><div><strong>{_safe(sid)}</strong><small>{_safe(' · '.join(steps))}</small></div>"
        + (_status("running", "Đang chạy") if "running" in steps.values() else _status("neutral", "Đang chờ")) + "</div>"
        for sid, steps in list(flow.items())[:4]
    ) or "<div class='sst-empty'><strong>Hàng đợi trống</strong>Chọn story trong Stories để chạy pipeline.</div>"
    recent = "".join(
        f"<div class='sst-list-row'><div><strong>{_safe(row['topic'] or row['id'])}</strong>"
        f"<small>{_safe(row['id'])} · {_safe(row['status'])}</small></div>"
        f"<small>{datetime.fromtimestamp(row['updated_at']):%d/%m %H:%M}</small></div>"
        for row in sorted(story_rows, key=lambda r: r["updated_at"], reverse=True)[:4]
    ) or "<div class='sst-empty'><strong>Chưa có hoạt động</strong>Story vừa cập nhật sẽ xuất hiện ở đây.</div>"
    with st.container(key="sst-pipeline", border=True):
        title, action = st.columns([4, 1], vertical_alignment="center")
        with title:
            settings_card("Pipeline workspace", f"Tiến độ tổng hợp của {total} story đang mở")
        nav_button(action, "Hàng đợi ›", "queue", "sst-jobs")
        st.markdown(f"<div class='sst-pipeline'>{pipeline}</div>", unsafe_allow_html=True)
    left, right = st.columns([1.3, 1])
    for col, title, note, body in ((left, "Đang xử lý", "Tác vụ của workspace", active),
                                   (right, "Hoạt động gần đây", "Stories vừa cập nhật", recent)):
        with col.container(border=True):
            settings_card(title, note)
            st.markdown(body, unsafe_allow_html=True)


def render_queue() -> None:
    import grid
    import stories as stories_module

    root = stories_module.current()
    runner = grid.RUNNER
    snap = runner.snapshot()
    mode, action = heading("PIPELINE QUEUE", "Hàng đợi xử lý",
                           "Theo dõi các bước đang chạy trong workspace. Tạm dừng áp dụng cho mọi workspace.", actions=2)
    if snap["paused"]:
        mode.button("Tiếp tục tất cả", on_click=runner.resume, type="primary", use_container_width=True)
    else:
        mode.button("Tạm dừng tất cả", on_click=runner.pause, disabled=not snap["busy"], use_container_width=True)
    nav_button(action, "Mở Stories", "stories", "sst-stories", True)
    selected = st.session_state.get("sst_selected_stories", [])
    ws = snap["workspaces"].get(str(root), {})
    metrics = [("Đang chạy", len(ws.get("running", [])), "amber"), ("Đang chờ", ws.get("waiting", 0), "cyan"),
               ("Đã xử lý", ws.get("done", 0), "green"), ("Tổng tác vụ", ws.get("total", 0), "neutral")]
    st.markdown("<div class='sst-metrics'>" + "".join(
        f"<div class='sst-metric is-{tone}'><span class='sst-metric-label'><i class='sst-dot'></i>{label}</span>"
        f"<strong class='sst-metric-value'>{value}</strong></div>" for label, value, tone in metrics
    ) + "</div>", unsafe_allow_html=True)
    with st.container(border=True):
        settings_card("Pipeline jobs", root.name if root else "Chưa chọn workspace", f"{len(selected)} story đã xếp hàng")
        if snap["paused"]:
            st.warning("Đã tạm dừng. Các bước đang chạy sẽ hoàn tất trước khi dừng.")
        rows = "".join(
            f"<div class='sst-list-row'><strong>{_safe(sid)}</strong><span>{_safe(step.upper())}</span>"
            + (_status("running", "Đang chạy") if state == "running" else _status("neutral", "Đang chờ")) + "</div>"
            for sid, steps in snap["flow_by_root"].get(str(root), {}).items() for step, state in steps.items()
        )
        rows += "".join(
            f"<div class='sst-list-row'><strong>{_safe(sid)}</strong>{_status('queued', 'Đã xếp hàng')}</div>"
            for sid in selected if sid not in snap["flow_by_root"].get(str(root), {})
        )
        st.markdown(rows or "<div class='sst-empty'><strong>Hàng đợi đang trống</strong>Chọn story và bấm chạy trong Stories.</div>", unsafe_allow_html=True)
    with st.container(border=True):
        title, refresh = st.columns([4, 1])
        with title:
            settings_card("Log phiên", "20 dòng gần nhất của worker trên máy")
        refresh.button("Làm mới", use_container_width=True)
        lines, _ = runner.new_lines(max(0, snap["lines"] - 20))
        if lines:
            st.code("\n".join(lines), language=None)
        else:
            st.caption("Chưa có log trong phiên.")


def render_assets() -> None:
    import stories as stories_module

    root = stories_module.current()
    import audio

    add, = heading("MEDIA LIBRARY", "Thư viện media",
                   "Ảnh tham chiếu, ảnh và video của workspace cùng các bộ âm thanh trên máy.")
    audio_mode = st.session_state.get("sst_media_filter") == "Âm thanh"
    nav_button(add, "Mở Âm thanh" if audio_mode else "Mở Stories", "audio" if audio_mode else "stories",
               "sst-add-media", True)
    kinds = ["Tất cả", "Ảnh", "Âm thanh", "Video"]
    selected = st.segmented_control("Loại media", kinds, default=kinds[0],
                                    key="sst_media_filter", label_visibility="collapsed") or kinds[0]
    assets = []
    if root and selected != "Âm thanh":
        for row in stories_module.list_stories(root):
            sid = row["id"]
            folder = stories_module.story_dir(root, sid)
            for field, kind in (("image", "Ảnh"), ("video", "Video")):
                if row[field] and selected in ("Tất cả", kind):
                    assets.append((sid, kind, folder / row[field]))
            if selected in ("Tất cả", "Ảnh"):
                assets.extend((sid, "Tham chiếu", path) for path in stories_module.refs_of(root, sid)
                              if path.suffix.lower() in {".jpg", ".jpeg", ".webp", ".png"} and path.is_file())
    if selected in ("Tất cả", "Âm thanh"):
        for name in audio.collection_names():
            assets.extend((name, "Âm thanh", path) for path in audio.files(name))
    if not assets:
        with st.container(border=True):
            settings_card("Media", root.name if root else "Chưa chọn workspace")
            st.markdown("<div class='sst-empty'><strong>Chưa có media</strong>Thêm ảnh hoặc video trong Stories, hoặc tải nhạc lên từ Âm thanh.</div>", unsafe_allow_html=True)
        return
    page = 1
    if len(assets) > 12:
        page = st.selectbox("Trang", range(1, (len(assets) + 11) // 12 + 1))
    with st.container(key="sst-gallery"):
        for start in range((page - 1) * 12, min(page * 12, len(assets)), 3):
            for col, (source, kind, path) in zip(st.columns(3), assets[start:start + 3]):
                with col.container(border=True):
                    try:
                        if kind == "Video":
                            st.video(str(path))
                        elif kind == "Âm thanh":
                            st.audio(str(path))
                        else:
                            st.image(str(path), width="stretch")
                    except (OSError, ValueError):
                        st.warning("Không đọc được file.")
                    settings_card(path.name, f"{kind} · {source}")


def catalog_header(title, description, label, key):
    with st.container(key=f"catalog-{key}"):
        heading_col, add = st.columns([2, 1.25], vertical_alignment="center")
        with heading_col:
            settings_card(title, description)
        flag = f"show_{key}_form"
        if add.button(label, key=f"add-{key}", type="primary", use_container_width=True):
            st.session_state[flag] = not st.session_state.get(flag, False)
        return st.session_state.get(flag, False)


def catalog_rows(items):
    if not items:
        st.caption("Danh sách trống. Dùng nút thêm ở trên để bắt đầu.")
    for title, detail, status, tone in items:
        initials = "".join(ch for ch in title if ch.isupper())[:2]
        if len(initials) < 2:
            initials = title[:2].upper()
        st.markdown(
            f"<div class='sst-entry'><span class='sst-initial'>{_safe(initials)}</span>"
            f"<div class='sst-entry-copy'><strong>{_safe(title)}</strong><small>{_safe(detail)}</small></div>"
            f"{_status(tone, status) if status else ''}</div>",
            unsafe_allow_html=True,
        )


def settings_card(title, subtitle, badge=""):
    st.markdown(f"<div class='sst-card-head'><div><strong>{_safe(title)}</strong>"
                f"<span>{_safe(subtitle)}</span></div>{_status('done', badge) if badge else ''}</div>",
                unsafe_allow_html=True)


def render_workspace_health() -> None:
    import paths
    import stories as stories_module

    root = stories_module.current()
    ids = stories_module.list_story_ids(root) if root else []
    summary = f"{ids[0]} → {ids[-1]}" if len(ids) > 1 else (ids[0] if ids else "Chưa có story")
    import grid
    snap = grid.RUNNER.snapshot()
    state = "Tạm dừng" if snap["paused"] else ("Đang chạy" if snap["running"] else "Sẵn sàng")
    st.markdown(
        "<div class='sst-health-list'>"
        f"<div class='sst-list-row'><div><strong>{len(ids)} thư mục story</strong><small>{_safe(summary)}</small></div>{_status('done' if root else 'neutral', 'OK' if root else 'Chờ')}</div>"
        f"<div class='sst-list-row'><div><strong>DATA / REFS / AUDIO</strong><small title='{_safe(paths.home())}'>Dữ liệu lưu ngoài thư mục mã nguồn.</small></div>{_status('done', 'Local')}</div>"
        f"<div class='sst-list-row'><div><strong>Pipeline worker</strong><small>Xử lý tác vụ trên máy.</small></div>{_status('neutral' if snap['paused'] else 'done', state)}</div></div>",
        unsafe_allow_html=True,
    )


# Content Studio Implementation Plan

> For agentic workers use superpowers:executing-plans and track each task below.

**Goal** — Implement the approved combined workspace in the existing Streamlit app.
**Architecture** — Preserve StoryTool modules. Project local Page Manager files into a filtered view and dispatch typed operations to its existing CLI. Keep approvals in a separate local store.
**Tech Stack** — Python 3, Streamlit, sqlite3, unittest, Playwright.
**Spec** — Approved local preview in `preview/story-facebook/` and [operating notes](../../content-studio.md)

## Global constraints
Keep both original data formats and all existing workflows. Test writes with temporary fixtures only. Never start live posting or external interactions in verification.

## Review focus
A missing sibling installation must leave Stories usable.
Mismatched Page and owner must not pass scope.
A duplicate slot must fail even across tabs.
Changing media or account requires fresh approval.
Unknown outcomes must not be sent twice.

## Task 1 — Local adapter and scheduled handoff
- [x] Add tools/fb_streamlit/test_studio.py covering scope, identity, snapshots, collisions and single claim.
- [x] Run python -m unittest discover -s tools/fb_streamlit -p test_studio.py and check missing import.
- [x] Implement studio_data.py for snapshot(root), studio_jobs.py for schedule and dispatch and studio_gate.py for original FBPM validation.
- [x] Run the same suite and check all assertions. Checkpoint locally.

## Task 2 — Navigation and workflows
- [x] Check missing routes on port 8501. Connect app.py and ui_redesign.py with studio_ui.py and studio.css. Keep existing pipeline screens.
- [x] Wire filtered data, guarded actions, real activity summaries, approval and reconciliation. Compare the 19 routes to the preview.
- [x] Test local fixture navigation and verify no user writes. Checkpoint locally.

## Task 3 — Release checks
- [x] Run regression tests, inspect browser at desktop and compact sizes, document operation, review diff. Keep both projects local and separate.

## Verification record

- 13 unit and fixture checks passed, including rejection of an invalid source and dispatch to a local stand-in.
- Edge exercised all 19 views, the Grid action, draft review, reload, cancellation, import of a sample Muse series, local CLI stub, search, and mobile navigation. A separate read-only navigation pass on port 8501 covered 19 views at 390px.
- Updated the older smoke harness to reach the routes and labels in the new shell. 1114 passed and 21 failed. Running the same harness against the pre-integration source reproduced all 21 failures plus the missing Facebook tab. The remaining checks cover grid and toolbar markup, Codex and audio copy, News, import and filtering. These checks have not been marked as passing.
- Ruling: leave deployment, credential configuration, custom browser scripts, shared-store migration and series release in FBPageManager. Feed is draft-only. Use the native source validator and no external services during tests.

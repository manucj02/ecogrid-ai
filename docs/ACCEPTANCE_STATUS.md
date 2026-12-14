# Acceptance status (as of 2026-12-14)

Legend: ✅ **Verified** here by automated test or a real local run · 🟡 **Implemented, not verifiable here** (needs your credentials/accounts) · ⏳ **Pending** (your action).

| Requirement | Status | Evidence / note |
|---|---|---|
| 8 employees configured (1 PM + 7) | ✅ | `employees` table, `agency/*`, Employees page |
| Official AI Employees framework integrated | 🟡 partial | ATLAS installed with official installer, 6/6 upstream self-tests passed, receipt committed. Specialists are custom kits (no upstream energy kits exist). Upstream routines not activated |
| Boss authentication | ✅ | scrypt, lockout, UI test; protected pages |
| Tasks assignable to any employee; via chat | ✅ | `test_chat_creates_tasks`, Assign Task page |
| ATLAS creates & delegates subtasks, audits | ✅ | `test_full_atlas_pipeline_dependencies_and_audit` |
| Automatic execution / status updates | ✅ | live `start.sh` run: audit completed in ~2 s with dashboard idle |
| Retries, dependencies, duplicate prevention, recovery | ✅ | queue tests incl. 4-thread claim exclusivity |
| Upload & validation (CSV/XLSX), template | ✅ | `test_energy.py`; XLSX path uses openpyxl (parse tested through the same validator, CSV most heavily) |
| Calculations correct | ✅ | exact-value tests of every assignment formula |
| Forecast validated without leakage | ✅ | `test_forecast_no_leakage_and_validation` |
| Chat answers match DB, never fabricate, history persists | ✅ | `test_chat_*`; **verified live 2026-12-14**: cost/status answers matched the dashboard and DB, an "Assign ORACLE..." instruction created T-0012 which the live worker completed, and chat history was still there after a redeploy |
| Reports from stored results; PDF/CSV download | ✅ | `test_reports_download` |
| Data persists after restart | ✅ | Verified on Railway (volume `/data`): tasks, chat history and reports survived several redeploys |
| Secrets not in git | ✅ | `.env` ignored; scan before pushing: `git grep -iE "(api_key|password)=\S{8,}"` |
| Google Sheets sync | ✅ | Free Apps Script webhook. Live "Verify sheet matches database" returned rows = database tasks, 0 duplicates |
| Daily email delivery | 🟡 | Real test email sent via Brevo HTTPS API (Railway blocks SMTP on this plan) and **received by the student 2026-12-14**. Scheduled 18:00 daily send still to be confirmed on following days |
| Public URL | ✅ | https://ecogrid-ai-production.up.railway.app (Railway, volume at /data). Verified 2026-12-13 by signing in as boss in the browser: SYNTHETIC sample loaded (5,760 rows), full audit T-0001 assigned to ATLAS; ATLAS created 7 subtasks and all 8 tasks reached Completed on the live worker. Reports page loads. Sheets and email not yet configured |
| Docker image | ⏳ | Dockerfile written; not built (no Docker daemon in sandbox) |
| GitHub repo | ✅ | https://github.com/manucj02/ecogrid-ai (main) |
| Lecturer approval | ✅ (per student) | Confirmed by the student in chat on 2026-12-09; the PDF line is left blank for the lecturer's real signature — not filled in |
| 3 daily emails on different days | ⏳ | needs ≥3 days of the deployed service |
| PPT with real screenshots | ⏳ | deck generated with placeholders; add real screenshots after deployment |
| 8–15 min video | ⏳ | script in `docs/VIDEO_SCRIPT.md`; you record it |

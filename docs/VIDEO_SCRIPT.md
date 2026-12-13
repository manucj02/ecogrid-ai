# Demo video script (target 11–13 min)

Record the screen with voice-over. Show real things only. Use the **deployed** URL.

| Time | Show | Say |
|---|---|---|
| 0:00 | Title slide / GitHub repo `ecogrid-ai` | "EcoGrid AI is an autonomous AI agency for energy management: one project manager and seven specialist employees." |
| 0:45 | Repo file tree: `agency/`, `.installed.json`, `ecogrid/`, `tests/` | "The official AI Employees repo is the framework; here is its receipt for ATLAS and my seven energy kits written to the same standard. The upstream project has no energy employees, so I extended it." |
| 1:45 | Terminal: `scripts/install_agency.sh` (or `node installer/cli.mjs hire chief-of-staff`), then `python -m pytest -q` | "The installer writes the receipt and runs six self-tests; my own 29 tests cover calculations, the task queue, chat and email." |
| 3:15 | Dashboard login (test credentials), Overview | "Secure Boss login. Every number here is computed from stored readings; this dataset is synthetic and labelled." |
| 4:00 | Energy Data: template, upload, validation messages | "Uploads are validated for timestamps, units, duplicates and missing tariffs." |
| 4:45 | Assign Task → ATLAS: "Complete monthly energy efficiency audit" | "ATLAS interprets this and creates seven dependent subtasks." |
| 5:30 | Task Board refreshing; open a task: output, timestamps, events | "Queued → In Progress → Completed, automatically, whether or not the dashboard is open." |
| 6:30 | Assign directly to ORACLE (7-day forecast) | "Direct assignment to a specialist." |
| 7:00 | Reports: forecast (MAE/RMSE), waste, cost, carbon, employee report, PDF + CSV download | "Forecasts are validated walk-forward; scenarios are labelled hypothetical." |
| 8:15 | Google Sheet ledger, change a status live | "Every task and status change is mirrored; no duplicates." |
| 9:00 | System page: send test email → open the inbox; show 3 real daily emails from different days | "ATLAS sends the daily report at 18:00 Riga time." |
| 10:00 | AI Chat with ATLAS: the 8 example questions + "Assign ORACLE a seven-day forecast due tomorrow" | "Answers come from the database and cite task IDs; if data is missing it says so." |
| 11:30 | Employees page | "Each employee: role, status, current task, outputs today, KPIs." |
| 12:15 | Limitations + conclusion | "Estimates need human approval; no equipment is controlled." |

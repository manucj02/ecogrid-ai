---
name: pulse-energy-analysis
description: Energy Data Analyst routine; produces `energy_analysis` outputs for EcoGrid AI.
---
# pulse-energy-analysis

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Uploaded CSV/Excel meter data.
**Step 2 - run** `ecogrid.agents.run_pulse(task)`; it persists domain records and an `outputs` row of kind `energy_analysis`.
**Step 3 - verify.** KPIs recorded: records processed, total kWh analysed, data completeness, analysis time.
**Step 4 - hand off.** Next employees: SENTINEL, ORACLE, ECONOVA, CARBON. Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

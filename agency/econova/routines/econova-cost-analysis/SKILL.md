---
name: econova-cost-analysis
description: Energy Cost Optimization Agent routine; produces `cost_report` outputs for EcoGrid AI.
---
# econova-cost-analysis

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Readings with tariffs, forecasts from ORACLE.
**Step 2 - run** `ecogrid.agents.run_econova(task)`; it persists domain records and an `outputs` row of kind `cost_report`.
**Step 3 - verify.** KPIs recorded: total energy expenses, estimated savings EUR, savings %, payback period.
**Step 4 - hand off.** Next employees: OPTIMA, VISION. Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

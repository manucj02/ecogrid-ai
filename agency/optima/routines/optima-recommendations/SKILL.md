---
name: optima-recommendations
description: Energy Efficiency and Recommendation Agent routine; produces `recommendations` outputs for EcoGrid AI.
---
# optima-recommendations

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Anomalies, forecasts, cost results.
**Step 2 - run** `ecogrid.agents.run_optima(task)`; it persists domain records and an `outputs` row of kind `recommendations`.
**Step 3 - verify.** KPIs recorded: recommendations generated, potential kWh and EUR savings, improvement opportunities.
**Step 4 - hand off.** Next employees: VISION (human approval required before any change). Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

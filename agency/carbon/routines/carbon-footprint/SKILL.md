---
name: carbon-footprint
description: Carbon Emissions and Sustainability Agent routine; produces `carbon_report` outputs for EcoGrid AI.
---
# carbon-footprint

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Readings with dated emission factors and sources.
**Step 2 - run** `ecogrid.agents.run_carbon(task)`; it persists domain records and an `outputs` row of kind `carbon_report`.
**Step 3 - verify.** KPIs recorded: total kg CO2e, emission intensity, estimated reductions.
**Step 4 - hand off.** Next employees: VISION. Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

---
name: sentinel-anomaly-scan
description: Energy Waste Detection Agent routine; produces `anomaly_report` outputs for EcoGrid AI.
---
# sentinel-anomaly-scan

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Validated readings from PULSE.
**Step 2 - run** `ecogrid.agents.run_sentinel(task)`; it persists domain records and an `outputs` row of kind `anomaly_report`.
**Step 3 - verify.** KPIs recorded: anomalies detected, records evaluated, estimated wasted kWh.
**Step 4 - hand off.** Next employees: ECONOVA, OPTIMA. Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

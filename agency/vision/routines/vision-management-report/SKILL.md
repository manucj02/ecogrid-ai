---
name: vision-management-report
description: Sustainability Reporting Agent routine; produces `management_report` outputs for EcoGrid AI.
---
# vision-management-report

**Step 0 - guards.** Task must be `In Progress` and claimed by this worker (atomic claim in `ecogrid.tasks.claim_next`).
**Step 1 - inputs.** Verified outputs of all employees.
**Step 2 - run** `ecogrid.agents.run_vision(task)`; it persists domain records and an `outputs` row of kind `management_report`.
**Step 3 - verify.** KPIs recorded: reports generated, completion time, data completeness.
**Step 4 - hand off.** Next employees: ATLAS. Completion is logged to `task_events` and mirrored to the Google Sheets ledger.
**Stops.** Missing data -> Blocked with reason. Exceptions -> retry up to 3 times, then Blocked.

# VISION: schedule

| routine | trigger | window | budget |
|---|---|---|---|
| `vision-management-report` | on task (queued by ATLAS or Boss), dependencies Completed | any time | 5 min, 3 attempts with back-off 1/5/15 min |

Execution is event-driven by `worker.py` (polling every 5 s); there is no clock time in this file because the agency does not schedule specialists, ATLAS does.

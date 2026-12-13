# EcoGrid AI — Agency plan

**Agency type:** AI Energy Management & Sustainability Intelligence. **Client:** businesses with significant electricity use (supermarkets, warehouses, hotels, factories, universities, facility managers).

| Employee | Responsibilities | Inputs (from) | Outputs | Tools | KPIs | Reports to → hands to |
|---|---|---|---|---|---|---|
| ATLAS — Project Manager | Interpret Boss tasks, create subtasks, assign, audit, maintain ledger, daily/weekly reports, answer chat | Boss, employee results, task DB | Assignments, audits, reports, daily email | DB, Sheets, SMTP, LLM | completion rate, overdue, blocked, processing time | Boss → all |
| PULSE — Energy Data Analyst | Validate and analyse consumption, peaks, history | Uploaded CSV/Excel | Validated datasets, analysis | pandas | records, kWh, completeness | ATLAS → SENTINEL, ORACLE, ECONOVA, CARBON |
| SENTINEL — Waste Detection | Anomalies, peak loads, severity | PULSE data | Alerts, waste estimate | robust statistics | anomalies, records evaluated, wasted kWh | ATLAS → ECONOVA, OPTIMA |
| ORACLE — Forecasting | 7/30-day forecast, validation | History | Forecasts, peak days | scikit-learn | MAE, RMSE, forecast kWh | ATLAS → ECONOVA, OPTIMA |
| ECONOVA — Cost | Cost, tariffs, scenarios, payback | Readings, forecasts | Cost reports | Python | expenses, savings EUR/%, payback | ATLAS → OPTIMA, VISION |
| CARBON — Sustainability | kg CO2e, intensity, targets, factor sources | Readings + factors | Carbon reports | Python | kg CO2e, intensity, reduction | ATLAS → VISION |
| OPTIMA — Efficiency | Recommendations with assumptions | SENTINEL, ORACLE, ECONOVA | Action plan | rules, LLM | recommendations, kWh/EUR potential | ATLAS → VISION |
| VISION — Reporting | Consolidated reports, PDF/CSV | All outputs | Management reports | pandas, reportlab | reports, completeness | ATLAS |

**Workflow:** Boss → ATLAS → PULSE → (SENTINEL ‖ ORACLE ‖ CARBON) → ECONOVA → OPTIMA → VISION → ATLAS audit → Boss (dashboard, Sheets, email).

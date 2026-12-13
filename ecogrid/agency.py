"""Static agency definitions (roles, inputs, outputs, tools, KPIs, hand-offs) and employee registration."""
from . import db, config

DEFS = {
 "ATLAS": dict(reports_to="Boss", inputs="Boss instructions (dashboard/chat), employee results, task database, performance metrics", outputs="Task assignments, subtasks, audits, consolidated daily/weekly reports, email reports, Sheets ledger",
               tools="SQLite/PostgreSQL task DB, Google Sheets API, Gmail SMTP, LLM", kpis="completion rate, overdue tasks, blocked tasks, task processing time, employee performance", hands_to="All seven specialists"),
 "PULSE": dict(reports_to="ATLAS", inputs="Uploaded CSV/Excel meter data", outputs="Validated datasets, energy analysis (daily/weekly/monthly), peak periods, history comparison",
               tools="pandas, numpy, SQLite", kpis="records processed, total kWh analysed, data completeness, analysis time", hands_to="SENTINEL, ORACLE, ECONOVA, CARBON"),
 "SENTINEL": dict(reports_to="ATLAS", inputs="Validated readings from PULSE", outputs="Anomaly alerts with severity, peak-load findings, estimated wasted kWh",
                  tools="robust statistics (median/MAD), pandas", kpis="anomalies detected, records evaluated, estimated wasted kWh", hands_to="ECONOVA, OPTIMA"),
 "ORACLE": dict(reports_to="ATLAS", inputs="Historical daily consumption", outputs="7-day and 30-day forecasts, expected peak days, validation metrics",
                tools="scikit-learn (ridge), seasonal-naive & moving-average baselines, walk-forward validation", kpis="MAE, RMSE, forecast kWh, forecast accuracy", hands_to="ECONOVA, OPTIMA"),
 "ECONOVA": dict(reports_to="ATLAS", inputs="Readings with tariffs, forecasts from ORACLE", outputs="Electricity cost reports, tariff comparison, savings scenarios, payback period",
                 tools="Python financial formulas", kpis="total energy expenses, estimated savings EUR, savings %, payback period", hands_to="OPTIMA, VISION"),
 "CARBON": dict(reports_to="ATLAS", inputs="Readings with dated emission factors and sources", outputs="CO2e by site/month, intensity, targets, potential reductions",
                tools="Python, emission-factor registry (source, units recorded)", kpis="total kg CO2e, emission intensity, estimated reductions", hands_to="VISION"),
 "OPTIMA": dict(reports_to="ATLAS", inputs="Anomalies, forecasts, cost results", outputs="Prioritised recommendations with transparent assumptions, savings estimates, action plan",
                tools="rule engine, LLM narrative", kpis="recommendations generated, potential kWh and EUR savings, improvement opportunities", hands_to="VISION (human approval required before any change)"),
 "VISION": dict(reports_to="ATLAS", inputs="Verified outputs of all employees", outputs="Management, consumption, waste, forecast, cost, carbon, efficiency reports; PDF/CSV exports",
                tools="pandas, matplotlib, reportlab", kpis="reports generated, completion time, data completeness", hands_to="ATLAS"),
}
KIT_DIR = {"ATLAS": "agency/atlas-chief-of-staff"}


def register():
    for a, title in config.ROLES.items():
        d = DEFS[a]
        desc = f"{d['outputs']}. Inputs: {d['inputs']}."
        db.ex("INSERT INTO employees(name,title,description,reports_to,kit_path) VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET title=excluded.title, description=excluded.description, reports_to=excluded.reports_to, kit_path=excluded.kit_path",
              (a, title, desc, d["reports_to"], KIT_DIR.get(a, f"agency/{a.lower()}")))

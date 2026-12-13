# EcoGrid AI — Autonomous Energy Management Agency

AI Energy Management & Sustainability Intelligence platform: one AI Project Manager (**ATLAS**) and seven specialist AI employees
(**PULSE, SENTINEL, ORACLE, ECONOVA, CARBON, OPTIMA, VISION**) that monitor electricity use, detect waste, forecast demand, cost it,
calculate carbon, recommend savings and report — controlled by the Boss from a secure web dashboard.
University assignment: *Design, Deploy & Manage an Autonomous AI Agency*.

> **Honest status:** see [docs/ACCEPTANCE_STATUS.md](docs/ACCEPTANCE_STATUS.md) for what is implemented, locally tested, externally verified and still pending
> (public deployment, live Google Sheet, real emails need your own accounts/credentials).

## What it does
| Area | Implementation |
|---|---|
| Employees | 8 employees; ATLAS installed with the **official** `markfulton/ai-employees` installer, 7 specialist kits written to the same standard ([why](docs/TECHNICAL_DOCUMENTATION.md#ai-employees-framework)) |
| Autonomy | `worker.py` runs independently of the dashboard: atomic task claiming, priorities, dependencies, retries with back-off, stale-task recovery, duplicate prevention |
| ATLAS | Interprets Boss tasks, creates dependent subtasks, audits outputs, reports blocked tasks, writes daily/weekly reports |
| Numbers | Deterministic pandas/numpy/scikit-learn. LLM only writes optional narrative; it never produces figures |
| Forecast | Seasonal-naive / moving-average / ridge(day-of-week+trend), chosen by **walk-forward validation** (no leakage); states limits when history is short |
| Anomalies | Robust z-scores (median/MAD) per weekday/hour, night-baseload check, severity levels |
| Dashboard | Streamlit: login, overview, assign task, live task board (5 s refresh), reports (CSV/PDF), AI chat, employee cards, energy data upload, system page |
| Chat | Answers from stored records with task-ID sources, creates tasks from natural language, persistent history, says so when data is missing |
| Ledger | Google Sheets mirror of every task and status change (idempotent, retried, no duplicate rows) |
| Email | Daily ATLAS report at 18:00 Europe/Riga via Gmail SMTP; logged, retried, one per day; manual test email |

## Quick start (local)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env     # then edit BOSS_PASSWORD etc. (never commit .env)
python worker.py &                                    # always-on agency worker
streamlit run app.py                                  # http://localhost:8501
python -m pytest -q                                   # 29 tests
```
Or one command: `./start.sh` (worker + dashboard, as used in Docker). In the dashboard open **Energy Data** → load the labelled *SYNTHETIC* sample (or upload your own CSV/XLSX), then **Assign Task → ATLAS** ("Complete monthly energy efficiency audit").

## Deploy publicly
Step-by-step for beginners: [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) (GitHub → Railway with a volume → Google Sheets → Gmail → verification).
Railway config: `railway.json` + `Dockerfile`; Render blueprint: `render.yaml` (persistent disk needs a paid plan).

## Repository map
```
app.py                Boss Command Center (Streamlit)         worker.py   always-on agent runtime + scheduler
ecogrid/              config, db, auth, energy, analytics, agents, engine, tasks, chat, reports, sheets, mailer, llm
agency/               employee kits (ATLAS = official upstream install; 7 specialists custom to upstream standard)
.installed.json       fleet manifest;  agency/atlas-chief-of-staff/.installed.json = official installer receipt
scripts/              install_agency.sh, build_kits.py, build_docs.py, build_pptx.py
tests/                pytest suite (calculations, validation, forecasting, queue, chat, auth, email, ledger, UI smoke)
docs/                 proposal, agency plan, technical docs, setup guide, video script, acceptance status
data/                 sample_synthetic_energy.csv (SYNTHETIC - not real business data)
```

## Security
scrypt password hashes · lockout after 5 failures · all secrets via environment variables (`.env` git-ignored) · parameterized SQL only · upload type/size/row limits and strict validation ·
uploaded content and LLM text treated as untrusted data (the LLM cannot run commands or read credentials) · recommendations need human approval — no equipment is ever controlled.

## Known limitations
SQLite on one volume (single worker/replica); forecasting is daily-level statistics, not weather-aware; savings are assumption-based estimates; emission factors/tariffs come from your data (none are bundled);
no live meter integration; Streamlit session auth (single Boss account). Details: [docs/TECHNICAL_DOCUMENTATION.md](docs/TECHNICAL_DOCUMENTATION.md#limitations).

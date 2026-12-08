# EcoGrid AI
Coursework prototype. Obtain lecturer approval before use as submitted implementation.
## Windows local setup
Install Python 3.12. Open folder in VS Code. In PowerShell:
```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit .env with your credentials. In two activated terminals run `python worker.py` and `streamlit run app.py`. Open http://localhost:8501. Upload real daily readings using energy_template.csv. Assign ATLAS to delegate to all seven specialists. Refresh to see updates.
## Railway
Upload contents to a GitHub repository (including hidden manifest, excluding .env). Railway > New Project > Deploy from GitHub repo. Add volume mounted at /data; set DB_PATH=/data/ecogrid.db. Set BOSS_USER, BOSS_PASSWORD, OPENAI_API_KEY and other variables from .env.example. Generate public domain in Settings > Networking; set PUBLIC_URL to HTTPS address. Keep one replica and disable sleeping. Dockerfile starts worker and app. Hosting and API may cost money. Share test login privately.
## Sheets
Enable Google Sheets API in Google Cloud; create service account and JSON key. Create empty Google Sheet and share as Editor with service account email. Set SHEET_ID (between /d/ and /edit) and GOOGLE_SERVICE_ACCOUNT_JSON (entire JSON key as secret). First worksheet must be dedicated to EcoGrid. Share sheet with lecturer as Viewer. Database periodically mirrors to sheet; do not edit mirror manually.
## Email
Enable Gmail two-step verification and create app password if available. Set SMTP_USER, SMTP_PASSWORD and BOSS_EMAIL. Worker sends once per Riga calendar day after 18:00. Save actual emails received on three separate days.
## Upstream requirement
https://github.com/markfulton/ai-employees is mandatory. This package is an independent Python adaptation; .installed.json is custom, not an upstream-generated installation record. To satisfy strict upstream requirement, install official kits via upstream hire workflow, preserve generated manifest and adapt routines to these energy roles and bridges. This has not been done or verified.
## Limitations
Single worker, SQLite, periodic ledger sync, manual dashboard refresh. No real-time meters or equipment controls. Forecast is trailing seven-observation mean, anomaly threshold is mean plus two population standard deviations; savings scenario is hypothetical. LLM outputs need verification. Interrupted tasks may require recovery. External services and public deployment not tested. No claim of full assignment compliance.

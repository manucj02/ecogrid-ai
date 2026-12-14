# Setup guide (beginner, exact steps)

Never paste secrets into chat, GitHub issues or code. Secrets go only into Railway "Variables" (or your local `.env`).

## 1. Put the code on GitHub (account `jinosojan09-oss`)
1. Open https://github.com/new → Repository name `ecogrid-ai` → Public or Private → **do not** add README/.gitignore → Create.
2. In a terminal inside the project folder:
```
git remote add origin https://github.com/jinosojan09-oss/ecogrid-ai.git
git branch -M main
git push -u origin main
```
(Use a GitHub Personal Access Token or `gh auth login` when asked.) Check on GitHub that `.env` is **not** present and `.installed.json` is.

## 2. Google Sheets ledger
1. https://console.cloud.google.com → create project "ecogrid".
2. *APIs & Services → Library* → enable **Google Sheets API** and **Google Drive API**.
3. *IAM & Admin → Service Accounts → Create* (name `ecogrid-ledger`) → *Keys → Add key → JSON* (a file downloads). Keep it private.
4. https://sheets.google.com → new blank sheet "EcoGrid Ledger". Copy the ID between `/d/` and `/edit` in the URL → this is `SHEET_ID`.
5. *Share* → add the service account e-mail (`...@...iam.gserviceaccount.com`, inside the JSON as `client_email`) as **Editor**; add your lecturer as **Viewer** (or Share → "Anyone with the link: Viewer").
6. Open the JSON file in a text editor, copy **everything**, and paste it as the value of `GOOGLE_SERVICE_ACCOUNT_JSON`.

## 3. Gmail SMTP
1. Google Account → Security → turn on **2-Step Verification**.
2. https://myaccount.google.com/apppasswords → create app password "EcoGrid" → 16 characters = `SMTP_PASSWORD`. `SMTP_USER` = your Gmail address, `BOSS_EMAIL` = where reports go.

## 4. LLM key (optional)
https://console.anthropic.com → API keys (billing/credits required; a Claude chat subscription does **not** include API credit) → `ANTHROPIC_API_KEY`. Without a key everything still works deterministically.

## 5. Deploy on Railway
1. https://railway.com → New Project → *Deploy from GitHub repo* → `ecogrid-ai`.
2. Service → **Variables**: `BOSS_USER`, `BOSS_PASSWORD` (long random), `DB_PATH=/data/ecogrid.db`, `SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `SMTP_USER`, `SMTP_PASSWORD`, `BOSS_EMAIL`, `ANTHROPIC_API_KEY` (optional), `AGENCY_TZ=Europe/Riga`.
3. Service → **Settings → Volumes → Add volume**, mount path `/data` (**required**, otherwise data is lost on every deploy).
4. **Settings → Networking → Generate Domain**; then add variable `PUBLIC_URL=https://<that-domain>` and redeploy.
5. Keep **1 replica**, and turn off any "serverless/sleep" option so the worker runs 24/7. Check Railway pricing/limits for your plan before relying on it (not verified here).
6. Open the URL → sign in → **System** page: worker 🟢, press *Send test email*, *Sync ledger now*, *Verify sheet matches database*.

## 6. Evidence you must collect yourself
* Three daily e-mails on three different days (daily 18:00 Riga). Save screenshots/forwards in `docs/evidence/`. **Do not fabricate.**
* Lecturer's view link to the Sheet; test login for the lecturer (send privately, not in the README).
* Screenshots of the live app → put PNGs in `docs/screenshots/` and run `python scripts/build_pptx.py`.

## Free Google Sheets option (no Google Cloud, no card): Apps Script
1. Create a Google Sheet. Open **Extensions → Apps Script**.
2. Delete the sample code and paste all of `docs/apps_script_ledger.gs`. Replace `PASTE_A_LONG_RANDOM_SECRET_HERE` with a long random secret you invent (20+ characters).
3. Click **Deploy → New deployment → gear icon → Web app**. Execute as **Me**, who has access **Anyone**. Click **Deploy**, authorise when asked (Advanced → Go to project → Allow), and copy the **Web app URL** (ends in `/exec`).
4. In Railway → service → Variables, set `SHEET_WEBHOOK_URL` (that URL) and `SHEET_WEBHOOK_TOKEN` (the same secret).
5. In the dashboard open **System → Sync ledger now**, then **Verify sheet matches database**.
The secret in the script and in Railway must match; without it the web app refuses every request.

## Free email option if Gmail app passwords are unavailable: Brevo SMTP
1. Create a free Brevo account (brevo.com) and confirm your email.
2. Settings (gear) → **Senders, Domains & Dedicated IPs** → add and verify the address you want as the sender (click the link Brevo emails you).
3. Settings → **SMTP & API** → **SMTP** tab → note the **Login**, then **Generate a new SMTP key** (an SMTP key, not an API key).
4. Railway Variables: `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=587`, `SMTP_USER` = the Brevo SMTP login, `SMTP_PASSWORD` = the SMTP key, `SMTP_FROM` = your verified sender address, `BOSS_EMAIL` = where reports go.
5. System page → **Send test email now**.

## Email on Railway Free/Trial/Hobby (Brevo HTTPS API)
Railway disables outbound SMTP (ports 25/465/587) on these plans, so SMTP times out. Use Brevo's HTTPS API instead:
1. Brevo -> top-right menu -> SMTP & API -> **API keys** tab -> Generate a new API key (this is NOT the SMTP key).
2. Railway -> your service -> Variables: add `BREVO_API_KEY` (the key). `SMTP_FROM` must be your verified Brevo sender and `BOSS_EMAIL` the recipient.
3. Redeploy, then System page -> Send test email now. Never paste the key into chat or GitHub.

// Builds docs/EcoGrid_AI_Presentation.pptx. Real screenshots: put PNGs named like the keys below in docs/screenshots/ and re-run.
const pptxgen = require("pptxgenjs"); const fs = require("fs"); const path = require("path");
const SH = path.join(__dirname, "..", "docs", "screenshots");
const pres = new pptxgen(); pres.layout = "LAYOUT_WIDE"; pres.title = "EcoGrid AI"; pres.author = "EcoGrid AI student project";
const DK = "0B3D2E", EM = "10B981", CH = "1F2A24", WH = "FFFFFF", GR = "6B7280", LT = "F3F7F4";
const F = { h: "Cambria", b: "Calibri" };
let n = 0;
function base(title, dark) {
  const s = pres.addSlide(); n++; s.background = { color: dark ? DK : WH };
  s.addText(title, { x: 0.6, y: 0.4, w: 12.1, h: 0.9, fontFace: F.h, fontSize: 36, bold: true, color: dark ? WH : DK, margin: 0, isTextBox: true });
  s.addText(String(n), { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontFace: F.b, fontSize: 11, color: GR, align: "right", margin: 0, isTextBox: true });
  return s;
}
function bullets(s, items, o = {}) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 8 } })),
    Object.assign({ x: 0.6, y: 1.6, w: 6.2, h: 5.0, fontFace: F.b, fontSize: 18, color: CH, valign: "top", margin: 0, isTextBox: true }, o));
}
function shot(s, key, x, y, w, h) {
  const p = path.join(SH, key + ".png");
  if (fs.existsSync(p)) s.addImage({ path: p, x, y, w, h, sizing: { type: "contain", w, h } });
  else { s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: LT }, line: { color: EM, dashType: "dash", width: 1.5 } });
    s.addText("Screenshot pending: add " + key + ".png after deployment", { x, y, w, h, align: "center", valign: "middle", fontFace: F.b, fontSize: 14, color: GR, isTextBox: true }); }
}
// 1 title
let s = pres.addSlide(); n++; s.background = { color: DK };
s.addText("EcoGrid AI", { x: 0.8, y: 2.2, w: 11.5, h: 1.2, fontFace: F.h, fontSize: 60, bold: true, color: WH, margin: 0, isTextBox: true });
s.addText("AI Energy Management & Sustainability Intelligence: an autonomous 7+1 AI agency", { x: 0.8, y: 3.5, w: 11.5, h: 0.8, fontFace: F.b, fontSize: 24, color: EM, margin: 0, isTextBox: true });
s.addText("Course assignment: Design, Deploy & Manage an Autonomous AI Agency", { x: 0.8, y: 5.6, w: 11.5, h: 0.5, fontFace: F.b, fontSize: 16, color: "CADCD2", margin: 0, isTextBox: true });
// 2 problem
s = base("Business problem"); bullets(s, ["Commercial buildings, warehouses, hotels and factories overspend on electricity", "Little visibility into waste, peaks and emissions", "Energy data exists, but turning it into decisions takes analyst time", "Reporting for sustainability is manual and slow"], { w: 7.4 });
s.addText([{ text: "Meter data → ", options: { breakLine: true } }, { text: "cost, carbon, savings", options: {} }], { x: 8.6, y: 2.4, w: 4.1, h: 2.4, fontFace: F.h, fontSize: 30, bold: true, color: DK, fill: { color: LT }, align: "center", valign: "middle", isTextBox: true });
// 3 solution
s = base("Proposed solution"); bullets(s, ["Upload meter readings (CSV/Excel)", "ATLAS delegates work to seven AI specialists", "Deterministic Python calculates every number", "Boss Command Center: tasks, live board, reports, chat", "Ledger in Google Sheets; daily email report"]);
shot(s, "overview", 7.2, 1.6, 5.5, 4.6);
// 4 objectives
s = base("Objectives"); bullets(s, ["Autonomous task delegation and execution, independent of the dashboard", "Monitor, forecast and cost electricity; compute carbon", "Recommend savings with transparent assumptions and human approval", "Never show invented figures: answers come from stored records", "Publicly hosted and demonstrable"], { w: 12 });
// 5 agency design
s = base("Agency design"); 
const boxes = [["Boss", 5.4, 1.5], ["ATLAS (Project Manager)", 5.0, 2.6]];
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.4, y: 1.5, w: 2.5, h: 0.7, fill: { color: CH }, rectRadius: 0.1 }); s.addText("Boss", { x: 5.4, y: 1.5, w: 2.5, h: 0.7, align: "center", valign: "middle", color: WH, bold: true, fontSize: 18, fontFace: F.b, isTextBox: true });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 4.9, y: 2.7, w: 3.5, h: 0.8, fill: { color: DK }, rectRadius: 0.1 }); s.addText("ATLAS: delegates & audits", { x: 4.9, y: 2.7, w: 3.5, h: 0.8, align: "center", valign: "middle", color: WH, bold: true, fontSize: 18, fontFace: F.b, isTextBox: true });
s.addShape(pres.shapes.LINE, { x: 6.65, y: 2.2, w: 0, h: 0.5, line: { color: GR, width: 2 } });
["PULSE", "SENTINEL", "ORACLE", "ECONOVA", "CARBON", "OPTIMA", "VISION"].forEach((a, i) => { const x = 0.6 + i * 1.75;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.6, w: 1.6, h: 0.8, fill: { color: EM }, rectRadius: 0.1 }); s.addText(a, { x, y: 4.6, w: 1.6, h: 0.8, align: "center", valign: "middle", color: WH, bold: true, fontSize: 14, fontFace: F.b, isTextBox: true });
  s.addShape(pres.shapes.LINE, { x: x + 0.8, y: 3.5, w: 6.65 - (x + 0.8), h: 1.1, line: { color: GR, width: 1 }, flipV: true }); });
s.addText("Seven complementary specialists, one manager who delegates, audits and reports to the Boss", { x: 0.6, y: 5.9, w: 12, h: 0.6, fontFace: F.b, fontSize: 18, color: CH, margin: 0, isTextBox: true });
// 6 roles
s = base("Eight employee roles");
const roles = [["ATLAS", "Project manager: delegates, audits, ledger, daily email"], ["PULSE", "Data analyst: validates and analyses consumption"], ["SENTINEL", "Waste detection: anomalies and severity"], ["ORACLE", "Forecasting: 7/30-day demand, MAE/RMSE"], ["ECONOVA", "Cost: tariffs, scenarios, payback"], ["CARBON", "Carbon: kg CO2e, intensity, targets"], ["OPTIMA", "Efficiency: prioritised recommendations"], ["VISION", "Reporting: management, PDF/CSV"]];
roles.forEach(([a, d], i) => { const x = 0.6 + (i % 2) * 6.2, y = 1.55 + Math.floor(i / 2) * 1.35;
  s.addShape(pres.shapes.RECTANGLE, { x, y, w: 5.9, h: 1.15, fill: { color: LT } });
  s.addText([{ text: a, options: { bold: true, color: DK, fontSize: 18, breakLine: true } }, { text: d, options: { color: CH, fontSize: 14 } }], { x: x + 0.2, y, w: 5.5, h: 1.15, valign: "middle", fontFace: F.b, margin: 0, isTextBox: true }); });
// 7 workflow
s = base("Autonomous workflow"); bullets(s, ["Boss submits a task (dashboard or chat)", "ATLAS creates subtasks with priorities, deadlines, dependencies", "Worker claims tasks atomically: PULSE → SENTINEL/ORACLE/CARBON → ECONOVA → OPTIMA → VISION", "Retries with back-off, stale-task recovery, no duplicates", "ATLAS audits outputs, reports blocked tasks", "Database ↔ Google Sheets ↔ daily email stay consistent"], { w: 12, fontSize: 18 });
// 8 architecture
s = base("System architecture"); 
[["Streamlit dashboard", 0.6], ["SQLite (WAL) on persistent volume", 4.7], ["Worker + scheduler", 8.8]].forEach(([t, x]) => { s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.4, w: 3.9, h: 1.3, fill: { color: DK }, rectRadius: 0.1 }); s.addText(t, { x, y: 2.4, w: 3.9, h: 1.3, align: "center", valign: "middle", color: WH, bold: true, fontSize: 17, fontFace: F.b, isTextBox: true }); });
[["Google Sheets ledger", 2.6], ["Gmail SMTP daily report", 6.7], ["LLM (optional narrative)", 10.4]].forEach(([t, x]) => { s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x - 2, y: 4.8, w: 3.6, h: 1.1, fill: { color: EM }, rectRadius: 0.1 }); s.addText(t, { x: x - 2, y: 4.8, w: 3.6, h: 1.1, align: "center", valign: "middle", color: WH, bold: true, fontSize: 16, fontFace: F.b, isTextBox: true }); });
s.addText("Dashboard and worker are separate processes sharing the database; the worker runs 24/7", { x: 0.6, y: 6.3, w: 12, h: 0.5, fontFace: F.b, fontSize: 16, color: CH, margin: 0, isTextBox: true });
// 9 stack
s = base("Technology stack"); bullets(s, ["Python 3.12, Streamlit, Plotly", "pandas, NumPy, scikit-learn (forecasting, validation)", "SQLite (WAL) with persistent volume", "Google Sheets (Apps Script webhook or API), Brevo email API / SMTP", "Anthropic/OpenAI API (optional, configurable)", "AI Employees framework (markfulton/ai-employees)", "Docker, GitHub, Railway", "pytest: 34 tests"], { w: 12 });
// 10 dashboard
s = base("Boss Command Center"); bullets(s, ["Secure login (scrypt, lockout)", "Overview KPIs from stored data", "Assign task, live board, reports, chat, employee cards"], { w: 4.8 }); shot(s, "task_board", 5.6, 1.6, 7.1, 4.9);
// 11 sheets
s = base("Google Sheets integration"); bullets(s, ["Every task and status change mirrored", "Required columns + title, deadline, parent, blocked reason, KPIs", "Rewritten from DB by Task ID: no duplicates; retries", "Verify button compares sheet with database"], { w: 5.2 }); shot(s, "google_sheet", 6.1, 1.6, 6.6, 4.9);
// 12 email
s = base("Automated email reporting"); bullets(s, ["ATLAS daily report at 18:00 Europe/Riga", "Tasks by status, KPIs of 8 employees, energy, cost, carbon, anomalies, savings", "One per day, logged, retried; manual test email"], { w: 5.2 }); shot(s, "daily_email", 6.1, 1.6, 6.6, 4.9);
// 13 chat
s = base("AI chat and energy analytics"); bullets(s, ["Answers from stored records, with task-ID sources", "Creates tasks from natural language", "Says so when data is missing", "Forecasts validated walk-forward; anomalies by robust z-score"], { w: 5.2 }); shot(s, "chat", 6.1, 1.6, 6.6, 4.9);
// 14 deployment & testing
s = base("Deployment and testing"); bullets(s, ["Live on Railway: https://ecogrid-ai-production.up.railway.app (volume at /data, auto-deploys from GitHub)", "34 automated tests pass, including a full ATLAS pipeline", "Verified live on 14 Dec 2026: audit completed by the worker, chat created and ran a task, Sheet matches database, test email received", "Data and chat history survived redeploys; first daily email delivered by the scheduler retry"], { w: 12 });
// 15 challenges
s = base("Challenges and future improvements"); bullets(s, ["Upstream framework has no energy roles: ATLAS installed officially, specialists custom to its standard", "Free hosting tiers lack persistent storage and sleep; Railway blocks SMTP on its lower plans, so email uses the Brevo HTTPS API", "Future: PostgreSQL, weather-aware forecasting, live meter/market APIs, multi-user roles, activate upstream ATLAS routines"], { w: 12 });
// 16 conclusion
s = pres.addSlide(); n++; s.background = { color: DK };
s.addText("Conclusion", { x: 0.8, y: 1.0, w: 11.5, h: 1, fontFace: F.h, fontSize: 40, bold: true, color: WH, margin: 0, isTextBox: true });
s.addText([{ text: "Eight AI employees run a transparent, data-grounded energy workflow", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } }, { text: "Numbers are deterministic; estimates are labelled; actions need human approval", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } }, { text: "The Boss sees, steers and questions everything from one dashboard", options: { bullet: true } }], { x: 0.8, y: 2.4, w: 11.5, h: 3, fontFace: F.b, fontSize: 22, color: WH, margin: 0, isTextBox: true });
pres.writeFile({ fileName: path.join(__dirname, "..", "docs", "EcoGrid_AI_Presentation.pptx") }).then(f => console.log("wrote", f));

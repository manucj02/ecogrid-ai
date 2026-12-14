// EcoGrid AI ledger receiver. Paste into Extensions > Apps Script of your Google Sheet.
// 1) Replace the TOKEN value with a long random secret (same value goes in Railway as SHEET_WEBHOOK_TOKEN).
// 2) Deploy > New deployment > type "Web app" > Execute as: Me > Who has access: Anyone > Deploy.
const TOKEN = 'PASTE_A_LONG_RANDOM_SECRET_HERE';
const SHEET_NAME = 'Ledger';

function out_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  try {
    const d = JSON.parse(e.postData.contents);
    if (!d.token || d.token !== TOKEN) return out_({ ok: false, error: 'bad token' });
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const ws = ss.getSheetByName(SHEET_NAME) || ss.insertSheet(SHEET_NAME);
    if (d.action === 'read') {
      const last = ws.getLastRow();
      const ids = last > 1 ? ws.getRange(2, 1, last - 1, 1).getValues().map(r => String(r[0])).filter(String) : [];
      return out_({ ok: true, ids: ids });
    }
    if (d.action === 'write') {
      const rows = d.rows;
      ws.clearContents();
      const range = ws.getRange(1, 1, rows.length, rows[0].length);
      range.setNumberFormat('@');          // store everything as plain text (no accidental formulas)
      range.setValues(rows);
      ws.setFrozenRows(1);
      return out_({ ok: true, rows: rows.length - 1 });
    }
    return out_({ ok: false, error: 'unknown action' });
  } catch (err) {
    return out_({ ok: false, error: String(err) });
  }
}

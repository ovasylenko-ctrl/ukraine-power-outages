/**
 * Archives the day's outage schedule from GitHub into this Google Sheet.
 *
 * Setup (once): Extensions > Apps Script in the target spreadsheet, paste this file and
 * appsscript.json, run installTrigger() and approve the permissions.
 * The trigger calls archiveToday() every day between 23:00 and 24:00 Kyiv time.
 *
 * Sheet "History": Date, Region, Group, 00..23, SnapshotAt  (one row per region/group/day)
 * Sheet "Runs":    RunAt, Date, Rows, SnapshotAt, Stale or failed sources, Status
 */
const DAILY_URL =
  'https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/daily.json';
const TZ = 'Europe/Kyiv';
const HISTORY_SHEET = 'History';
const RUNS_SHEET = 'Runs';

function archiveToday() {
  archiveDate(Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd'));
}

/** Writes one day's rows; re-running for the same day replaces that day's rows. */
function archiveDate(day) {
  const runAt = Utilities.formatDate(new Date(), TZ, "yyyy-MM-dd'T'HH:mm:ss");
  try {
    const daily = fetchDaily_();
    const rows = (daily.days || {})[day] || [];
    if (!rows.length) throw new Error('daily.json has no rows for ' + day);

    const sheet = getSheet_(HISTORY_SHEET, daily.columns.concat(['SnapshotAt']));
    deleteDay_(sheet, day);
    const values = rows.map(function (r) { return r.concat([daily.generatedAt]); });
    sheet.getRange(sheet.getLastRow() + 1, 1, values.length, values[0].length).setValues(values);

    const problems = (daily.sources || [])
      .filter(function (s) { return s.stale || !s.ok; })
      .map(function (s) { return s.region; });
    logRun_([runAt, day, values.length, daily.generatedAt, problems.join(', '), 'ok']);
  } catch (e) {
    logRun_([runAt, day, 0, '', '', 'error: ' + e.message]);
    throw e; // also surfaces in Apps Script executions / failure emails
  }
}

function fetchDaily_() {
  const resp = UrlFetchApp.fetch(DAILY_URL + '?t=' + Date.now(), { muteHttpExceptions: true });
  if (resp.getResponseCode() !== 200) {
    throw new Error('HTTP ' + resp.getResponseCode() + ' fetching daily.json');
  }
  return JSON.parse(resp.getContentText());
}

function getSheet_(name, header) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName(name);
  if (!sheet) sheet = ss.insertSheet(name);
  if (sheet.getLastRow() === 0) {
    // Plain text for Date, Region, Group so "2026-12-21" and "1.10" are not converted.
    sheet.getRange('A:C').setNumberFormat('@');
    sheet.appendRow(header);
    sheet.setFrozenRows(1);
  }
  return sheet;
}

/** Days are appended in order, so a day's rows are one contiguous block. */
function deleteDay_(sheet, day) {
  const last = sheet.getLastRow();
  if (last < 2) return;
  const dates = sheet.getRange(2, 1, last - 1, 1).getDisplayValues();
  let first = -1, count = 0;
  for (let i = 0; i < dates.length; i++) {
    if (dates[i][0] === day) {
      if (first < 0) first = i;
      count++;
    }
  }
  if (count) sheet.deleteRows(first + 2, count);
}

function logRun_(row) {
  getSheet_(RUNS_SHEET, ['RunAt', 'Date', 'Rows', 'SnapshotAt', 'Stale or failed sources', 'Status'])
    .appendRow(row);
}

/** Run once by hand to (re)create the daily 23:00 Kyiv trigger. */
function installTrigger() {
  ScriptApp.getProjectTriggers()
    .filter(function (t) { return t.getHandlerFunction() === 'archiveToday'; })
    .forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('archiveToday').timeBased().everyDays(1).atHour(23).inTimezone(TZ).create();
}

/**
 * Archives the day's outage schedule from GitHub into this Google Sheet.
 *
 * Setup (once): Extensions > Apps Script in the target spreadsheet, paste this file and
 * appsscript.json, run installTrigger() and approve the permissions.
 * The trigger calls archiveToday() every day between 23:00 and 24:00 Kyiv time.
 * archiveToday() also catches up: any of the previous CATCH_UP_DAYS days missing from
 * History is filled from backfill/<date>.json, if the GitHub workflow has rebuilt it.
 *
 * Sheet "History": Date, Region, Group, 00..23, SnapshotAt  (one row per region/group/day)
 * Sheet "Runs":    RunAt, Date, Rows, SnapshotAt, Stale or failed sources, Status, No schedule published
 */
const BASE_URL = 'https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/';
const DAILY_URL = BASE_URL + 'daily.json';
const CATCH_UP_DAYS = 14;
const TZ = 'Europe/Kyiv';
const HISTORY_SHEET = 'History';
const RUNS_SHEET = 'Runs';

function archiveToday() {
  const today = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
  let error = null;
  try {
    archiveDate(today);
  } catch (e) {
    error = e;
  }
  catchUp_(today);
  if (error) throw error;
}

/** Fills days missing from History with backfill/<date>.json where one exists. */
function catchUp_(today) {
  const have = archivedDays_();
  const first = Object.keys(have).sort()[0]; // never reach back before the archive began
  if (!first) return;
  for (let i = 1; i <= CATCH_UP_DAYS; i++) {
    const day = Utilities.formatDate(new Date(Date.now() - i * 86400000), TZ, 'yyyy-MM-dd');
    if (day >= today || day < first || have[day]) continue;
    try {
      archiveDate(day);
    } catch (e) {
      // no backfill for that day yet; already logged in Runs
    }
  }
}

function archivedDays_() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(HISTORY_SHEET);
  const days = {};
  if (!sheet || sheet.getLastRow() < 2) return days;
  sheet.getRange(2, 1, sheet.getLastRow() - 1, 1).getDisplayValues()
    .forEach(function (r) { if (/^\d{4}-\d{2}-\d{2}$/.test(r[0])) days[r[0]] = true; });
  return days;
}

/** Writes one day's rows; re-running for the same day replaces that day's rows. */
function archiveDate(day) {
  const runAt = Utilities.formatDate(new Date(), TZ, "yyyy-MM-dd'T'HH:mm:ss");
  try {
    let daily = fetchJson_(DAILY_URL);
    let rows = (daily && daily.days && daily.days[day]) || [];
    if (!rows.length) {
      daily = fetchJson_(BASE_URL + 'backfill/' + day + '.json');
      rows = (daily && daily.days && daily.days[day]) || [];
    }
    if (!rows.length) throw new Error('no rows for ' + day + ' in daily.json or backfill/' + day + '.json');

    const sheet = getSheet_(HISTORY_SHEET, daily.columns.concat(['SnapshotAt']));
    deleteDay_(sheet, day);
    const values = rows.map(function (r) { return r.concat([daily.generatedAt]); });
    sheet.getRange(sheet.getLastRow() + 1, 1, values.length, values[0].length).setValues(values);

    const problems = (daily.sources || [])
      .filter(function (s) { return s.stale || !s.ok; })
      .map(function (s) { return s.region; });
    const noSchedule = (daily.sources || [])
      .filter(function (s) { return s.ok && s.schedule_today === 'none'; })
      .map(function (s) { return s.region; });
    logRun_([runAt, day, values.length, daily.generatedAt, problems.join(', '), 'ok', noSchedule.join(', ')]);
  } catch (e) {
    logRun_([runAt, day, 0, '', '', 'error: ' + e.message, '']);
    throw e; // also surfaces in Apps Script executions / failure emails
  }
}

/** Returns parsed JSON, null on 404, throws on other HTTP errors. */
function fetchJson_(url) {
  const resp = UrlFetchApp.fetch(url + '?t=' + Date.now(), { muteHttpExceptions: true });
  if (resp.getResponseCode() === 404) return null;
  if (resp.getResponseCode() !== 200) {
    throw new Error('HTTP ' + resp.getResponseCode() + ' fetching ' + url);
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

const RUNS_HEADER = ['RunAt', 'Date', 'Rows', 'SnapshotAt', 'Stale or failed sources', 'Status',
  'No schedule published'];

function logRun_(row) {
  const sheet = getSheet_(RUNS_SHEET, RUNS_HEADER);
  // Sheets created by an older version of this script lack the last column header.
  if (sheet.getRange(1, RUNS_HEADER.length).getDisplayValue() === '') {
    sheet.getRange(1, RUNS_HEADER.length).setValue(RUNS_HEADER[RUNS_HEADER.length - 1]);
  }
  sheet.appendRow(row);
}

/** Run once by hand to (re)create the daily 23:00 Kyiv trigger. */
function installTrigger() {
  ScriptApp.getProjectTriggers()
    .filter(function (t) { return t.getHandlerFunction() === 'archiveToday'; })
    .forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('archiveToday').timeBased().everyDays(1).atHour(23).inTimezone(TZ).create();
}

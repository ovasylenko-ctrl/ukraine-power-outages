/**
 * Standalone parser: reads outage schedules directly from
 * https://github.com/uapowerguardkit/outage-data-ua and writes them to this Google Sheet
 * in the ukraine-power-outages format. It does not use daily.json or GitHub Actions.
 *
 * Setup (once): Extensions > Apps Script in the target spreadsheet, paste this file and
 * appsscript.json, run installOutageDataUaTrigger() and approve the permissions.
 * To load today's schedule immediately, run updateOutageDataUa().
 *
 * Sheet "OutageDataUA":      Date, Region, Group, 00..23, SnapshotAt
 * Sheet "OutageDataUA_Runs": RunAt, Date, Rows, SnapshotAt, Stale or failed sources, Status,
 *                            No schedule published
 * Codes: 0 on, 1 off, 2 off first half of hour, 3 off second half of hour.
 *
 * All names start with "odu"/"ODU", so this file can also sit beside the History archiver
 * (appsscript/Code.gs) in one Apps Script project without clashing with it.
 *
 * Data: uapowerguardkit/outage-data-ua (MIT; third-party data "as is").
 */
const ODU = {
  BASE_URL: 'https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/',
  TZ: 'Europe/Kyiv',
  DATA_SHEET: 'OutageDataUA',
  RUNS_SHEET: 'OutageDataUA_Runs',
  MAX_AGE_HOURS: 24, // older lastUpdated counts as stale
  FETCH_ATTEMPTS: 3,

  // Region value written to the sheet -> file in the source repository.
  REGIONS: {
    'Cherkaska': 'cherkasy',
    'Chernihivska': 'chernihiv',
    'Chernivetska': 'chernivtsi',
    'Dnipropetrovska': 'dnipro',
    'Ivano-Frankivska': 'ivano-frankivsk',
    'Kharkivska': 'kharkiv',
    'Khmelnytska': 'khmelnytskyi',
    'Kirovohradska': 'kirovohrad',
    'Kyiv': 'kyiv',
    'Kyivska': 'kyiv-region',
    'Lvivska': 'lviv',
    'Mykolaivska': 'mykolaiv',
    'Odeska': 'odesa',
    'Poltavska': 'poltava',
    'Rivnenska': 'rivne',
    'Sumska': 'sumy',
    'Ternopilska': 'ternopil',
    'Volynska': 'volyn',
    'Zakarpatska': 'zakarpattia',
    'Zaporizka': 'zaporizhzhia',
    'Zhytomyrska': 'zhytomyr'
  },

  // Possible outages (maybe / mfirst / msecond) are coded as off, as in the main pipeline.
  CODES: { yes: 0, no: 1, first: 2, second: 3, maybe: 1, mfirst: 2, msecond: 3 },

  RUNS_HEADER: ['RunAt', 'Date', 'Rows', 'SnapshotAt', 'Stale or failed sources', 'Status',
    'No schedule published']
};

/** Entry point: writes today's (Kyiv) rows. Re-running replaces them, without duplicates. */
function updateOutageDataUa() {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    oduUpdate_(new Date());
  } finally {
    lock.releaseLock();
  }
}

/** Run once by hand to (re)create the daily trigger, between 23:00 and 24:00 Kyiv time. */
function installOutageDataUaTrigger() {
  ScriptApp.getProjectTriggers()
    .filter(function (t) { return t.getHandlerFunction() === 'updateOutageDataUa'; })
    .forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('updateOutageDataUa').timeBased().everyDays(1).atHour(23).inTimezone(ODU.TZ).create();
}

function oduUpdate_(now) {
  const day = Utilities.formatDate(now, ODU.TZ, 'yyyy-MM-dd');
  const runAt = Utilities.formatDate(now, ODU.TZ, "yyyy-MM-dd'T'HH:mm:ss");
  const snapshotAt = Utilities.formatDate(now, ODU.TZ, "yyyy-MM-dd'T'HH:mm:ssXXX");
  try {
    const payloads = oduFetchAll_();
    const failed = [], problems = [], noSchedule = [], skipped = [];
    let rows = [];

    Object.keys(ODU.REGIONS).forEach(function (region) {
      const payload = payloads[region];
      if (!payload) {
        failed.push(region);
        problems.push(region);
        return;
      }
      const parsed = oduParse_(payload, region, day);
      rows = rows.concat(parsed.rows);
      parsed.skipped.forEach(function (group) { skipped.push(region + ' ' + group); });

      const ageHours = (now - new Date(payload.lastUpdated)) / 3600000;
      const stale = !(ageHours <= ODU.MAX_AGE_HOURS); // also true when lastUpdated is unreadable
      if (stale) problems.push(region);
      else if (!parsed.rows.length && !parsed.skipped.length) noSchedule.push(region);
    });
    if (failed.length === Object.keys(ODU.REGIONS).length) throw new Error('no source file could be read');

    oduWriteDay_(day, failed, rows.map(function (r) { return r.concat([snapshotAt]); }));
    const status = skipped.length ? 'ok; skipped groups with unknown values: ' + skipped.join(', ') : 'ok';
    oduLogRun_([runAt, day, rows.length, snapshotAt, problems.join(', '), status, noSchedule.join(', ')]);
  } catch (e) {
    oduLogRun_([runAt, day, 0, '', '', 'error: ' + e.message, '']);
    throw e; // also surfaces in Apps Script executions / failure emails
  }
}

/** Fetches every region file, retrying the ones that fail. Returns {region: payload}. */
function oduFetchAll_() {
  const payloads = {};
  let pending = Object.keys(ODU.REGIONS);
  for (let attempt = 1; pending.length && attempt <= ODU.FETCH_ATTEMPTS; attempt++) {
    if (attempt > 1) Utilities.sleep(2000 * (attempt - 1));
    let responses = [];
    try {
      responses = UrlFetchApp.fetchAll(pending.map(function (region) {
        return { url: ODU.BASE_URL + ODU.REGIONS[region] + '.json?t=' + Date.now(), muteHttpExceptions: true };
      }));
    } catch (e) {
      console.warn('attempt ' + attempt + ': ' + e.message);
      continue;
    }
    pending = pending.filter(function (region, i) {
      try {
        if (responses[i].getResponseCode() !== 200) throw new Error('HTTP ' + responses[i].getResponseCode());
        const payload = JSON.parse(responses[i].getContentText('UTF-8'));
        if (!payload || !payload.fact) throw new Error('no "fact" in file');
        payloads[region] = payload;
        return false;
      } catch (e) {
        console.warn('attempt ' + attempt + ', ' + region + ': ' + e.message);
        return true;
      }
    });
  }
  return payloads;
}

/**
 * One region's rows for one day: [Date, Region, Group, 24 codes], sorted by group.
 * fact.data is {<unix time of Kyiv midnight>: {"GPV1.1": {"1": "yes", ... "24": "no"}}},
 * where hour "1" is 00:00-01:00. A group with a missing or unknown value is skipped.
 */
function oduParse_(payload, region, day) {
  const data = payload.fact.data || {};
  const rows = [], skipped = [];
  Object.keys(data).forEach(function (ts) {
    if (Utilities.formatDate(new Date(Number(ts) * 1000), ODU.TZ, 'yyyy-MM-dd') !== day) return;
    Object.keys(data[ts]).forEach(function (key) {
      const group = key.replace(/^GPV/, '');
      const codes = [];
      for (let h = 1; h <= 24; h++) codes.push(ODU.CODES[data[ts][key][h]]);
      if (codes.indexOf(undefined) >= 0) skipped.push(group);
      else rows.push([day, region, group].concat(codes));
    });
  });
  rows.sort(function (a, b) { return oduCompareGroups_(a[2], b[2]); });
  return { rows: rows, skipped: skipped };
}

/** Numeric order: 1.1, 2.1, 10.1. */
function oduCompareGroups_(a, b) {
  const x = a.split('.').map(Number), y = b.split('.').map(Number);
  return (x[0] - y[0]) || ((x[1] || 0) - (y[1] || 0));
}

/**
 * Replaces the day's rows. Regions that could not be fetched keep the rows
 * an earlier run wrote for that day.
 */
function oduWriteDay_(day, failedRegions, rows) {
  const header = ['Date', 'Region', 'Group'];
  for (let h = 0; h < 24; h++) header.push((h < 10 ? '0' : '') + h);
  header.push('SnapshotAt');
  const sheet = oduGetSheet_(ODU.DATA_SHEET, header);

  const last = sheet.getLastRow();
  if (last > 1) {
    const keys = sheet.getRange(2, 1, last - 1, 2).getDisplayValues();
    // Bottom-up, one contiguous block at a time, so row numbers above stay valid.
    let end = keys.length - 1;
    while (end >= 0) {
      if (!oduReplaceable_(keys[end], day, failedRegions)) { end--; continue; }
      let start = end;
      while (start > 0 && oduReplaceable_(keys[start - 1], day, failedRegions)) start--;
      // Keep one spare row: Sheets refuses to delete every unfrozen row.
      if (sheet.getMaxRows() - 1 === end - start + 1) sheet.insertRowAfter(sheet.getMaxRows());
      sheet.deleteRows(start + 2, end - start + 1);
      end = start - 1;
    }
  }
  if (!rows.length) return;

  const first = sheet.getLastRow() + 1;
  const missing = first + rows.length - 1 - sheet.getMaxRows();
  if (missing > 0) sheet.insertRowsAfter(sheet.getMaxRows(), missing);
  // Plain text for Date, Region, Group so "2026-12-21" and "1.10" are not converted.
  sheet.getRange(first, 1, rows.length, 3).setNumberFormat('@');
  sheet.getRange(first, 1, rows.length, header.length).setValues(rows);
}

function oduReplaceable_(key, day, failedRegions) {
  return key[0] === day && failedRegions.indexOf(key[1]) < 0;
}

function oduGetSheet_(name, header) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = ss.getSheetByName(name) || ss.insertSheet(name);
  if (sheet.getLastRow() === 0) {
    const missing = header.length - sheet.getMaxColumns();
    if (missing > 0) sheet.insertColumnsAfter(sheet.getMaxColumns(), missing);
    // Text format first, otherwise the "00".."09" headers turn into 0..9.
    sheet.getRange(1, 1, 1, header.length).setNumberFormat('@').setValues([header]);
    sheet.setFrozenRows(1);
  }
  return sheet;
}

function oduLogRun_(row) {
  oduGetSheet_(ODU.RUNS_SHEET, ODU.RUNS_HEADER).appendRow(row);
}

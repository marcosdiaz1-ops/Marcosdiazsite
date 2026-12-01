/**
 * 605homesearch.com – Marcos's CRM (Google Apps Script web app)
 *
 * One list of every lead, from every source, tagged by where it came from.
 *   - Website leads and listing-alert sign-ups are pulled in automatically every 15 minutes
 *     (from any Google Sheet listed on the "Sources" tab).
 *   - Realtor.com, open house, referral, sign-call and other leads: tap "+ Add lead".
 *   - Same person from two places (matched by email or phone) = one lead with both source tags.
 *   - Opens at 605homesearch.com/crm. Private: only your Google account can open it.
 *
 * Setup (one time, about 5 minutes):
 *   1. Create a new Google Sheet named "605 CRM".
 *   2. Extensions → Apps Script → delete what's there → paste this whole file → Save.
 *   3. Pick "setup" in the function menu → Run → approve the permissions.
 *      (This builds the Leads and Sources tabs and turns on the 15-minute sync.)
 *   4. On the "Sources" tab, paste the links to your "Website Leads" and "Listing Alert Leads" sheets
 *      next to their names. (Add more rows any time, e.g. an open house sign-in sheet.)
 *   5. Deploy → New deployment → type "Web app" → Execute as: Me → Who has access: Only myself → Deploy.
 *   6. Send the Web app link to Claude to connect it to 605homesearch.com/crm.
 *
 * Updating later: paste the new version → Save → Deploy → Manage deployments → pencil (Edit)
 *   → Version: "New version" → Deploy. (Keeps the same link.)
 */

// ---------- Settings ----------
const LEAD_HEADERS = ['ID', 'Added', 'Name', 'Phone', 'Email', 'Source', 'Looking to', 'Timeline', 'Language',
                      'Status', 'Price range', 'Areas', 'Notes', 'Last contact', 'Updated', 'Follow-up', 'Referred by'];
const ACT_HEADERS = ['Date', 'Lead ID', 'Name', 'Type', 'Note'];
const TRACKER_ID = '1TCp8ZPfJ-iGe3jJVLtrmx09Bae4rSNxV5_8WEEiA5BE';      // Lead Nurture Tracker (automatic lead emails)
const PAST_CLIENTS_ID = '1n9wwiW0lfiHZY68TShQMRKn5dDCuJ3ehoHverSlVEZI';  // Past Clients – Quarterly Updates
const DEAL_HEADERS = ['ID', 'Client', 'Lead ID', 'Address', 'Side', 'Price', 'Contract date', 'Inspection', 'Appraisal',
                      'Financing', 'Closing', 'Status', 'Notes', 'Updated'];
const DEADLINES = ['Inspection', 'Appraisal', 'Financing', 'Closing'];
const DEAL_STATUSES = ['Active', 'Closed', 'Fell through'];
const NTFY_TOPIC = 'md605-leads-1edb47408730';   // same private phone-alert topic as the website
const CRM_URL = 'https://605homesearch.com/crm/';
const DATE_COLS = ['Last contact', 'Follow-up', 'Contract date', 'Inspection', 'Appraisal', 'Financing', 'Closing'];
const SOURCE_HEADERS = ['Source name', 'Google Sheet link', 'Rows imported', 'Last sync', 'Tag with its own Source column? (yes/no)', 'Status for these leads (blank = New)'];
const STATUSES = ['New', 'Contacted', 'Appointment set', 'Active client', 'Under contract', 'Closed', 'Past client', 'Not a fit'];
const ADD_SOURCES = ['Realtor.com', 'Open house', 'Referral', 'Sign call', 'Facebook / Instagram', 'Cold call', 'Team round-robin', 'Other'];
const L = {}; LEAD_HEADERS.forEach(function (h, i) { L[h] = i; });

// Header names in the source sheets that mean the same thing (lower case)
const ALIASES = {
  name: ['name', 'full name', 'client name'],
  email: ['email', 'e-mail', 'email address'],
  phone: ['phone', 'phone number', 'cell'],
  date: ['date', 'signed up', 'added', 'date added', 'closing date', 'timestamp'],
  closing: ['closing date'],
  salePrice: ['purchase/sale price', 'sale price', 'purchase price'],
  looking: ['looking to', 'type of lead', 'lead type', 'side (buyer/seller)', 'side'],
  source: ['source', 'lead source'],
  address: ['property address', 'address'],
  timeline: ['timeline'],
  language: ['language'],
  notes: ['notes', 'message'],
  search: ['search', 'areas', 'area', 'city'],
  minPrice: ['min price'],
  maxPrice: ['max price'],
};

// ---------- One-time setup ----------
function setup() {
  const ss = SpreadsheetApp.getActive();
  let leads = ss.getSheetByName('Leads');
  if (!leads) { leads = ss.getSheets()[0]; leads.setName('Leads'); }
  leads.getRange(1, 1, 1, LEAD_HEADERS.length).setValues([LEAD_HEADERS])
    .setFontWeight('bold').setBackground('#13203b').setFontColor('#ffffff');
  leads.setFrozenRows(1);
  leads.getRange(2, L['Status'] + 1, 1000, 1).setDataValidation(
    SpreadsheetApp.newDataValidation().requireValueInList(STATUSES, true).setAllowInvalid(true).build());

  let src = ss.getSheetByName('Sources');
  if (!src) src = ss.insertSheet('Sources');
  src.getRange(1, 1, 1, SOURCE_HEADERS.length).setValues([SOURCE_HEADERS])
    .setFontWeight('bold').setBackground('#13203b').setFontColor('#ffffff');
  src.setFrozenRows(1);
  if (src.getLastRow() < 2) {
    src.getRange(2, 1, 2, 3).setValues([['Website', '', 0], ['Listing alerts', '', 0]]);
  }
  src.setColumnWidth(2, 420);

  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'syncSources') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('syncSources').timeBased().everyMinutes(15).create();
  try { syncSources(); } catch (err) { console.log('First sync skipped: ' + err); }
}

// ---------- Pull in new leads from the source sheets ----------
function syncSources() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return { added: 0, merged: 0 };
  let added = 0, merged = 0;
  try {
    const ss = SpreadsheetApp.getActive();
    const src = ss.getSheetByName('Sources');
    const leads = ss.getSheetByName('Leads');
    if (!src || !leads) return { added: 0, merged: 0 };
    const sources = src.getLastRow() > 1 ? src.getRange(2, 1, src.getLastRow() - 1, 6).getValues() : [];
    ensureHeaders_(leads, LEAD_HEADERS);
    const data = leads.getDataRange().getValues();
    const index = buildIndex_(data);

    sources.forEach(function (s, i) {
      const label = String(s[0] || '').trim(), url = String(s[1] || '').trim();
      let done = Number(s[2]) || 0;
      if (!label || !url) return;
      let rows;
      try { rows = SpreadsheetApp.openByUrl(url).getSheets()[0].getDataRange().getValues(); }
      catch (err) { src.getRange(i + 2, 4).setValue('Can’t open this link: ' + err.message); return; }
      if (rows.length < 2) return;
      const map = headerMap_(rows[0]);
      for (let r = Math.max(1, done + 1); r < rows.length; r++) {
        const lead = fromRow_(rows[r], map, label, /^y/i.test(String(s[4] || '')));
        lead.status = String(s[5] || '').trim();
        if (!lead.name && !lead.email && !lead.phone) continue;
        const hit = find_(index, lead.email, lead.phone);
        if (hit > -1) { mergeInto_(data[hit], lead); merged++; }
        else {
          const row = newRow_(lead);
          // Brand-new lead (signed up in the last 2 days): put them on today's call list
          if (!lead.status && Date.now() - new Date(row[L['Added']]).getTime() < 2 * 864e5 && !/agent:\s*yes/i.test(lead.notes)) row[L['Follow-up']] = new Date();
          data.push(row);
          addToIndex_(index, data.length - 1, lead.email, lead.phone);
          added++;
        }
      }
      src.getRange(i + 2, 3, 1, 2).setValues([[rows.length - 1, new Date()]]);
    });

    if (added || merged) {
      leads.getRange(1, 1, data.length, LEAD_HEADERS.length).setValues(data.map(function (r) {
        while (r.length < LEAD_HEADERS.length) r.push('');
        const ph = r[L['Phone']];
        if (ph !== '' && r !== data[0] && String(ph).charAt(0) !== "'") r[L['Phone']] = "'" + ph; // keep phones as text
        return r.slice(0, LEAD_HEADERS.length);
      }));
    }
  } finally { lock.releaseLock(); }
  return { added: added, merged: merged };
}

function fromRow_(row, map, label, ownSource) {
  function get(k) { return map[k] > -1 ? String(row[map[k]] == null ? '' : row[map[k]]).trim() : ''; }
  let price = '';
  const lo = get('minPrice'), hi = get('maxPrice');
  if (lo || hi) price = (lo ? money_(lo) : 'Any') + ' – ' + (hi ? money_(hi) : 'Any');
  const dateVal = map.date > -1 ? row[map.date] : '';
  return {
    added: dateVal instanceof Date ? dateVal : (dateVal ? new Date(dateVal) : new Date()),
    name: get('name'), email: get('email').toLowerCase(), phone: get('phone').replace(/^'/, ''),
    source: /^open house/i.test(get('looking')) ? 'Open house' : ((ownSource && get('source')) || label), looking: get('looking'), timeline: get('timeline'),
    language: /espa/i.test(get('language')) ? 'Español' : (get('language') ? 'English' : ''),
    price: price, areas: get('search'),
    notes: [closed_(row, map), get('address') ? 'Property: ' + get('address') : '', get('notes')].filter(String).join(' · '),
  };
}

function closed_(row, map) {
  if (map.closing < 0 && map.salePrice < 0) return '';
  const d = map.closing > -1 ? row[map.closing] : '', p = map.salePrice > -1 ? row[map.salePrice] : '';
  const ds = d instanceof Date ? Utilities.formatDate(d, Session.getScriptTimeZone(), 'MMM d, yyyy') : String(d || '');
  return ['Closed' + (ds ? ' ' + ds : ''), p ? money_(p) : ''].filter(String).join(' · ');
}

function headerMap_(headers) {
  const h = headers.map(function (x) { return String(x).trim().toLowerCase(); });
  const map = {};
  Object.keys(ALIASES).forEach(function (k) {
    map[k] = -1;
    for (let i = 0; i < h.length; i++) if (ALIASES[k].indexOf(h[i]) > -1) { map[k] = i; break; }
  });
  return map;
}

function newRow_(lead) {
  const row = new Array(LEAD_HEADERS.length).fill('');
  row[L['ID']] = Utilities.getUuid().slice(0, 8);
  row[L['Added']] = isNaN(lead.added) ? new Date() : lead.added;
  row[L['Name']] = lead.name;
  row[L['Phone']] = lead.phone ? "'" + lead.phone : '';
  row[L['Email']] = lead.email;
  row[L['Source']] = lead.source;
  row[L['Looking to']] = lead.looking;
  row[L['Timeline']] = lead.timeline;
  row[L['Language']] = lead.language;
  row[L['Status']] = lead.status || 'New';
  row[L['Price range']] = lead.price;
  row[L['Areas']] = lead.areas;
  row[L['Notes']] = lead.notes;
  row[L['Updated']] = new Date();
  return row;
}

// Same person again: add the new source tag and fill in anything that was blank
function mergeInto_(row, lead) {
  const tags = String(row[L['Source']] || '').split(',').map(function (t) { return t.trim(); }).filter(String);
  if (tags.indexOf(lead.source) < 0) tags.push(lead.source);
  row[L['Source']] = tags.join(', ');
  [['Name', 'name'], ['Email', 'email'], ['Looking to', 'looking'], ['Timeline', 'timeline'],
   ['Language', 'language'], ['Price range', 'price'], ['Areas', 'areas']].forEach(function (p) {
    if (!row[L[p[0]]] && lead[p[1]]) row[L[p[0]]] = lead[p[1]];
  });
  if (!row[L['Phone']] && lead.phone) row[L['Phone']] = "'" + lead.phone;
  if (lead.notes && String(row[L['Notes']]).indexOf(lead.notes) < 0) {
    row[L['Notes']] = (row[L['Notes']] ? row[L['Notes']] + '\n' : '') + '[' + lead.source + '] ' + lead.notes;
  }
  if (lead.status && (!row[L['Status']] || row[L['Status']] === 'New')) row[L['Status']] = lead.status;
  row[L['Updated']] = new Date();
}

function buildIndex_(data) {
  const index = { email: {}, phone: {} };
  for (let i = 1; i < data.length; i++) addToIndex_(index, i, data[i][L['Email']], data[i][L['Phone']]);
  return index;
}
function addToIndex_(index, i, email, phone) {
  const e = String(email || '').toLowerCase().trim(), p = digits_(phone);
  if (e) index.email[e] = i;
  if (p) index.phone[p] = i;
}
function find_(index, email, phone) {
  const e = String(email || '').toLowerCase().trim(), p = digits_(phone);
  if (e && index.email[e] != null) return index.email[e];
  if (p && index.phone[p] != null) return index.phone[p];
  return -1;
}

// ---------- Web app ----------
function doGet(e) {
  // ?q=email-or-phone (from a phone alert): opens straight to that lead
  const q = String((e && e.parameter && e.parameter.q) || '').slice(0, 120);
  const view = String((e && e.parameter && e.parameter.view) || '').replace(/[^a-z]/gi, '').slice(0, 10);
  const html = PAGE_HTML.replace('/*START_Q*/', 'var START_Q=' + JSON.stringify(q).replace(/</g, '\\u003c') + ';var START_VIEW=' + JSON.stringify(view) + ';');
  return HtmlService.createHtmlOutput(html)
    .setTitle('CRM · Marcos Diaz')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, maximum-scale=1');
}

// Called from the page
function apiLeads() {
  const sh = SpreadsheetApp.getActive().getSheetByName('Leads');
  ensureHeaders_(sh, LEAD_HEADERS);
  const data = sh.getDataRange().getValues();
  const out = [];
  for (let i = 1; i < data.length; i++) {
    const r = data[i];
    if (!r[L['ID']] && !r[L['Name']]) continue;
    const o = {};
    LEAD_HEADERS.forEach(function (h, j) {
      const v = r[j];
      o[h] = cell_(h, v);
    });
    out.push(o);
  }
  out.sort(function (a, b) { return String(b['Added']).localeCompare(String(a['Added'])); });
  return { leads: out, statuses: STATUSES, sources: ADD_SOURCES, deals: dealsList_(), dealStatuses: DEAL_STATUSES, today: today_(), activity: activitySummary_() };
}

function apiSave(lead) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = SpreadsheetApp.getActive().getSheetByName('Leads');
    ensureHeaders_(sh, LEAD_HEADERS);
    const data = sh.getDataRange().getValues();
    const clean = {};
    ['Name', 'Phone', 'Email', 'Source', 'Looking to', 'Timeline', 'Language', 'Status', 'Price range', 'Areas', 'Notes', 'Last contact', 'Follow-up', 'Referred by']
      .forEach(function (k) { clean[k] = String(lead[k] || '').replace(/^[=+\-@]+/, '').slice(0, 3000); });
    clean['Email'] = clean['Email'].toLowerCase().trim();
    if (!clean['Name'] && !clean['Phone'] && !clean['Email']) throw new Error('Add a name, phone or email.');
    if (clean['Referred by'] && !clean['Source']) clean['Source'] = 'Referral';

    let rowIdx = -1;
    if (lead['ID']) for (let i = 1; i < data.length; i++) if (String(data[i][L['ID']]) === String(lead['ID'])) { rowIdx = i; break; }
    if (rowIdx < 0) {
      // New lead: if this person is already in the list, update them instead of adding a duplicate
      const hit = find_(buildIndex_(data), clean['Email'], clean['Phone']);
      if (hit > -1) {
        rowIdx = hit;
        mergeInto_(data[hit], { source: clean['Source'] || 'Other', notes: clean['Notes'] });
        clean['Source'] = data[hit][L['Source']];
        clean['Notes'] = data[hit][L['Notes']];
      }
    }
    let row;
    if (rowIdx > -1) {
      row = data[rowIdx];
      Object.keys(clean).forEach(function (k) { if (clean[k] || k === 'Notes' || k === 'Last contact' || k === 'Follow-up' || k === 'Referred by') row[L[k]] = clean[k]; });
      while (row.length < LEAD_HEADERS.length) row.push('');
    } else {
      row = newRow_({ name: clean['Name'], phone: '', email: clean['Email'], source: clean['Source'] || 'Other',
        looking: clean['Looking to'], timeline: clean['Timeline'], language: clean['Language'], status: clean['Status'] || 'New',
        price: clean['Price range'], areas: clean['Areas'], notes: clean['Notes'] });
      row[L['Last contact']] = clean['Last contact'];
      row[L['Follow-up']] = clean['Follow-up'];
      row[L['Referred by']] = clean['Referred by'];
    }
    row[L['Phone']] = clean['Phone'] ? "'" + clean['Phone'] : '';
    row[L['Updated']] = new Date();
    if (rowIdx > -1) sh.getRange(rowIdx + 1, 1, 1, LEAD_HEADERS.length).setValues([row.slice(0, LEAD_HEADERS.length)]);
    else sh.appendRow(row);
    return { ok: true, id: row[L['ID']] };
  } finally { lock.releaseLock(); }
}

function apiSync() { return syncSources(); }

// ---------- Call / text log ----------
function actSheet_() {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName('Activity');
  if (!sh) { sh = ss.insertSheet('Activity'); sh.setFrozenRows(1); }
  ensureHeaders_(sh, ACT_HEADERS);
  return sh;
}

// Log a call/text/visit, set the next follow-up, and mark New leads as Contacted
function apiLog(o) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const type = String(o.type || 'Note').slice(0, 40), note = String(o.note || '').replace(/^[=+\-@]+/, '').slice(0, 2000);
    const sh = SpreadsheetApp.getActive().getSheetByName('Leads');
    ensureHeaders_(sh, LEAD_HEADERS);
    const data = sh.getDataRange().getValues();
    let idx = -1;
    for (let i = 1; i < data.length; i++) if (String(data[i][L['ID']]) === String(o.id)) { idx = i; break; }
    if (idx < 0) throw new Error('Lead not found');
    actSheet_().appendRow([new Date(), o.id, data[idx][L['Name']], type, note]);
    const row = data[idx]; while (row.length < LEAD_HEADERS.length) row.push('');
    row[L['Last contact']] = today_();
    if ('followUp' in o) row[L['Follow-up']] = String(o.followUp || '');
    if (String(row[L['Status']]) === 'New' && ['Called', 'Texted', 'Emailed', 'Met'].indexOf(type) > -1) row[L['Status']] = 'Contacted';
    if (row[L['Phone']] && String(row[L['Phone']]).charAt(0) !== "'") row[L['Phone']] = "'" + row[L['Phone']];
    row[L['Updated']] = new Date();
    sh.getRange(idx + 1, 1, 1, LEAD_HEADERS.length).setValues([row.slice(0, LEAD_HEADERS.length)]);
    return { ok: true };
  } finally { lock.releaseLock(); }
}

function activitySummary_() {
  const data = actSheet_().getDataRange().getValues();
  const week = Date.now() - 7 * 864e5, month = today_().slice(0, 7);
  const out = { week: {}, month: 0 };
  for (let i = 1; i < data.length; i++) {
    const d = data[i][0] instanceof Date ? data[i][0] : new Date(data[i][0]);
    if (isNaN(d)) continue;
    if (d.getTime() >= week) out.week[data[i][3]] = (out.week[data[i][3]] || 0) + 1;
    if (Utilities.formatDate(d, 'America/Chicago', 'yyyy-MM') === month) out.month++;
  }
  return out;
}

// Everything about one lead: your call/text log + the automatic emails they've been sent
function apiLeadDetail(id) {
  const leads = SpreadsheetApp.getActive().getSheetByName('Leads').getDataRange().getValues();
  let lead = null;
  for (let i = 1; i < leads.length; i++) if (String(leads[i][L['ID']]) === String(id)) { lead = leads[i]; break; }
  if (!lead) return { log: [], emails: [] };
  const log = [];
  const act = actSheet_().getDataRange().getValues();
  for (let i = act.length - 1; i >= 1; i--) {
    if (String(act[i][1]) !== String(id)) continue;
    log.push({ date: act[i][0] instanceof Date ? Utilities.formatDate(act[i][0], 'America/Chicago', 'yyyy-MM-dd h:mm a') : String(act[i][0]), type: act[i][3], note: act[i][4] });
  }
  const email = String(lead[L['Email']] || '').toLowerCase().trim(), phone = digits_(lead[L['Phone']]);
  const out = { log: log, emails: [], nurture: null, pastClient: null };
  try {
    const t = SpreadsheetApp.openById(TRACKER_ID).getSheets()[0].getDataRange().getValues();
    const h = t[0].map(function (x) { return String(x).trim(); }), c = function (n) { return h.indexOf(n); };
    for (let i = 1; i < t.length; i++) {
      const e = String(t[i][c('Email')] || '').toLowerCase().trim(), p = digits_(t[i][c('Phone')]);
      if (!((email && e === email) || (phone && p === phone))) continue;
      const fmt = function (v) { return v instanceof Date ? Utilities.formatDate(v, 'America/Chicago', 'yyyy-MM-dd') : String(v || ''); };
      out.nurture = { status: String(t[i][c('Status')] || ''), next: fmt(t[i][c('Next Email Due')]), sent: String(t[i][c('Emails Sent')] || '0') };
      String(t[i][c('Email Log')] || '').split(';').map(function (x) { return x.trim(); }).filter(String).reverse()
        .forEach(function (x) { const m = x.match(/^(\d{4}-\d{2}-\d{2}):\s*(.*)$/); out.emails.push(m ? { date: m[1], subject: m[2] } : { date: '', subject: x }); });
      break;
    }
  } catch (err) { out.nurtureError = 'Couldn’t read the Lead Nurture Tracker'; }
  try {
    const t = SpreadsheetApp.openById(PAST_CLIENTS_ID).getSheets()[0].getDataRange().getValues();
    const h = t[0].map(function (x) { return String(x).trim(); }), c = function (n) { return h.indexOf(n); };
    for (let i = 1; i < t.length; i++) {
      if (!email || String(t[i][c('Email')] || '').toLowerCase().trim() !== email) continue;
      const ls = t[i][c('Last Sent')];
      out.pastClient = { send: String(t[i][c('Send (Yes/No)')] || ''), type: String(t[i][c('Email Type')] || ''),
        lastSent: ls instanceof Date ? Utilities.formatDate(ls, 'America/Chicago', 'yyyy-MM-dd') : String(ls || '') };
      break;
    }
  } catch (err) { /* not critical */ }
  return out;
}

// ---------- Deals & deadlines ----------
function dealsSheet_() {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName('Deals');
  if (!sh) {
    sh = ss.insertSheet('Deals');
    sh.setFrozenRows(1);
  }
  ensureHeaders_(sh, DEAL_HEADERS);
  return sh;
}

function dealsList_() {
  const data = dealsSheet_().getDataRange().getValues();
  const out = [];
  for (let i = 1; i < data.length; i++) {
    if (!data[i][0] && !data[i][1]) continue;
    const o = {};
    DEAL_HEADERS.forEach(function (h, j) { o[h] = cell_(h, data[i][j]); });
    out.push(o);
  }
  return out;
}

function apiSaveDeal(deal) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = dealsSheet_();
    const data = sh.getDataRange().getValues();
    const D = {}; DEAL_HEADERS.forEach(function (h, i) { D[h] = i; });
    const row = new Array(DEAL_HEADERS.length).fill('');
    DEAL_HEADERS.forEach(function (h) { if (h !== 'ID' && h !== 'Updated') row[D[h]] = String(deal[h] || '').replace(/^[=+\-@]+/, '').slice(0, 2000); });
    if (!row[D['Client']]) throw new Error('Add the client name.');
    row[D['Status']] = row[D['Status']] || 'Active';
    row[D['Updated']] = new Date();
    let idx = -1;
    if (deal['ID']) for (let i = 1; i < data.length; i++) if (String(data[i][0]) === String(deal['ID'])) { idx = i; break; }
    row[D['ID']] = idx > -1 ? data[idx][0] : 'D' + Utilities.getUuid().slice(0, 7);
    if (idx > -1) sh.getRange(idx + 1, 1, 1, DEAL_HEADERS.length).setValues([row]);
    else sh.appendRow(row);
    // Keep the client's lead status in step (this also stops their nurture emails)
    if (row[D['Lead ID']]) {
      const leads = SpreadsheetApp.getActive().getSheetByName('Leads');
      const ld = leads.getDataRange().getValues();
      for (let i = 1; i < ld.length; i++) {
        if (String(ld[i][L['ID']]) !== String(row[D['Lead ID']])) continue;
        const cur = String(ld[i][L['Status']]);
        let next = '';
        if (row[D['Status']] === 'Active' && ['New', 'Contacted', 'Appointment set', 'Active client'].indexOf(cur) > -1) next = 'Under contract';
        if (row[D['Status']] === 'Closed' && cur !== 'Past client') next = 'Closed';
        if (next) leads.getRange(i + 1, L['Status'] + 1).setValue(next);
        break;
      }
    }
    return { ok: true, id: row[D['ID']] };
  } finally { lock.releaseLock(); }
}

// ---------- Morning phone alert: who to call today + deal deadlines coming up ----------
function morningAlert() {
  const t = today_();
  const soon = addDays_(t, 3);
  const calls = [];
  apiLeads().leads.forEach(function (l) {
    if (l['Follow-up'] && l['Follow-up'] <= t && ['Not a fit', 'Closed'].indexOf(l['Status']) < 0) calls.push(l['Name'] + (l['Follow-up'] < t ? ' (overdue)' : ''));
  });
  const dues = [];
  dealsList_().forEach(function (d) {
    if (d['Status'] !== 'Active') return;
    DEADLINES.forEach(function (k) {
      if (d[k] && d[k] >= t && d[k] <= soon) dues.push(k + ' – ' + d['Client'] + ' – ' + niceDate_(d[k]));
    });
  });
  if (!calls.length && !dues.length) return;
  const title = 'Today: ' + [calls.length ? calls.length + ' to call' : '', dues.length ? dues.length + ' deadline' + (dues.length > 1 ? 's' : '') : ''].filter(String).join(', ');
  const lines = dues.map(function (d) { return '⏰ ' + d; }).concat(calls.slice(0, 8).map(function (c) { return '📞 ' + c; }));
  if (calls.length > 8) lines.push('…and ' + (calls.length - 8) + ' more');
  UrlFetchApp.fetch('https://ntfy.sh', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    payload: JSON.stringify({ topic: NTFY_TOPIC, priority: dues.length ? 5 : 4, tags: ['sunrise'], title: title,
      message: lines.join('\n'), click: CRM_URL + '?view=today' }),
  });
}

// Run once: turns on the 7 AM phone alert (and sends one now so you can see it)
function setupAlerts() {
  ScriptApp.getProjectTriggers().forEach(function (tr) { if (tr.getHandlerFunction() === 'morningAlert') ScriptApp.deleteTrigger(tr); });
  ScriptApp.newTrigger('morningAlert').timeBased().everyDays(1).atHour(7).inTimezone('America/Chicago').create();
  dealsSheet_();
  morningAlert();
}

// ---------- Helpers ----------
function ensureHeaders_(sh, headers) {
  const have = sh.getRange(1, 1, 1, headers.length).getValues()[0];
  if (have.join('|') !== headers.join('|')) {
    sh.getRange(1, 1, 1, headers.length).setValues([headers]).setFontWeight('bold').setBackground('#13203b').setFontColor('#ffffff');
  }
}
function tz_() { return SpreadsheetApp.getActive().getSpreadsheetTimeZone() || 'America/Chicago'; }
function today_() { return Utilities.formatDate(new Date(), 'America/Chicago', 'yyyy-MM-dd'); }
function addDays_(ymd, n) { const d = new Date(ymd + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
function niceDate_(ymd) { return Utilities.formatDate(new Date(ymd + 'T12:00:00Z'), 'UTC', 'EEE MMM d'); }
function cell_(h, v) {
  if (v instanceof Date) return DATE_COLS.indexOf(h) > -1 ? Utilities.formatDate(v, tz_(), 'yyyy-MM-dd') : v.toISOString();
  return String(v == null ? '' : v).replace(/^'/, '');
}
function digits_(v) { const d = String(v || '').replace(/\D/g, ''); return d.length >= 10 ? d.slice(-10) : ''; }
function money_(v) { const n = Number(String(v).replace(/[^0-9.]/g, '')); return n ? '$' + Math.round(n).toLocaleString('en-US') : String(v); }

// ---------- The page ----------
const PAGE_HTML = `<!DOCTYPE html><html><head><base target="_top"><meta charset="utf-8">
<style>
:root{--navy:#13203b;--copper:#b98b5c;--ivory:#faf7f2;--line:#e6e0d6;--ink:#1a2237;--muted:#6b7385;--red:#b3261e}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;background:var(--ivory);color:var(--ink);font-size:16px}
header{background:var(--navy);color:#fff;padding:14px 16px;position:sticky;top:0;z-index:5}
.top{display:flex;align-items:center;gap:10px}.mono{width:34px;height:34px;border:1.5px solid var(--copper);color:var(--copper);display:grid;place-items:center;font-family:Georgia,serif;font-size:15px;border-radius:50%}
h1{font-size:18px;margin:0;font-weight:600;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}h1 small{overflow:hidden;text-overflow:ellipsis}h1 small{display:block;font-size:12px;color:#c9cfdb;font-weight:400}
.btn{border:0;border-radius:8px;padding:10px 14px;font-size:15px;font-weight:600;cursor:pointer;white-space:nowrap}.top .btn{padding:9px 11px}
.add{background:var(--copper);color:#fff}.ghost{background:transparent;color:#fff;border:1px solid #3a4866}
input,select,textarea{width:100%;font-size:16px;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink);font-family:inherit}
.search{margin-top:12px;border:0}
.chips{display:flex;gap:8px;overflow-x:auto;padding:10px 16px;background:#fff;border-bottom:1px solid var(--line);position:sticky;top:112px;z-index:4}
.chip{white-space:nowrap;border:1px solid var(--line);background:#fff;border-radius:20px;padding:6px 12px;font-size:14px;color:var(--ink);cursor:pointer}
.chip.on{background:var(--navy);color:#fff;border-color:var(--navy)}.chip.hot{border-color:var(--copper);color:#7a5532;font-weight:600}.chip.hot.on{background:var(--copper);color:#fff}
.count{padding:10px 16px 0;color:var(--muted);font-size:14px}.sec{padding:14px 16px 0;font-size:13px;font-weight:700;color:var(--navy);text-transform:uppercase;letter-spacing:.04em}
.list{padding:8px 12px 90px}.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0;cursor:pointer}
.card.deal{border-left:4px solid var(--navy)}
.row1{display:flex;justify-content:space-between;gap:8px;align-items:baseline}.nm{font-weight:600;font-size:17px}.dt{color:var(--muted);font-size:13px;white-space:nowrap}
.meta{color:var(--muted);font-size:14px;margin-top:3px}.tags{margin-top:7px;display:flex;flex-wrap:wrap;gap:6px}
.tag{font-size:12px;padding:3px 8px;border-radius:12px;background:#f1e7dc;color:#7a5532}.st{background:#e8ecf4;color:var(--navy)}.st.New{background:var(--copper);color:#fff}
.fu{background:#fff4e5;color:#8a5a00;font-weight:600}.fu.due{background:var(--copper);color:#fff}.fu.late{background:var(--red);color:#fff}
.dl{margin-top:6px;font-size:14px;font-weight:600;color:var(--navy)}.dl.urgent{color:var(--red)}
.sheet{position:fixed;inset:0;background:rgba(19,32,59,.45);display:none;z-index:10}.sheet.open{display:block}
.panel{position:absolute;left:0;right:0;bottom:0;top:28px;background:var(--ivory);border-radius:14px 14px 0 0;overflow:auto;padding:16px 16px 40px;max-width:640px;margin:0 auto}
.phead{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}.phead h2{margin:0;font-size:20px}
.x{background:none;border:0;font-size:28px;color:var(--muted);cursor:pointer;line-height:1}
.actions{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:6px 0 14px}.actions a{text-align:center;text-decoration:none;background:var(--navy);color:#fff;padding:11px 0;border-radius:8px;font-weight:600;font-size:15px}
.actions a.off{opacity:.35;pointer-events:none}
label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.quick{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.quick button{border:1px solid var(--line);background:#fff;border-radius:16px;padding:6px 10px;font-size:13px;color:var(--ink);cursor:pointer}
.fubox{background:#fff;border:1px solid var(--copper);border-radius:10px;padding:10px 12px;margin-top:12px}.fubox label{margin-top:0;color:#7a5532;font-weight:600}
.save{background:var(--copper);color:#fff;width:100%;margin-top:16px;padding:13px}.sub{background:#fff;color:var(--navy);border:1px solid var(--navy);width:100%;margin-top:10px;padding:11px}
.foot{color:var(--muted);font-size:13px;margin-top:10px}.empty{text-align:center;color:var(--muted);padding:30px 10px}
.logrow{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}.logrow button{border:1px solid var(--navy);background:#fff;color:var(--navy);border-radius:16px;padding:7px 11px;font-size:13px;font-weight:600;cursor:pointer}
.logrow button.on{background:var(--navy);color:#fff}
.hist{margin-top:16px}.hist h3{font-size:14px;margin:14px 0 6px;color:var(--navy);text-transform:uppercase;letter-spacing:.04em}
.hi{background:#fff;border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:6px 0;font-size:14px}.hi b{color:var(--navy)}.hi small{color:var(--muted);display:block}
.tpl{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0;cursor:pointer}.tpl b{display:block;color:var(--navy);margin-bottom:3px}.tpl span{font-size:14px;color:var(--ink)}
.stat{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0}.stat h3{margin:0 0 8px;font-size:14px;color:var(--navy);text-transform:uppercase;letter-spacing:.04em}
.big{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center}.big div{background:var(--ivory);border-radius:8px;padding:8px 4px}.big b{display:block;font-size:22px;color:var(--navy)}.big span{font-size:12px;color:var(--muted)}
.bar{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:14px}.bar span{width:42%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bar i{display:block;height:10px;background:var(--copper);border-radius:5px}.bar em{font-style:normal;color:var(--muted);font-size:13px}
.qr{text-align:center;margin-top:14px}.qr img{width:240px;height:240px;background:#fff;padding:8px;border:1px solid var(--line);border-radius:10px}.qr a{display:block;margin-top:8px;color:var(--navy);word-break:break-all;font-size:13px}
.toggle{display:flex;gap:6px;margin-bottom:6px}.toggle button{flex:1;border:1px solid var(--line);background:#fff;border-radius:8px;padding:8px;font-weight:600;cursor:pointer}.toggle button.on{background:var(--navy);color:#fff;border-color:var(--navy)}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--navy);color:#fff;padding:10px 16px;border-radius:8px;font-size:14px;display:none;z-index:20}
</style></head><body>
<header><div class="top"><div class="mono">MD</div><h1>My Leads<small>605homesearch.com CRM</small></h1>
<button class="btn ghost" id="qrBtn" title="Open house sign-in QR code">QR</button><button class="btn ghost" id="sync" title="Pull in new website leads now">↻</button><button class="btn add" id="addBtn">+ Add</button></div>
<input class="search" id="q" placeholder="Search name, phone, email, notes…" autocomplete="off"></header>
<div class="chips" id="chips"></div><div class="count" id="count">Loading…</div><div id="list" class="list"></div>

<div class="sheet" id="sheet"><div class="panel">
<div class="phead"><h2 id="ptitle">Lead</h2><button class="x" data-close="sheet">×</button></div>
<div class="actions" id="actions"><a id="aCall">Call</a><a id="aText">Text</a><a id="aMail">Email</a></div>
<div class="logrow" id="logrow"><button type="button" data-t="Called">Called</button><button type="button" data-t="Texted">Texted</button><button type="button" data-t="Left voicemail">Left VM</button><button type="button" data-t="No answer">No answer</button><button type="button" data-t="Met">Met</button><button type="button" data-t="Note">+ Note</button></div>
<form id="f">
<div class="fubox"><label>Next follow-up</label><input name="Follow-up" type="date" id="fFu">
<div class="quick" id="fuQuick"><button type="button" data-d="0">Today</button><button type="button" data-d="1">Tomorrow</button><button type="button" data-d="3">3 days</button><button type="button" data-d="7">1 week</button><button type="button" data-d="14">2 weeks</button><button type="button" data-d="30">1 month</button><button type="button" data-d="">Clear</button></div></div>
<label>Name</label><input name="Name">
<div class="two"><div><label>Phone</label><input name="Phone" type="tel"></div><div><label>Email</label><input name="Email" type="email"></div></div>
<div class="two"><div><label>Status</label><select name="Status" id="fStatus"></select></div><div><label>Source</label><input name="Source" id="fSource" list="srcList"><datalist id="srcList"></datalist></div></div>
<div class="two"><div><label>Looking to</label><select name="Looking to"><option></option><option>Buy</option><option>Sell</option><option>Buy and sell</option><option>Rent</option><option>Invest</option><option>Market updates</option><option>Buyer</option><option>Seller</option><option>Buyer &amp; Seller</option></select></div>
<div><label>Timeline</label><select name="Timeline"><option></option><option>0–3 months</option><option>3–6 months</option><option>6–12 months</option><option>12+ months</option><option>Just looking</option></select></div></div>
<div class="two"><div><label>Price range</label><input name="Price range"></div><div><label>Areas</label><input name="Areas"></div></div>
<div class="two"><div><label>Language</label><select name="Language"><option></option><option>English</option><option>Español</option></select></div><div><label>Last contact</label><input name="Last contact" type="date"></div></div>
<label>Referred by</label><input name="Referred by" list="leadNames2" placeholder="Who sent you this lead?"><datalist id="leadNames2"></datalist>
<label>Notes</label><textarea name="Notes" rows="5"></textarea>
<button class="btn save" type="submit" id="saveBtn">Save</button>
<button class="btn sub" type="button" id="toDeal">+ Add a deal for this client</button>
<div class="foot" id="pfoot"></div></form>
<div class="hist" id="hist"></div>
</div></div>

<div class="sheet" id="dsheet"><div class="panel">
<div class="phead"><h2 id="dtitle">Deal</h2><button class="x" data-close="dsheet">×</button></div>
<form id="df">
<label>Client</label><input name="Client" list="leadNames" autocomplete="off"><datalist id="leadNames"></datalist>
<label>Property address</label><input name="Address">
<div class="two"><div><label>Side</label><select name="Side"><option>Buyer</option><option>Seller</option><option>Both</option></select></div><div><label>Price</label><input name="Price" inputmode="numeric"></div></div>
<div class="two"><div><label>Status</label><select name="Status" id="dStatus"></select></div><div><label>Contract date</label><input name="Contract date" type="date"></div></div>
<div class="two"><div><label>Inspection deadline</label><input name="Inspection" type="date"></div><div><label>Appraisal deadline</label><input name="Appraisal" type="date"></div></div>
<div class="two"><div><label>Financing deadline</label><input name="Financing" type="date"></div><div><label>Closing date</label><input name="Closing" type="date"></div></div>
<label>Notes</label><textarea name="Notes" rows="4"></textarea>
<button class="btn save" type="submit" id="dSave">Save deal</button>
<div class="foot">You'll get a phone alert at 7 AM when a deadline is 3 days away or less.</div></form>
</div></div>
<div class="sheet" id="lsheet"><div class="panel">
<div class="phead"><h2 id="ltitle">Log</h2><button class="x" data-close="lsheet">×</button></div>
<div class="logrow" id="ltypes"><button type="button" data-t="Called">Called</button><button type="button" data-t="Texted">Texted</button><button type="button" data-t="Emailed">Emailed</button><button type="button" data-t="Left voicemail">Left VM</button><button type="button" data-t="No answer">No answer</button><button type="button" data-t="Met">Met</button><button type="button" data-t="Note">Note</button></div>
<label>What happened? (optional)</label><textarea id="lnote" rows="4" placeholder="e.g. Wants 3 bed in Tea under $300K, pre-approval next week"></textarea>
<div class="fubox"><label>Next follow-up</label><input type="date" id="lfu">
<div class="quick" id="lfuQuick"><button type="button" data-d="1">Tomorrow</button><button type="button" data-d="3">3 days</button><button type="button" data-d="7">1 week</button><button type="button" data-d="14">2 weeks</button><button type="button" data-d="30">1 month</button><button type="button" data-d="90">3 months</button><button type="button" data-d="">None</button></div></div>
<button class="btn save" type="button" id="lsave">Save to history</button>
</div></div>

<div class="sheet" id="tsheet"><div class="panel">
<div class="phead"><h2>Text <span id="tname"></span></h2><button class="x" data-close="tsheet">×</button></div>
<div class="toggle"><button type="button" data-lang="en">English</button><button type="button" data-lang="es">Español</button></div>
<div id="tlist"></div>
<div class="foot">Tap a message to open it in your Messages app. You can edit it before you send. Then log it and pick the next follow-up.</div>
</div></div>

<div class="sheet" id="qsheet"><div class="panel">
<div class="phead"><h2>Open house sign-in</h2><button class="x" data-close="qsheet">×</button></div>
<label>Property address</label><input id="qaddr" list="dealAddrs" placeholder="e.g. 1212 S Van Eps Ave"><datalist id="dealAddrs"></datalist>
<button class="btn save" type="button" id="qmake">Make sign-in QR code</button>
<div class="qr" id="qout"></div>
<div class="foot">Print the QR code or open the sign-in link on a tablet at the door. Guests who sign in go straight into your CRM (source "Open house"), land on your Today list, and get your open house follow-up emails. Anyone who says they already have an agent gets only a thank-you.</div>
</div></div>
<div class="toast" id="toast"></div>
<script>
/*START_Q*/
var S={leads:[],deals:[],statuses:[],sources:[],dealStatuses:[],today:'',filter:null,cur:null,dcur:null,activity:{week:{},month:0},ltype:'Called',tlang:'en'};
var DL=['Inspection','Appraisal','Financing','Closing'];
function $(id){return document.getElementById(id)}
function esc(s){return String(s||'').replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function toast(m){var t=$('toast');t.textContent=m;t.style.display='block';clearTimeout(t._t);t._t=setTimeout(function(){t.style.display='none'},2800)}
function dnum(ymd){var p=String(ymd).slice(0,10).split('-');return Date.UTC(+p[0],+p[1]-1,+p[2])/864e5}
function diff(ymd){return Math.round(dnum(ymd)-dnum(S.today))}
function addDays(n){var d=new Date(dnum(S.today)*864e5+n*864e5+432e5);return d.toISOString().slice(0,10)}
function short(ymd){var d=new Date(dnum(ymd)*864e5+432e5);return d.toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',timeZone:'UTC'})}
function ago(iso){if(!iso)return'';var d=new Date(iso),n=(Date.now()-d)/864e5;if(n<1)return'Today';if(n<2)return'Yesterday';if(n<7)return Math.floor(n)+'d ago';return d.toLocaleDateString('en-US',{month:'short',day:'numeric'})}
function tags(l){return String(l.Source||'Other').split(',').map(function(t){return t.trim()}).filter(String)}
function dueLead(l){return l['Follow-up']&&diff(l['Follow-up'])<=0&&['Not a fit','Closed'].indexOf(l.Status)<0}
function nextDeadline(d){var best=null;DL.forEach(function(k){if(d[k]&&diff(d[k])>=0&&(!best||d[k]<best.date))best={k:k,date:d[k]}});return best}
function dealSoon(d){if(d.Status!=='Active')return false;var n=nextDeadline(d);return n&&diff(n.date)<=7}
function load(cb){google.script.run.withSuccessHandler(function(r){S.leads=r.leads;S.statuses=r.statuses;S.sources=r.sources;S.deals=r.deals||[];S.dealStatuses=r.dealStatuses||[];S.today=r.today;S.activity=r.activity||{week:{},month:0};
$('fStatus').innerHTML=r.statuses.map(function(s){return'<option>'+esc(s)+'</option>'}).join('');
$('dStatus').innerHTML=S.dealStatuses.map(function(s){return'<option>'+esc(s)+'</option>'}).join('');
if(S.filter===null){var v=(typeof START_VIEW!=='undefined'&&START_VIEW)||'';S.filter=v==='deals'?'Deals':(v==='today'||todayCount()>0)?'Today':'All'}
render();if(cb)cb()}).withFailureHandler(function(e){$('count').textContent='Couldn’t load: '+e.message}).apiLeads()}
function todayCount(){return S.leads.filter(dueLead).length+S.deals.filter(dealSoon).length}
function leadCard(l){var m=[l['Looking to'],l.Timeline,l.Phone||l.Email].filter(String).join(' · '),fu='';
if(l['Follow-up']){var n=diff(l['Follow-up']);fu=n<0?'<span class="tag fu late">Overdue '+(-n)+'d</span>':n===0?'<span class="tag fu due">Call today</span>':'<span class="tag fu">Follow up '+esc(short(l['Follow-up']))+'</span>'}
return'<div class="card" data-id="'+esc(l.ID)+'"><div class="row1"><span class="nm">'+esc(l.Name||'(no name)')+'</span><span class="dt">'+ago(l.Added)+'</span></div>'+
(m?'<div class="meta">'+esc(m)+'</div>':'')+'<div class="tags">'+fu+'<span class="tag st '+esc((l.Status||'New').replace(/\\s/g,''))+'">'+esc(l.Status||'New')+'</span>'+
tags(l).map(function(t){return'<span class="tag">'+esc(t)+'</span>'}).join('')+(l.Language==='Español'?'<span class="tag">ES</span>':'')+'</div></div>'}
function dealCard(d){var n=nextDeadline(d),line='';
if(d.Status!=='Active')line=esc(d.Status)+(d.Closing?' · '+esc(short(d.Closing)):'');
else if(n){var k=diff(n.date);line=esc(n.k)+' · '+esc(short(n.date))+' · '+(k===0?'TODAY':k===1?'tomorrow':'in '+k+' days')}
else line='No upcoming dates – add them';
var urgent=d.Status==='Active'&&n&&diff(n.date)<=2;
return'<div class="card deal" data-deal="'+esc(d.ID)+'"><div class="row1"><span class="nm">'+esc(d.Client)+'</span><span class="dt">'+esc(d.Side||'')+'</span></div>'+
'<div class="meta">'+esc([d.Address,d.Price?'$'+Number(String(d.Price).replace(/[^0-9.]/g,'')).toLocaleString('en-US'):''].filter(String).join(' · '))+'</div>'+
'<div class="dl'+(urgent?' urgent':'')+'">⏰ '+line+'</div>'+(d.Closing&&n&&n.k!=='Closing'?'<div class="meta">Closing '+esc(short(d.Closing))+'</div>':'')+'</div>'}
function render(){var all={};S.leads.forEach(function(l){tags(l).forEach(function(t){all[t]=(all[t]||0)+1})});
var active=S.deals.filter(function(d){return d.Status==='Active'}).length;
var chips=[['Today',todayCount(),'hot'],['All',S.leads.length],['New',S.leads.filter(function(l){return l.Status==='New'}).length],['Deals',active],['Stats','📊']].concat(Object.keys(all).sort().map(function(k){return[k,all[k]]}));
$('chips').innerHTML=chips.map(function(c){return'<button class="chip'+(c[2]?' '+c[2]:'')+(S.filter===c[0]?' on':'')+'" data-f="'+esc(c[0])+'">'+esc(c[0])+' · '+c[1]+'</button>'}).join('');
var srcs={};S.sources.concat(Object.keys(all)).forEach(function(s){srcs[s]=1});$('srcList').innerHTML=Object.keys(srcs).map(function(s){return'<option value="'+esc(s)+'">'}).join('');
var nm=S.leads.map(function(l){return'<option value="'+esc(l.Name)+'">'}).join('');$('leadNames').innerHTML=nm;$('leadNames2').innerHTML=nm;$('dealAddrs').innerHTML=S.deals.map(function(d){return'<option value="'+esc(d.Address)+'">'}).join('');
var q=$('q').value.trim().toLowerCase(),qd=q.replace(/\\D/g,'');
function match(l){if(!q)return true;var hay=[l.Name,l.Email,l.Notes,l.Areas,l.Source,l.Status].join(' ').toLowerCase();return hay.indexOf(q)>-1||(qd.length>=3&&String(l.Phone).replace(/\\D/g,'').indexOf(qd)>-1)}
function dmatch(d){return !q||[d.Client,d.Address,d.Notes].join(' ').toLowerCase().indexOf(q)>-1}
var h='';
if(S.filter==='Today'){
 var ds=S.deals.filter(dealSoon).filter(dmatch).sort(function(a,b){return nextDeadline(a).date<nextDeadline(b).date?-1:1});
 var ls=S.leads.filter(dueLead).filter(match).sort(function(a,b){return a['Follow-up']<b['Follow-up']?-1:1});
 $('count').textContent=ds.length+' deadline'+(ds.length===1?'':'s')+' this week · '+ls.length+' to call';
 if(ds.length)h+='<div class="sec">Deadlines this week</div>'+ds.map(dealCard).join('');
 h+='<div class="sec">Call or text today</div>'+(ls.length?ls.map(leadCard).join(''):'<div class="empty">Nobody due today. Set a follow-up date on any lead and they’ll show up here.</div>');
}else if(S.filter==='Stats'){
 $('count').textContent='Your numbers';h=statsHtml();
}else if(S.filter==='Deals'){
 var dd=S.deals.filter(dmatch).sort(function(a,b){var o={Active:0,Closed:1,'Fell through':2};return(o[a.Status]||0)-(o[b.Status]||0)||String(a.Closing||'z').localeCompare(String(b.Closing||'z'))});
 $('count').textContent=active+' active deal'+(active===1?'':'s');
 h=dd.length?dd.map(dealCard).join(''):'<div class="empty">No deals yet. Tap + Add to add a client under contract.</div>';
}else{
 var rows=S.leads.filter(function(l){if(S.filter==='New'&&l.Status!=='New')return false;if(S.filter!=='All'&&S.filter!=='New'&&tags(l).indexOf(S.filter)<0)return false;return match(l)});
 $('count').textContent=rows.length+' lead'+(rows.length===1?'':'s');
 h=rows.length?rows.map(leadCard).join(''):'<div class="empty">No leads here yet.</div>';
}
$('list').innerHTML=h}
function fill(form,obj){Array.prototype.forEach.call(form.elements,function(el){if(!el.name)return;var v=obj&&obj[el.name]!=null?obj[el.name]:'';if(el.type==='date'&&v)v=String(v).slice(0,10);
if(el.tagName==='SELECT'&&v&&![].some.call(el.options,function(o){return o.value===v})){var o=document.createElement('option');o.textContent=v;el.appendChild(o)}el.value=v})}
function open(l){S.cur=l||null;var f=$('f');f.reset();fill(f,l||{Status:'New'});$('ptitle').textContent=l?(l.Name||'Lead'):'Add a lead';
var ph=String(l&&l.Phone||'').replace(/[^0-9+]/g,''),em=l&&l.Email||'';
$('actions').style.display=l?'grid':'none';$('logrow').style.display=l?'flex':'none';$('toDeal').style.display=l?'block':'none';$('hist').innerHTML=l?'<div class="foot">Loading history…</div>':'';if(l)loadHist(l.ID);
$('aCall').href=ph?'tel:'+ph:'#';$('aCall').className=ph?'':'off';$('aText').href=ph?'sms:'+ph:'#';$('aText').className=ph?'':'off';
$('aMail').href=em?'mailto:'+em:'#';$('aMail').className=em?'':'off';
$('pfoot').textContent=l?'Added '+(l.Added?new Date(l.Added).toLocaleDateString('en-US'):'')+' · ID '+l.ID:'Pick or type where this lead came from (Realtor.com, Open house…)';
$('sheet').classList.add('open')}
function openDeal(d,lead){S.dcur=d||null;var f=$('df');f.reset();
var pre=d||{Status:'Active'};if(!d&&lead){pre={Status:'Active',Client:lead.Name,'Lead ID':lead.ID,Side:/sell/i.test(lead['Looking to']||'')?'Seller':'Buyer'}}
S.dLead=pre['Lead ID']||'';fill(f,pre);$('dtitle').textContent=d?d.Client:'Add a deal';$('dsheet').classList.add('open')}
function close(id){$(id).classList.remove('open')}
document.addEventListener('click',function(e){var c=e.target.closest('[data-close]');if(c)close(c.getAttribute('data-close'));if(e.target.classList.contains('sheet'))close(e.target.id)});
$('chips').onclick=function(e){var b=e.target.closest('.chip');if(b){S.filter=b.getAttribute('data-f');render()}};
$('list').onclick=function(e){var c=e.target.closest('.card');if(!c)return;var id=c.getAttribute('data-id'),did=c.getAttribute('data-deal');
if(id)open(S.leads.filter(function(l){return l.ID===id})[0]);if(did)openDeal(S.deals.filter(function(d){return d.ID===did})[0])};
$('q').oninput=render;$('addBtn').onclick=function(){if(S.filter==='Deals')openDeal(null);else open(null)};
$('fuQuick').onclick=function(e){var b=e.target.closest('button');if(!b)return;var d=b.getAttribute('data-d');$('fFu').value=d===''?'':addDays(+d)};
$('toDeal').onclick=function(){var l=S.cur;close('sheet');openDeal(null,l)};
$('aCall').addEventListener('click',function(){if(S.cur)setTimeout(function(){openLog('Called')},400)});
$('aMail').addEventListener('click',function(){if(S.cur)setTimeout(function(){openLog('Emailed')},400)});
$('aText').addEventListener('click',function(e){e.preventDefault();if(S.cur)openTemplates()});
$('logrow').onclick=function(e){var b=e.target.closest('button');if(b)openLog(b.getAttribute('data-t'))};
$('f').onsubmit=function(e){e.preventDefault();var f=e.target,o={};Array.prototype.forEach.call(f.elements,function(el){if(el.name)o[el.name]=el.value});
if(S.cur)o.ID=S.cur.ID;$('saveBtn').disabled=true;$('saveBtn').textContent='Saving…';
google.script.run.withSuccessHandler(function(){$('saveBtn').disabled=false;$('saveBtn').textContent='Save';close('sheet');toast('Saved');load()})
.withFailureHandler(function(err){$('saveBtn').disabled=false;$('saveBtn').textContent='Save';toast(err.message)}).apiSave(o)};
$('df').onsubmit=function(e){e.preventDefault();var f=e.target,o={};Array.prototype.forEach.call(f.elements,function(el){if(el.name)o[el.name]=el.value});
if(S.dcur){o.ID=S.dcur.ID;o['Lead ID']=S.dcur['Lead ID']}else o['Lead ID']=S.dLead;
if(!o['Lead ID']){var hit=S.leads.filter(function(l){return String(l.Name).trim().toLowerCase()===String(o.Client).trim().toLowerCase()})[0];if(hit)o['Lead ID']=hit.ID}
$('dSave').disabled=true;$('dSave').textContent='Saving…';
google.script.run.withSuccessHandler(function(){$('dSave').disabled=false;$('dSave').textContent='Save deal';close('dsheet');toast('Deal saved');S.filter='Deals';load()})
.withFailureHandler(function(err){$('dSave').disabled=false;$('dSave').textContent='Save deal';toast(err.message)}).apiSaveDeal(o)};
$('sync').onclick=function(){toast('Checking for new leads…');google.script.run.withSuccessHandler(function(r){toast(r.added+' new, '+r.merged+' updated');load()}).withFailureHandler(function(e){toast(e.message)}).apiSync()};
function first(){return String(S.cur&&S.cur.Name||'').trim().split(/\\s+/)[0]||'there'}
function prop(){var n=String(S.cur&&S.cur.Notes||'');var m=n.match(/(?:Property|Open house):\\s*([^.·,(]+(?:Ave|St|Dr|Ct|Ln|Rd|Blvd|Cir|Pl|Way|Trl|Pkwy)\\b)/i)||n.match(/in ([0-9]+ [^.,"]+?(?:Ave|St|Dr|Ct|Ln|Rd|Blvd|Cir|Pl|Way|Trl|Pkwy))\\b/i);return m?m[1].trim():''}
var TPL={en:[
['New lead','Hi {first}, this is Marcos Diaz with Keller Williams. Thanks for reaching out! Do you have a few minutes to chat about what you are looking for?'],
['Home they asked about','Hi {first}, Marcos Diaz with Keller Williams here. Following up on {home}. Would you like to take a look at it this week?'],
['Missed call','Hi {first}, sorry I missed you! This is Marcos Diaz with Keller Williams. When is a good time to call you back?'],
['Checking in (buyer)','Hi {first}, just checking in. How is your home search going? Anything I can help with?'],
['Seller check-in','Hi {first}, Marcos Diaz with Keller Williams. Have you thought about what your home might sell for in today’s market? I can put together a free home value report for you.'],
['Open house thank-you','Hi {first}, thanks for stopping by the open house at {home}! What did you think of it?'],
['Past client','Hi {first}, hope everything is going great at home! Just checking in. Let me know if you ever need anything.'],
['Referral thank-you','Hi {first}, thank you so much for the referral! I really appreciate you thinking of me.']],
es:[
['Nuevo contacto','Hola {first}, soy Marcos Diaz de Keller Williams. ¡Gracias por contactarme! ¿Tiene unos minutos para hablar sobre lo que está buscando?'],
['Casa que preguntó','Hola {first}, soy Marcos Diaz de Keller Williams. Le escribo sobre {home}. ¿Le gustaría verla esta semana?'],
['Llamada perdida','Hola {first}, ¡perdón que no le contesté! Soy Marcos Diaz de Keller Williams. ¿Cuándo es un buen momento para llamarle?'],
['Seguimiento (comprador)','Hola {first}, solo quería saber cómo va su búsqueda de casa. ¿Le puedo ayudar en algo?'],
['Seguimiento (vendedor)','Hola {first}, soy Marcos Diaz de Keller Williams. ¿Le gustaría saber cuánto vale su casa hoy? Con gusto le preparo un reporte gratis.'],
['Gracias por visitar','Hola {first}, ¡gracias por visitar la casa abierta en {home}! ¿Qué le pareció?'],
['Cliente anterior','Hola {first}, ¡espero que todo esté muy bien en su casa! Solo quería saludarle. Aquí estoy para lo que necesite.'],
['Gracias por recomendarme','Hola {first}, ¡muchas gracias por recomendarme! Se lo agradezco mucho.']]};
function fillTpl(t){var h=prop();return t.replace(/\{first\}/g,first()).replace(/\{home\}/g,h||(S.tlang==='es'?'la casa que me preguntó':'the home you asked about'))}
function openTemplates(){S.tlang=S.cur&&S.cur.Language==='Español'?'es':'en';$('tname').textContent=first();renderTpl();$('tsheet').classList.add('open')}
function renderTpl(){[].forEach.call(document.querySelectorAll('#tsheet .toggle button'),function(b){b.classList.toggle('on',b.getAttribute('data-lang')===S.tlang)});
$('tlist').innerHTML=TPL[S.tlang].map(function(t,i){return'<div class="tpl" data-i="'+i+'"><b>'+esc(t[0])+'</b><span>'+esc(fillTpl(t[1]))+'</span></div>'}).join('')}
document.querySelector('#tsheet .toggle').onclick=function(e){var b=e.target.closest('button');if(b){S.tlang=b.getAttribute('data-lang');renderTpl()}};
$('tlist').onclick=function(e){var c=e.target.closest('.tpl');if(!c)return;var t=TPL[S.tlang][+c.getAttribute('data-i')];var ph=String(S.cur.Phone||'').replace(/[^0-9+]/g,'');
if(!ph){toast('No phone number for this lead');return}
var a=document.createElement('a');a.href='sms:'+ph+'&body='+encodeURIComponent(fillTpl(t[1]));a.target='_top';document.body.appendChild(a);a.click();a.remove();
close('tsheet');setTimeout(function(){openLog('Texted',t[0])},400)};
function openLog(type,note){if(!S.cur)return;S.ltype=type||'Called';$('ltitle').textContent='Log – '+(S.cur.Name||'');$('lnote').value=note||'';
var d=type==='No answer'||type==='Left voicemail'?1:type==='Met'?7:3;$('lfu').value=addDays(d);markType();$('lsheet').classList.add('open')}
function markType(){[].forEach.call(document.querySelectorAll('#ltypes button'),function(b){b.classList.toggle('on',b.getAttribute('data-t')===S.ltype)})}
$('ltypes').onclick=function(e){var b=e.target.closest('button');if(b){S.ltype=b.getAttribute('data-t');markType()}};
$('lfuQuick').onclick=function(e){var b=e.target.closest('button');if(!b)return;var d=b.getAttribute('data-d');$('lfu').value=d===''?'':addDays(+d)};
$('lsave').onclick=function(){var id=S.cur.ID;$('lsave').disabled=true;$('lsave').textContent='Saving…';
google.script.run.withSuccessHandler(function(){$('lsave').disabled=false;$('lsave').textContent='Save to history';close('lsheet');toast('Logged');
load(function(){var l=S.leads.filter(function(x){return x.ID===id})[0];if(l&&$('sheet').classList.contains('open'))open(l)})})
.withFailureHandler(function(err){$('lsave').disabled=false;$('lsave').textContent='Save to history';toast(err.message)})
.apiLog({id:id,type:S.ltype,note:$('lnote').value,followUp:$('lfu').value})};
function loadHist(id){google.script.run.withSuccessHandler(function(r){if(!S.cur||S.cur.ID!==id)return;var h='';
h+='<h3>Your calls &amp; notes</h3>'+(r.log.length?r.log.map(function(x){return'<div class="hi"><b>'+esc(x.type)+'</b> '+(x.note?'– '+esc(x.note):'')+'<small>'+esc(x.date)+'</small></div>'}).join(''):'<div class="foot">Nothing logged yet. Use the buttons above after you call or text.</div>');
h+='<h3>Automatic emails</h3>';
if(r.nurture)h+='<div class="foot">Lead emails: '+esc(r.nurture.status)+(r.nurture.status==='Active'&&r.nurture.next?' · next one around '+esc(short(r.nurture.next)):'')+'</div>';
if(r.emails.length)h+=r.emails.map(function(x){return'<div class="hi">'+esc(x.subject)+'<small>'+esc(x.date?short(x.date):'')+'</small></div>'}).join('');
else if(!r.pastClient)h+='<div class="foot">'+(r.nurture?'No lead emails sent yet.':'Not on your automatic lead emails.')+'</div>';
if(r.pastClient)h+='<div class="hi"><b>Past-client emails</b> '+(r.pastClient.send==='Yes'?'on':'off')+' – '+esc(r.pastClient.type)+'<small>'+(r.pastClient.lastSent?'Last quarterly email '+esc(short(r.pastClient.lastSent)):'Quarterly emails start in January')+'</small></div>';
if(r.nurtureError)h+='<div class="foot">'+esc(r.nurtureError)+'</div>';
$('hist').innerHTML=h}).withFailureHandler(function(){$('hist').innerHTML=''}).apiLeadDetail(id)}
function statsHtml(){var m=S.today.slice(0,7),pm=(function(){var d=new Date(dnum(S.today)*864e5+432e5);d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()-1);return d.toISOString().slice(0,7)})();
function mon(l){return String(l.Added||'').slice(0,7)}
var nThis=S.leads.filter(function(l){return mon(l)===m&&!/Past client/.test(l.Source)}).length,nPrev=S.leads.filter(function(l){return mon(l)===pm&&!/Past client/.test(l.Source)}).length;
var appt=S.leads.filter(function(l){return['Appointment set','Active client','Under contract','Closed'].indexOf(l.Status)>-1}).length;
var w=S.activity.week||{},calls=(w.Called||0)+(w['Left voicemail']||0)+(w['No answer']||0),texts=w.Texted||0,met=w.Met||0;
var yr=S.today.slice(0,4),closed=S.deals.filter(function(d){return d.Status==='Closed'&&String(d.Closing).slice(0,4)===yr}),act=S.deals.filter(function(d){return d.Status==='Active'});
var vol=closed.reduce(function(a,d){return a+(Number(String(d.Price).replace(/[^0-9.]/g,''))||0)},0);
function bars(obj){var ks=Object.keys(obj).sort(function(a,b){return obj[b]-obj[a]});if(!ks.length)return'<div class="foot">Nothing yet.</div>';var mx=obj[ks[0]];
return ks.slice(0,8).map(function(k){return'<div class="bar"><span>'+esc(k)+'</span><i style="width:'+Math.max(6,Math.round(obj[k]/mx*45))+'%"></i><em>'+obj[k]+'</em></div>'}).join('')}
var src={},srcM={},st={},ref={};S.leads.forEach(function(l){if(/Past client/.test(l.Source))return;tags(l).forEach(function(t){src[t]=(src[t]||0)+1;if(mon(l)===m)srcM[t]=(srcM[t]||0)+1});st[l.Status||'New']=(st[l.Status||'New']||0)+1;if(l['Referred by'])ref[l['Referred by']]=(ref[l['Referred by']]||0)+1});
return'<div class="stat"><h3>Leads</h3><div class="big"><div><b>'+nThis+'</b><span>this month</span></div><div><b>'+nPrev+'</b><span>last month</span></div><div><b>'+appt+'</b><span>appointment or better</span></div></div></div>'+
'<div class="stat"><h3>Your activity – last 7 days</h3><div class="big"><div><b>'+calls+'</b><span>calls</span></div><div><b>'+texts+'</b><span>texts</span></div><div><b>'+met+'</b><span>meetings</span></div></div></div>'+
'<div class="stat"><h3>Deals</h3><div class="big"><div><b>'+act.length+'</b><span>active</span></div><div><b>'+closed.length+'</b><span>closed in '+yr+'</span></div><div><b>'+(vol?'$'+Math.round(vol/1000)+'K':'$0')+'</b><span>closed volume</span></div></div></div>'+
'<div class="stat"><h3>Where leads come from – this month</h3>'+bars(srcM)+'</div>'+
'<div class="stat"><h3>Where leads come from – all time</h3>'+bars(src)+'</div>'+
'<div class="stat"><h3>Pipeline</h3>'+bars(st)+'</div>'+
'<div class="stat"><h3>Top referral sources</h3>'+bars(ref)+'</div>'}
$('qrBtn').onclick=function(){$('qout').innerHTML='';$('qsheet').classList.add('open')};
$('qmake').onclick=function(){var a=$('qaddr').value.trim();if(!a){toast('Type the property address');return}
var url='https://605homesearch.com/open-house/?a='+encodeURIComponent(a);
$('qout').innerHTML='<img alt="Sign-in QR code" src="https://api.qrserver.com/v1/create-qr-code/?size=480x480&margin=10&data='+encodeURIComponent(url)+'"><a href="'+esc(url)+'" target="_blank">'+esc(url)+'</a>'};
function startQ(){if(typeof START_Q==='undefined'||!START_Q)return load();$('q').value=START_Q;S.filter='All';$('count').textContent='Finding this lead…';
google.script.run.withSuccessHandler(function(){load(function(){var c=document.querySelectorAll('.card');if(c.length===1)c[0].click()})}).withFailureHandler(function(){load()}).apiSync()}
startQ();
</script></body></html>`;

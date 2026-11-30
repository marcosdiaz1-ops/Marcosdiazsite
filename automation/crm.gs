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
                      'Status', 'Price range', 'Areas', 'Notes', 'Last contact', 'Updated'];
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
    source: (ownSource && get('source')) || label, looking: get('looking'), timeline: get('timeline'),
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
  const html = PAGE_HTML.replace('/*START_Q*/', 'var START_Q=' + JSON.stringify(q).replace(/</g, '\\u003c') + ';');
  return HtmlService.createHtmlOutput(html)
    .setTitle('CRM · Marcos Diaz')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, maximum-scale=1');
}

// Called from the page
function apiLeads() {
  const sh = SpreadsheetApp.getActive().getSheetByName('Leads');
  const data = sh.getDataRange().getValues();
  const out = [];
  for (let i = 1; i < data.length; i++) {
    const r = data[i];
    if (!r[L['ID']] && !r[L['Name']]) continue;
    const o = {};
    LEAD_HEADERS.forEach(function (h, j) {
      const v = r[j];
      o[h] = v instanceof Date ? v.toISOString() : String(v == null ? '' : v).replace(/^'/, '');
    });
    out.push(o);
  }
  out.sort(function (a, b) { return String(b['Added']).localeCompare(String(a['Added'])); });
  return { leads: out, statuses: STATUSES, sources: ADD_SOURCES };
}

function apiSave(lead) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = SpreadsheetApp.getActive().getSheetByName('Leads');
    const data = sh.getDataRange().getValues();
    const clean = {};
    ['Name', 'Phone', 'Email', 'Source', 'Looking to', 'Timeline', 'Language', 'Status', 'Price range', 'Areas', 'Notes', 'Last contact']
      .forEach(function (k) { clean[k] = String(lead[k] || '').replace(/^[=+\-@]+/, '').slice(0, 3000); });
    clean['Email'] = clean['Email'].toLowerCase().trim();
    if (!clean['Name'] && !clean['Phone'] && !clean['Email']) throw new Error('Add a name, phone or email.');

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
      Object.keys(clean).forEach(function (k) { if (clean[k] || k === 'Notes' || k === 'Last contact') row[L[k]] = clean[k]; });
    } else {
      row = newRow_({ name: clean['Name'], phone: '', email: clean['Email'], source: clean['Source'] || 'Other',
        looking: clean['Looking to'], timeline: clean['Timeline'], language: clean['Language'], status: clean['Status'] || 'New',
        price: clean['Price range'], areas: clean['Areas'], notes: clean['Notes'] });
      row[L['Last contact']] = clean['Last contact'];
    }
    row[L['Phone']] = clean['Phone'] ? "'" + clean['Phone'] : '';
    row[L['Updated']] = new Date();
    if (rowIdx > -1) sh.getRange(rowIdx + 1, 1, 1, LEAD_HEADERS.length).setValues([row.slice(0, LEAD_HEADERS.length)]);
    else sh.appendRow(row);
    return { ok: true, id: row[L['ID']] };
  } finally { lock.releaseLock(); }
}

function apiSync() { return syncSources(); }

// ---------- Helpers ----------
function digits_(v) { const d = String(v || '').replace(/\D/g, ''); return d.length >= 10 ? d.slice(-10) : ''; }
function money_(v) { const n = Number(String(v).replace(/[^0-9.]/g, '')); return n ? '$' + Math.round(n).toLocaleString('en-US') : String(v); }

// ---------- The page ----------
const PAGE_HTML = `<!DOCTYPE html><html><head><base target="_top"><meta charset="utf-8">
<style>
:root{--navy:#13203b;--copper:#b98b5c;--ivory:#faf7f2;--line:#e6e0d6;--ink:#1a2237;--muted:#6b7385}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;background:var(--ivory);color:var(--ink);font-size:16px}
header{background:var(--navy);color:#fff;padding:14px 16px;position:sticky;top:0;z-index:5}
.top{display:flex;align-items:center;gap:10px}.mono{width:34px;height:34px;border:1.5px solid var(--copper);color:var(--copper);display:grid;place-items:center;font-family:Georgia,serif;font-size:15px;border-radius:50%}
h1{font-size:18px;margin:0;font-weight:600;flex:1}h1 small{display:block;font-size:12px;color:#c9cfdb;font-weight:400}
.btn{border:0;border-radius:8px;padding:10px 14px;font-size:15px;font-weight:600;cursor:pointer}
.add{background:var(--copper);color:#fff}.ghost{background:transparent;color:#fff;border:1px solid #3a4866}
input,select,textarea{width:100%;font-size:16px;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink);font-family:inherit}
.search{margin-top:12px;border:0}
.chips{display:flex;gap:8px;overflow-x:auto;padding:10px 16px;background:#fff;border-bottom:1px solid var(--line);position:sticky;top:112px;z-index:4}
.chip{white-space:nowrap;border:1px solid var(--line);background:#fff;border-radius:20px;padding:6px 12px;font-size:14px;color:var(--ink);cursor:pointer}
.chip.on{background:var(--navy);color:#fff;border-color:var(--navy)}
.count{padding:10px 16px 0;color:var(--muted);font-size:14px}
.list{padding:8px 12px 90px}.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0;cursor:pointer}
.row1{display:flex;justify-content:space-between;gap:8px;align-items:baseline}.nm{font-weight:600;font-size:17px}.dt{color:var(--muted);font-size:13px;white-space:nowrap}
.meta{color:var(--muted);font-size:14px;margin-top:3px}.tags{margin-top:7px;display:flex;flex-wrap:wrap;gap:6px}
.tag{font-size:12px;padding:3px 8px;border-radius:12px;background:#f1e7dc;color:#7a5532}.st{background:#e8ecf4;color:var(--navy)}.st.New{background:var(--copper);color:#fff}
.sheet{position:fixed;inset:0;background:rgba(19,32,59,.45);display:none;z-index:10}.sheet.open{display:block}
.panel{position:absolute;left:0;right:0;bottom:0;top:28px;background:var(--ivory);border-radius:14px 14px 0 0;overflow:auto;padding:16px 16px 40px;max-width:640px;margin:0 auto}
.phead{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}.phead h2{margin:0;font-size:20px}
.x{background:none;border:0;font-size:28px;color:var(--muted);cursor:pointer;line-height:1}
.actions{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:6px 0 14px}.actions a{text-align:center;text-decoration:none;background:var(--navy);color:#fff;padding:11px 0;border-radius:8px;font-weight:600;font-size:15px}
.actions a.off{opacity:.35;pointer-events:none}
label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.save{background:var(--copper);color:#fff;width:100%;margin-top:16px;padding:13px}
.foot{color:var(--muted);font-size:13px;margin-top:10px}.empty{text-align:center;color:var(--muted);padding:40px 10px}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--navy);color:#fff;padding:10px 16px;border-radius:8px;font-size:14px;display:none;z-index:20}
</style></head><body>
<header><div class="top"><div class="mono">MD</div><h1>My Leads<small>605homesearch.com CRM</small></h1>
<button class="btn ghost" id="sync" title="Pull in new website leads now">↻</button><button class="btn add" id="addBtn">+ Add</button></div>
<input class="search" id="q" placeholder="Search name, phone, email, notes…" autocomplete="off"></header>
<div class="chips" id="chips"></div><div class="count" id="count">Loading…</div><div class="list" id="list"></div>
<div class="sheet" id="sheet"><div class="panel">
<div class="phead"><h2 id="ptitle">Lead</h2><button class="x" id="close">×</button></div>
<div class="actions" id="actions"><a id="aCall">Call</a><a id="aText">Text</a><a id="aMail">Email</a></div>
<form id="f">
<label>Name</label><input name="Name">
<div class="two"><div><label>Phone</label><input name="Phone" type="tel"></div><div><label>Email</label><input name="Email" type="email"></div></div>
<div class="two"><div><label>Status</label><select name="Status" id="fStatus"></select></div><div><label>Source</label><input name="Source" id="fSource" list="srcList"><datalist id="srcList"></datalist></div></div>
<div class="two"><div><label>Looking to</label><select name="Looking to"><option></option><option>Buy</option><option>Sell</option><option>Buy and sell</option><option>Rent</option><option>Invest</option><option>Market updates</option><option>Buyer</option><option>Seller</option><option>Buyer &amp; Seller</option></select></div>
<div><label>Timeline</label><select name="Timeline"><option></option><option>0–3 months</option><option>3–6 months</option><option>6–12 months</option><option>12+ months</option><option>Just looking</option></select></div></div>
<div class="two"><div><label>Price range</label><input name="Price range"></div><div><label>Areas</label><input name="Areas"></div></div>
<div class="two"><div><label>Language</label><select name="Language"><option></option><option>English</option><option>Español</option></select></div><div><label>Last contact</label><input name="Last contact" type="date"></div></div>
<label>Notes</label><textarea name="Notes" rows="5"></textarea>
<button class="btn save" type="submit" id="saveBtn">Save</button><div class="foot" id="pfoot"></div></form>
</div></div><div class="toast" id="toast"></div>
<script>
/*START_Q*/
var S={leads:[],statuses:[],sources:[],filter:'All',cur:null};
function $(id){return document.getElementById(id)}
function esc(s){return String(s||'').replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function toast(m){var t=$('toast');t.textContent=m;t.style.display='block';clearTimeout(t._t);t._t=setTimeout(function(){t.style.display='none'},2500)}
function ago(iso){if(!iso)return'';var d=new Date(iso),n=(Date.now()-d)/864e5;if(n<1)return'Today';if(n<2)return'Yesterday';if(n<7)return Math.floor(n)+'d ago';return d.toLocaleDateString('en-US',{month:'short',day:'numeric'})}
function tags(l){return String(l.Source||'Other').split(',').map(function(t){return t.trim()}).filter(String)}
function load(){google.script.run.withSuccessHandler(function(r){S.leads=r.leads;S.statuses=r.statuses;S.sources=r.sources;
$('fStatus').innerHTML=r.statuses.map(function(s){return'<option>'+esc(s)+'</option>'}).join('');render()}).withFailureHandler(function(e){$('count').textContent='Couldn’t load: '+e.message}).apiLeads()}
function render(){var all={};S.leads.forEach(function(l){tags(l).forEach(function(t){all[t]=(all[t]||0)+1})});
var names=['All','New'].concat(Object.keys(all).sort());
$('chips').innerHTML=names.map(function(n){var c=n==='All'?S.leads.length:n==='New'?S.leads.filter(function(l){return l.Status==='New'}).length:all[n];
return'<button class="chip'+(S.filter===n?' on':'')+'" data-f="'+esc(n)+'">'+esc(n)+' · '+c+'</button>'}).join('');
var srcs={};S.sources.concat(Object.keys(all)).forEach(function(s){srcs[s]=1});$('srcList').innerHTML=Object.keys(srcs).map(function(s){return'<option value="'+esc(s)+'">'}).join('');
var q=$('q').value.trim().toLowerCase(),qd=q.replace(/\\D/g,'');
var rows=S.leads.filter(function(l){if(S.filter==='New'&&l.Status!=='New')return false;if(S.filter!=='All'&&S.filter!=='New'&&tags(l).indexOf(S.filter)<0)return false;
if(!q)return true;var hay=[l.Name,l.Email,l.Notes,l.Areas,l.Source,l.Status].join(' ').toLowerCase();return hay.indexOf(q)>-1||(qd.length>=3&&String(l.Phone).replace(/\\D/g,'').indexOf(qd)>-1)});
$('count').textContent=rows.length+' lead'+(rows.length===1?'':'s');
$('list').innerHTML=rows.length?rows.map(function(l){var m=[l['Looking to'],l.Timeline,l.Phone||l.Email].filter(String).join(' · ');
return'<div class="card" data-id="'+esc(l.ID)+'"><div class="row1"><span class="nm">'+esc(l.Name||'(no name)')+'</span><span class="dt">'+ago(l.Added)+'</span></div>'+
(m?'<div class="meta">'+esc(m)+'</div>':'')+'<div class="tags"><span class="tag st '+esc((l.Status||'New').replace(/\\s/g,''))+'">'+esc(l.Status||'New')+'</span>'+
tags(l).map(function(t){return'<span class="tag">'+esc(t)+'</span>'}).join('')+(l.Language==='Español'?'<span class="tag">ES</span>':'')+'</div></div>'}).join(''):'<div class="empty">No leads here yet.</div>'}
function open(l){S.cur=l||null;var f=$('f');f.reset();$('ptitle').textContent=l?(l.Name||'Lead'):'Add a lead';
if(l){Object.keys(l).forEach(function(k){var el=f.elements[k];if(!el)return;var v=k==='Last contact'&&l[k]?String(l[k]).slice(0,10):l[k];if(el.tagName==='SELECT'&&v&&![].some.call(el.options,function(o){return o.value===v})){var o=document.createElement('option');o.textContent=v;el.appendChild(o)}el.value=v})}
else{f.elements['Status'].value='New';f.elements['Source'].value=''}
var ph=String(l&&l.Phone||'').replace(/[^0-9+]/g,''),em=l&&l.Email||'';
$('actions').style.display=l?'grid':'none';
$('aCall').href=ph?'tel:'+ph:'#';$('aCall').className=ph?'':'off';$('aText').href=ph?'sms:'+ph:'#';$('aText').className=ph?'':'off';
$('aMail').href=em?'mailto:'+em:'#';$('aMail').className=em?'':'off';
$('pfoot').textContent=l?'Added '+(l.Added?new Date(l.Added).toLocaleDateString('en-US'):'')+' · ID '+l.ID:'Pick or type where this lead came from (Realtor.com, Open house…)';
$('sheet').classList.add('open')}
function close(){$('sheet').classList.remove('open')}
$('chips').onclick=function(e){var b=e.target.closest('.chip');if(b){S.filter=b.getAttribute('data-f');render()}};
$('list').onclick=function(e){var c=e.target.closest('.card');if(c){var id=c.getAttribute('data-id');open(S.leads.filter(function(l){return l.ID===id})[0])}};
$('q').oninput=render;$('addBtn').onclick=function(){open(null)};$('close').onclick=close;
$('sheet').onclick=function(e){if(e.target.id==='sheet')close()};
['aCall','aText','aMail'].forEach(function(id){$(id).addEventListener('click',function(){var f=$('f');f.elements['Last contact'].value=new Date().toISOString().slice(0,10);
if(f.elements['Status'].value==='New')f.elements['Status'].value='Contacted';toast('Tap Save after to log this contact')})});
$('f').onsubmit=function(e){e.preventDefault();var f=e.target,o={};Array.prototype.forEach.call(f.elements,function(el){if(el.name)o[el.name]=el.value});
if(S.cur)o.ID=S.cur.ID;$('saveBtn').disabled=true;$('saveBtn').textContent='Saving…';
google.script.run.withSuccessHandler(function(){$('saveBtn').disabled=false;$('saveBtn').textContent='Save';close();toast('Saved');load()})
.withFailureHandler(function(err){$('saveBtn').disabled=false;$('saveBtn').textContent='Save';toast(err.message)}).apiSave(o)};
function startQ(){if(typeof START_Q==='undefined'||!START_Q)return load();$('q').value=START_Q;$('count').textContent='Finding this lead…';
google.script.run.withSuccessHandler(function(){google.script.run.withSuccessHandler(function(r){S.leads=r.leads;S.statuses=r.statuses;S.sources=r.sources;
$('fStatus').innerHTML=r.statuses.map(function(s){return'<option>'+esc(s)+'</option>'}).join('');render();
var c=document.querySelectorAll('.card');if(c.length===1)c[0].click()}).apiLeads()}).withFailureHandler(function(){load()}).apiSync()}
$('sync').onclick=function(){toast('Checking for new leads…');google.script.run.withSuccessHandler(function(r){toast(r.added+' new, '+r.merged+' updated');load()}).withFailureHandler(function(e){toast(e.message)}).apiSync()};
startQ();
</script></body></html>`;

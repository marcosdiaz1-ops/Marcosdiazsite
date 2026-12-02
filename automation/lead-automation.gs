/**
 * 605homesearch.com – Lead automation (Google Apps Script)
 *
 * What it does, for every website form submission:
 *   1. Saves the lead as a new row in the "605homesearch.com – Website Leads" sheet.
 *   2. Sends Marcos an instant "NEW LEAD" alert email (and, optionally, a text message).
 *   3. Sends the lead an automatic reply from Marcos's Gmail, in English or Spanish.
 * Plus: every Monday morning, emails Marcos a summary of last week's leads.
 * Plus (daily, 10 AM, currently OFF – see AUTO_EMAILS_ON): automatic follow-up emails and the monthly market email.
 *   Website leads are followed up by the "Daily lead nurture emails" scheduled task instead.
 *   - Buyer and seller leads get 5 short follow-up emails over 60 days (days 2, 7, 14, 30, 60).
 *     They stop as soon as you change the lead's Status to "Appointment set", "Client" or "Not a fit",
 *     or if the lead clicks unsubscribe. Leads that finish the series move to the monthly market email.
 *   - Market update sign-ups get the monthly Sioux Falls market email as soon as the new report is on the site.
 *   - Every email has an unsubscribe link and your office address (required by the CAN-SPAM Act).
 *
 * Setup (one time):
 *   - Open the Leads sheet → Extensions → Apps Script → paste this whole file → Save.
 *   - Run the "setup" function once and approve the permissions.
 *   - Deploy → New deployment → type "Web app" → Execute as: Me → Who has access: Anyone → Deploy.
 *   - Copy the Web app URL and send it to Claude to connect it to the website form.
 *
 * Updating this script later: paste the new version → Save → run "setup" again →
 * Deploy → Manage deployments → pencil (Edit) → Version: "New version" → Deploy. (This keeps the same web app link.)
 */

// ---------- Settings ----------
const OWNER_EMAIL = 'marcosdiaz1@kw.com';
const OWNER_NAME = 'Marcos Diaz';
const PHONE = '605-838-9140';
const SITE = 'https://605homesearch.com';
// Optional: text-message alerts. Put your carrier's email-to-text address here,
// e.g. '6058389140@vtext.com' (Verizon), '6058389140@tmomail.net' (T-Mobile),
// '6058389140@txt.att.net' (AT&T). Leave '' to skip.
const SMS_EMAIL = '';
// Instant phone alerts through the free ntfy app (ntfy.sh). Subscribe to this topic in the app.
// Keep the name private: anyone who knows it could read the alerts.
const NTFY_TOPIC = 'md605-leads-1edb47408730';
const MAX_AUTOREPLIES_PER_DAY = 25; // safety limit against spam abuse
// Public web app link (used for the unsubscribe link in every follow-up and market email)
const WEB_APP_URL = 'https://script.google.com/macros/s/AKfycbw5PdoEEaGDAquTmKqO_1SkhtTaJG3G0584Xy4VIqG74FsaaH-tnxYpeIdrqTcCjZ0w/exec';
const OFFICE_ADDRESS = 'Keller Williams Realty Sioux Falls, 6300 S Connie Ave, Sioux Falls, SD 57108';
const BOOK_CALL = 'https://calendar.app.google/rymyVUbd555Y3xSDA';
// OFF on purpose (Nov 28, 2026): website leads are already followed up by Marcos's "Daily lead nurture emails"
// scheduled task (personal emails + the Lead Nurture Tracker sheet). Turning this on would email leads twice.
const AUTO_EMAILS_ON = false;
const FOLLOW_UP_DAYS = [2, 7, 14, 30, 60];   // days after sign-up for follow-up emails 1–5
const MAX_NURTURE_EMAILS_PER_DAY = 80;       // stays well under Gmail's daily sending limit
const STOP_STATUSES = ['Appointment set', 'Client', 'Not a fit'];

const HEADERS = ['Date', 'Name', 'Phone', 'Email', 'Looking to', 'Timeline', 'Language', 'Status', 'Notes', 'Track', 'Follow-ups sent', 'Unsubscribed', 'Last market email'];
// Column positions (0-based) for the automatic follow-up columns
const COL = { date: 0, name: 1, email: 3, looking: 4, language: 6, status: 7, track: 9, sent: 10, unsub: 11, market: 12 };
const STATUSES = ['New', 'Contacted', 'Appointment set', 'Client', 'Not a fit'];

// ---------- Web endpoint (called by the website form) ----------
function doPost(e) {
  const p = (e && e.parameter) || {};
  // Spam trap: real visitors never fill this hidden field
  if (p.botcheck) return out_({ ok: true });

  const lead = {
    name: clean_(p['Name'], 100),
    phone: clean_(p['Phone'], 40),
    email: clean_(p['email'], 120).toLowerCase(),
    looking: clean_(p['Looking to'], 60),
    timeline: clean_(p['Timeline'], 60),
    language: /espa/i.test(p['Language'] || '') ? 'Español' : 'English',
    message: clean_(p['message'], 600),
    page: clean_(p['Page'], 80),
    estimate: clean_(p['Instant estimate'], 120),
  };
  // A name plus a phone or an email is enough (the "ask a question" box on listings allows either one)
  if (!lead.name || (!lead.phone && !validEmail_(lead.email))) return out_({ ok: false, error: 'missing fields' });

  const lock = LockService.getScriptLock();
  lock.tryLock(10000);
  try {
    const sheet = sheet_();
    sheet.appendRow([new Date(), lead.name, lead.phone ? "'" + lead.phone : '', lead.email, lead.looking, lead.timeline, lead.language, 'New', lead.message, trackFor_(lead.looking, lead.timeline), 0, '', '']);
  } finally {
    lock.releaseLock();
  }

  try { pushLead_(lead); } catch (err) { console.error('phone alert failed', err); }
  try { alertOwner_(lead); } catch (err) { console.error('alert failed', err); }
  try { if (validEmail_(lead.email) && underDailyLimit_()) autoReply_(lead); } catch (err) { console.error('autoreply failed', err); }

  return out_({ ok: true });
}

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (!p.unsub) return out_({ ok: true, service: '605homesearch lead automation' });
  const email = String(p.unsub).toLowerCase();
  let es = false, found = false;
  if (p.t && p.t === token_(email)) {
    const sh = sheet_(), rows = sh.getDataRange().getValues();
    for (let i = 1; i < rows.length; i++) {
      if (String(rows[i][COL.email]).toLowerCase() === email) {
        sh.getRange(i + 1, COL.unsub + 1).setValue(new Date());
        es = rows[i][COL.language] === 'Español'; found = true;
      }
    }
  }
  const msg = !found ? 'This link is no longer active. Call or text ' + PHONE + ' if you need help.' :
    es ? 'Listo. Ya no recibirá estos correos. Si cambia de opinión, llámeme o envíeme un texto al ' + PHONE + '.'
       : 'Done. You won’t get any more of these emails. If you change your mind, call or text me at ' + PHONE + '.';
  return HtmlService.createHtmlOutput('<div style="font-family:Arial,sans-serif;max-width:520px;margin:60px auto;padding:0 20px;color:#1a2237;font-size:17px;line-height:1.6"><h2 style="color:#13203b">Marcos Diaz · 605homesearch.com</h2><p>' + msg + '</p></div>')
    .setTitle('Email preferences');
}

// ---------- Alerts and replies ----------
// Instant push to Marcos's phone (ntfy app): tap it to open this lead in the CRM (605homesearch.com/crm),
// with Call / Text / Email buttons. Falls back to the plain email-to-ntfy alert if the web request isn't allowed yet.
function pushLead_(lead) {
  if (!NTFY_TOPIC) return;
  const title = 'New lead: ' + lead.name + (lead.language === 'Español' ? ' (Español)' : '');
  const body = [lead.looking || 'Website inquiry', lead.timeline, lead.phone ? 'Phone: ' + lead.phone : '', lead.email ? 'Email: ' + lead.email : '', lead.message].filter(String).join('\n');
  const tel = (lead.phone || '').replace(/[^0-9+]/g, '');
  const actions = [];
  if (tel) actions.push({ action: 'view', label: 'Call', url: 'tel:' + tel, clear: false });
  if (tel) actions.push({ action: 'view', label: 'Text', url: 'sms:' + tel, clear: false });
  if (lead.email) actions.push({ action: 'view', label: 'Email', url: 'mailto:' + lead.email, clear: false });
  try {
    UrlFetchApp.fetch('https://ntfy.sh', {
      method: 'post', contentType: 'application/json', muteHttpExceptions: true,
      payload: JSON.stringify({
        topic: NTFY_TOPIC, priority: 5, tags: ['house'], title: title, message: body,
        click: SITE + '/crm/?q=' + encodeURIComponent(lead.email || tel), actions: actions.slice(0, 3),
      }),
    });
  } catch (err) {
    GmailApp.sendEmail('ntfy-' + NTFY_TOPIC + '@ntfy.sh', title, body);
  }
}

// Run this once from the editor (pick "testPhoneAlert" → Run) to send yourself a sample alert.
// Tap it on your phone: it should open your CRM.
function testPhoneAlert() {
  pushLead_({ name: 'Test Lead', phone: '', email: 'test@example.com', looking: 'Buy', timeline: '0–3 months', language: 'English', message: 'Sample alert – tap to open your CRM' });
}

function alertOwner_(lead) {
  const first = lead.name.split(' ')[0];
  const subject = '🔔 NEW LEAD: ' + lead.name + ' – ' + (lead.looking || 'Website inquiry') + (lead.timeline ? ' (' + lead.timeline + ')' : '');
  const telDigits = lead.phone.replace(/[^0-9+]/g, '');
  const html =
    '<div style="font-family:Arial,sans-serif;font-size:15px;color:#1a2237">' +
    '<h2 style="margin:0 0 12px;color:#13203b">New website lead' + (lead.language === 'Español' ? ' 🇲🇽 (Español)' : '') + '</h2>' +
    row_('Name', lead.name) +
    row_('Phone', '<a href="tel:' + telDigits + '">' + esc_(lead.phone) + '</a>', true) +
    row_('Email', '<a href="mailto:' + esc_(lead.email) + '">' + esc_(lead.email) + '</a>', true) +
    row_('Looking to', lead.looking) +
    row_('Timeline', lead.timeline) +
    row_('Language', lead.language) +
    (lead.message ? row_('Message', lead.message) : '') +
    '<p style="margin-top:18px"><a href="tel:' + telDigits + '" style="background:#b98b5c;color:#fff;padding:10px 18px;text-decoration:none">Call ' + esc_(first) + '</a>' +
    ' &nbsp; <a href="sms:' + telDigits + '" style="background:#13203b;color:#fff;padding:10px 18px;text-decoration:none">Text ' + esc_(first) + '</a></p>' +
    '<p style="color:#8a8579;font-size:12px">An automatic reply was sent to the lead. Saved to your Website Leads sheet: ' + SpreadsheetApp.getActive().getUrl() + '</p></div>';
  GmailApp.sendEmail(OWNER_EMAIL, subject, subject + '\nPhone: ' + lead.phone + '\nEmail: ' + lead.email, { htmlBody: html, name: '605homesearch Leads' });
  if (SMS_EMAIL) {
    GmailApp.sendEmail(SMS_EMAIL, '', 'NEW LEAD: ' + lead.name + ' ' + lead.phone + ' – ' + (lead.looking || '') + ' ' + (lead.timeline || ''));
  }
}

// Run once from the editor to send a test alert to your phone
function testPhoneAlert() {
  pushLead_({ name: 'Test Lead', phone: '605-838-9140', email: 'marcosdiaz1@kw.com', looking: 'Buy a home', timeline: 'Test alert from your website', language: 'English', message: '' });
}

function autoReply_(lead) {
  const first = lead.name.split(' ')[0];
  const es = lead.language === 'Español';
  if (trackFor_(lead.looking, lead.timeline) === 'market') return marketWelcome_(lead, first, es);
  if (/^open house/i.test(lead.looking)) return openHouseThanks_(lead, first, es);
  if (/\/lp\/(home-value|valor-de-casa)\//.test(lead.page || '')) return homeValueReply_(lead, first, es);
  if (/\/lp\/(first-home|primera-casa)\//.test(lead.page || '')) return firstHomeReply_(lead, first, es);
  const subject = es ? 'Gracias por contactarme, ' + first + ' – Marcos Diaz' : 'Thanks for reaching out, ' + first + ' – Marcos Diaz';
  const lines = es ? [
    'Hola ' + first + ',',
    'Gracias por contactarme a través de mi sitio web. Recibí su información y me comunicaré con usted personalmente muy pronto, por lo general el mismo día.',
    'Si necesita hablar conmigo antes, llámeme o envíeme un mensaje de texto al ' + PHONE + '.',
    'Mientras tanto, puede ver todas las casas en venta en Sioux Falls aquí: ' + SITE + '/es/',
    'Saludos,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL,
  ] : [
    'Hi ' + first + ',',
    'Thanks for reaching out through my website. I received your information and will reach out to you personally very soon, usually the same day.',
    'If you need me sooner, call or text me at ' + PHONE + '.',
    'In the meantime, you can browse homes for sale in Sioux Falls here: ' + SITE,
    'Talk soon,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL + '<br>Se habla español',
  ];
  const html = '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#1a2237">' +
    lines.map(function (l) { return '<p>' + l + '</p>'; }).join('') + '</div>';
  const text = lines.join('\n\n').replace(/<br>/g, '\n');
  GmailApp.sendEmail(lead.email, subject, text, { htmlBody: html, name: OWNER_NAME, replyTo: OWNER_EMAIL });
}

// Ad landing page /lp/home-value/: email the address + instant estimate right away, full report to follow
function homeValueReply_(lead, first, es) {
  const m = String(lead.message || '').match(/Address:\s*([^\n]+)/);
  const address = m ? m[1].trim() : '';
  const est = String(lead.estimate || '');
  const range = /^\$/.test(est) ? est.replace(/\s*\(.*$/, '').trim() : '';
  const n = (est.match(/from (\d+) similar/) || [])[1];
  const subject = es ? 'Su reporte del valor de su casa' + (address ? ': ' + address : '')
                     : 'Your home value report' + (address ? ' for ' + address : '');
  const lines = es ? [
    'Hola ' + first + ',',
    'Gracias por pedir el valor de su casa' + (address ? ' en <b>' + address + '</b>' : '') + '.',
    range ? 'Su cálculo rápido: <b style="font-size:18px;color:#13213c">' + range + '</b>' + (n ? '<br><span style="color:#666">Basado en ' + n + ' casas parecidas en venta cerca de usted.</span>' : '') : '',
    range ? 'Es solo un punto de partida, no un avalúo. Ahora preparo su reporte completo con ventas reales y recientes cerca de usted, y le contacto personalmente muy pronto.'
          : 'Ahora preparo su reporte completo con ventas reales y recientes cerca de usted, y le contacto personalmente muy pronto.',
    'Mientras tanto, aquí está mi guía gratis para vendedores: <a href="' + SITE + '/guides/files/Marcos-Diaz-Guia-para-Vendedores.pdf">Guía para Vendedores</a>',
    '¿Preguntas? Llámeme o mándeme un texto al ' + PHONE + '.',
    'Saludos,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL,
  ] : [
    'Hi ' + first + ',',
    'Thanks for requesting your home value' + (address ? ' for <b>' + address + '</b>' : '') + '.',
    range ? 'Your instant estimate: <b style="font-size:18px;color:#13213c">' + range + '</b>' + (n ? '<br><span style="color:#666">Based on ' + n + ' similar homes for sale near you.</span>' : '') : '',
    range ? 'This is a quick starting point, not an appraisal. I\'m putting together your full report from real recent sales near you, and I\'ll reach out personally shortly.'
          : 'I\'m putting together your full report from real recent sales near you, and I\'ll reach out personally shortly.',
    'In the meantime, here\'s my free Seller Guide: <a href="' + SITE + '/guides/files/Marcos-Diaz-Sellers-Guide.pdf">Seller Guide (PDF)</a>',
    'Questions? Call or text me at ' + PHONE + '.',
    'Talk soon,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL + '<br>Se habla español',
  ];
  sendSimple_(lead, subject, lines.filter(function (l) { return l; }), es);
}

// Ad landing page /lp/first-home/: email the Buyer Guide + down payment help right away
function firstHomeReply_(lead, first, es) {
  const subject = es ? 'Su plan gratis para su primera casa, ' + first : 'Your free first-home plan, ' + first;
  const lines = es ? [
    'Hola ' + first + ',',
    'Gracias por su interés en comprar su primera casa. Aquí tiene dos cosas para empezar:',
    '<b>1. Mi guía gratis para compradores:</b> todos los pasos, de principio a fin. <a href="' + SITE + '/guides/files/Marcos-Diaz-Guia-para-Compradores.pdf">Guía para Compradores</a>',
    '<b>2. Ayuda con el pago inicial:</b> vea si califica para Give Me Five y otros programas. <a href="' + SITE + '/es/califica-give-me-five/">Vea si califica</a>',
    'Le contacto personalmente muy pronto para una llamada corta de 15 minutos. Si prefiere escoger la hora, <a href="' + BOOK_CALL + '">reserve aquí</a>.',
    '¿Preguntas? Llámeme o mándeme un texto al ' + PHONE + '.',
    'Saludos,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL,
  ] : [
    'Hi ' + first + ',',
    'Thanks for your interest in buying your first home. Here are two things to get you started:',
    '<b>1. My free Buyer Guide:</b> every step from first meeting to keys. <a href="' + SITE + '/guides/files/Marcos-Diaz-Buyers-Guide.pdf">Buyer Guide (PDF)</a>',
    '<b>2. Down payment help:</b> see if you may qualify for Give Me Five and other programs. <a href="' + SITE + '/give-me-five/">Check if you qualify</a>',
    'I\'ll reach out personally shortly to set up a quick 15-minute call. If you\'d rather pick a time, <a href="' + BOOK_CALL + '">book it here</a>.',
    'Questions? Call or text me at ' + PHONE + '.',
    'Talk soon,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL + '<br>Se habla español',
  ];
  sendSimple_(lead, subject, lines, es);
}

function sendSimple_(lead, subject, lines, es) {
  const foot = '<p style="font-size:12px;color:#888">' + OFFICE_ADDRESS + '. ' + (es ? 'Cada oficina es de propiedad y operación independiente.' : 'Each office is independently owned and operated.') + '</p>';
  const html = '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#1a2237">' +
    lines.map(function (l) { return '<p>' + l + '</p>'; }).join('') + foot + '</div>';
  const text = lines.join('\n\n').replace(/<br>/g, '\n').replace(/<a href="([^"]+)">([^<]+)<\/a>/g, '$2: $1').replace(/<[^>]+>/g, '');
  GmailApp.sendEmail(lead.email, subject, text, { htmlBody: html, name: OWNER_NAME, replyTo: OWNER_EMAIL });
}

// Open house sign-in (605homesearch.com/open-house/): a short thank-you instead of the website reply
function openHouseThanks_(lead, first, es) {
  const where = String(lead.looking).replace(/^open house:\s*/i, '').replace(/\s+–\s+also selling$/i, '');
  const subject = es ? 'Gracias por visitar ' + where + ', ' + first : 'Thanks for stopping by ' + where + ', ' + first;
  const lines = es ? [
    'Hola ' + first + ',',
    'Gracias por visitar la casa abierta en ' + where + '. Fue un gusto conocerle.',
    'Si tiene preguntas sobre esta casa o quiere ver otras, llámeme o envíeme un mensaje de texto al ' + PHONE + '.',
    'Puede ver todas las casas en venta aquí: ' + SITE + '/es/buscar-casas/',
    'Saludos,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL,
  ] : [
    'Hi ' + first + ',',
    'Thanks for stopping by the open house at ' + where + '. It was great to meet you.',
    'If you have any questions about this home, or want to see others, call or text me at ' + PHONE + '.',
    'You can browse every home for sale here: ' + SITE + '/search/',
    'Talk soon,',
    'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · ' + OWNER_EMAIL + '<br>Se habla español',
  ];
  const html = '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#1a2237">' +
    lines.map(function (l) { return '<p>' + l + '</p>'; }).join('') + '</div>';
  GmailApp.sendEmail(lead.email, subject, lines.join('\n\n').replace(/<br>/g, '\n'), { htmlBody: html, name: OWNER_NAME, replyTo: OWNER_EMAIL });
}

// ---------- Weekly summary (Mondays) ----------
function weeklySummary() {
  const sheet = sheet_();
  const values = sheet.getDataRange().getValues().slice(1);
  const since = new Date(Date.now() - 7 * 24 * 3600 * 1000);
  const recent = values.filter(function (r) { return r[0] instanceof Date && r[0] >= since; });
  const open = values.filter(function (r) { return String(r[7]) === 'New'; });
  const tz = Session.getScriptTimeZone();
  const fmt = function (d) { return Utilities.formatDate(d, tz, 'EEE MMM d'); };
  const rowHtml = function (r) {
    return '<tr><td>' + fmt(r[0]) + '</td><td>' + esc_(r[1]) + '</td><td>' + esc_(String(r[2])) + '</td><td>' + esc_(r[4]) + '</td><td>' + esc_(r[5]) + '</td><td>' + esc_(r[6]) + '</td><td><b>' + esc_(r[7]) + '</b></td></tr>';
  };
  const table = function (rows) {
    if (!rows.length) return '<p style="color:#8a8579">None.</p>';
    return '<table cellpadding="6" style="border-collapse:collapse;font-size:13px"><tr style="background:#13203b;color:#fff"><th>Date</th><th>Name</th><th>Phone</th><th>Looking to</th><th>Timeline</th><th>Language</th><th>Status</th></tr>' + rows.map(rowHtml).join('') + '</table>';
  };
  const html = '<div style="font-family:Arial,sans-serif;color:#1a2237">' +
    '<h2>Website leads: last 7 days (' + recent.length + ')</h2>' + table(recent) +
    '<h3 style="margin-top:28px">Still marked "New" – follow up (' + open.length + ')</h3>' + table(open) +
    '<p style="color:#8a8579;font-size:12px">Update the Status column in your sheet as you follow up: ' + SpreadsheetApp.getActive().getUrl() + '</p></div>';
  GmailApp.sendEmail(OWNER_EMAIL, 'Weekly website leads: ' + recent.length + ' new, ' + open.length + ' to follow up', 'See HTML version.', { htmlBody: html, name: '605homesearch Leads' });
}

// ---------- One-time setup ----------
function setup() {
  const sheet = sheet_();
  sheet.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold').setBackground('#13203b').setFontColor('#ffffff');
  sheet.setFrozenRows(1);
  sheet.getRange('A2:A').setNumberFormat('mmm d, yyyy h:mm am/pm');
  const rule = SpreadsheetApp.newDataValidation().requireValueInList(STATUSES, true).build();
  sheet.getRange('H2:H').setDataValidation(rule);
  sheet.setColumnWidths(1, HEADERS.length, 150);
  sheet.setColumnWidth(9, 280);
  sheet.setColumnWidths(10, 4, 120);
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'weeklySummary' || t.getHandlerFunction() === 'dailyNurture') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('weeklySummary').timeBased().onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(8).create();
  if (AUTO_EMAILS_ON) ScriptApp.newTrigger('dailyNurture').timeBased().everyDays(1).atHour(10).create();
  const props = PropertiesService.getScriptProperties();
  if (!props.getProperty('UNSUB_SECRET')) props.setProperty('UNSUB_SECRET', Utilities.getUuid() + Utilities.getUuid());
  // Follow-ups only go to leads that come in from now on (older leads are not emailed out of the blue)
  if (!props.getProperty('NURTURE_START')) props.setProperty('NURTURE_START', String(Date.now()));
  // Fill in the new columns for leads already in the sheet
  const data = sheet.getDataRange().getValues();
  for (let i = 1; i < data.length; i++) {
    if (!data[i][COL.track]) sheet.getRange(i + 1, COL.track + 1).setValue(trackFor_(data[i][COL.looking], data[i][5]));
    if (data[i][COL.sent] === '' || data[i][COL.sent] === undefined) sheet.getRange(i + 1, COL.sent + 1).setValue(0);
  }
  // Asks for the "connect to an external service" permission now (used to read the market report)
  try { UrlFetchApp.fetch(SITE + '/automation/market-update/months.json', { muteHttpExceptions: true }); } catch (err) {}
  return 'Setup complete';
}

// ---------- Automatic follow-up emails + monthly market email (runs daily at 10 AM) ----------
// Which series a lead gets, from what they asked for on the website
function trackFor_(looking, timeline) {
  const l = String(looking || '').toLowerCase(), t = String(timeline || '').toLowerCase();
  if (/market update|newsletter/.test(l + ' ' + t)) return 'market';
  if (/sell|home value|seller/.test(l)) return 'seller';   // includes "Buy and sell" and seller guide downloads
  return 'buyer';
}

function dailyNurture() {
  if (!AUTO_EMAILS_ON) return;
  const props = PropertiesService.getScriptProperties();
  const start = Number(props.getProperty('NURTURE_START') || Date.now());
  let budget = Math.min(MAX_NURTURE_EMAILS_PER_DAY, Math.max(0, MailApp.getRemainingDailyQuota() - 15));
  const sh = sheet_(), rows = sh.getDataRange().getValues();
  const done = {}; // one email per address per day

  // 1) Follow-up series for buyer and seller leads
  for (let i = 1; i < rows.length && budget > 0; i++) {
    const r = rows[i], email = String(r[COL.email] || '').toLowerCase();
    if (!(r[COL.date] instanceof Date) || r[COL.date].getTime() < start) continue;
    if (!validEmail_(email) || r[COL.unsub] || done[email]) continue;
    if (STOP_STATUSES.indexOf(String(r[COL.status])) > -1) continue;
    const track = r[COL.track] || trackFor_(r[COL.looking], r[5]);
    if (track !== 'buyer' && track !== 'seller') continue;
    const sent = Number(r[COL.sent] || 0);
    if (sent >= FOLLOW_UP_DAYS.length) continue;
    const days = (Date.now() - r[COL.date].getTime()) / 86400000;
    if (days < FOLLOW_UP_DAYS[sent]) continue;
    try {
      sendFollowUp_(email, String(r[COL.name] || '').split(' ')[0], r[COL.language] === 'Español', track, sent);
      sh.getRange(i + 1, COL.sent + 1).setValue(sent + 1);
      done[email] = true; budget--;
    } catch (err) { console.error('follow-up failed for row ' + (i + 1), err); }
  }

  // 2) Monthly market email, as soon as the new month's report is on the website
  let month = '';
  try {
    const months = JSON.parse(UrlFetchApp.fetch(SITE + '/automation/market-update/months.json').getContentText());
    month = months[months.length - 1][0];
  } catch (err) { console.error('could not read market months', err); }
  if (!month) return;
  // The first time this runs, start with next month's report (new sign-ups already got the current one in their welcome email)
  if (!props.getProperty('MARKET_BASELINE')) { props.setProperty('MARKET_BASELINE', month); return; }
  if (month <= props.getProperty('MARKET_BASELINE')) return;
  const report = { en: marketReport_(false), es: marketReport_(true) };
  if (!report.en) return;
  for (let i = 1; i < rows.length && budget > 0; i++) {
    const r = rows[i], email = String(r[COL.email] || '').toLowerCase();
    if (!validEmail_(email) || r[COL.unsub] || done[email] || String(r[COL.market]) === month) continue;
    if (String(r[COL.status]) === 'Not a fit') continue;
    const track = r[COL.track] || trackFor_(r[COL.looking], r[5]);
    const finished = Number(r[COL.sent] || 0) >= FOLLOW_UP_DAYS.length;
    if (track !== 'market' && !finished) continue;
    try {
      const es = r[COL.language] === 'Español';
      sendMarketEmail_(email, String(r[COL.name] || '').split(' ')[0], es, (es && report.es) ? report.es : report.en, es && !!report.es);
      // mark every row with this address so nobody gets it twice
      for (let j = 1; j < rows.length; j++) if (String(rows[j][COL.email]).toLowerCase() === email) sh.getRange(j + 1, COL.market + 1).setValue(month);
      done[email] = true; budget--;
    } catch (err) { console.error('market email failed for row ' + (i + 1), err); }
  }
}

// Read the headline numbers from the live market page
function marketReport_(es) {
  try {
    const url = SITE + (es ? '/es/mercado/' : '/market/');
    const html = UrlFetchApp.fetch(url).getContentText();
    const lead = (html.match(/<p class="lead">([\s\S]*?)<\/p>/) || [])[1] || '';
    const dl = (html.match(/<dl class="mstats">([\s\S]*?)<\/dl>/) || [])[1] || '';
    const stats = [];
    const re = /<dt>([\s\S]*?)<\/dt>\s*<dd>([\s\S]*?)<\/dd>(?:\s*<dd class="chg[^"]*">([\s\S]*?)<\/dd>)?/g;
    let m;
    while ((m = re.exec(dl)) && stats.length < 4) stats.push({ value: strip_(m[1]), label: strip_(m[2]), change: strip_(m[3] || '') });
    if (!stats.length) return null;
    return { url: url, lead: strip_(lead), stats: stats };
  } catch (err) { console.error('market page read failed', err); return null; }
}

function sendMarketEmail_(email, first, es, rep, spanishPage) {
  const subject = es ? 'El mercado de Sioux Falls este mes' : 'Your Sioux Falls market update';
  const rows = rep.stats.map(function (s) {
    return '<tr><td style="padding:10px 14px;border-bottom:1px solid #e2d8ca;font-size:22px;color:#13203b;font-family:Georgia,serif">' + esc_(s.value) + '</td>' +
      '<td style="padding:10px 14px;border-bottom:1px solid #e2d8ca;font-size:14px;color:#1a2237">' + esc_(s.label) + (s.change ? '<br><span style="color:#6b665b;font-size:12px">' + esc_(s.change) + '</span>' : '') + '</td></tr>';
  }).join('');
  const intro = es
    ? ['Hola ' + esc_(first) + ',', 'Aquí está el reporte más reciente del mercado de casas en Sioux Falls. ' + (spanishPage ? esc_(rep.lead) : '')]
    : ['Hi ' + esc_(first) + ',', 'Here’s the latest look at the Sioux Falls housing market. ' + esc_(rep.lead)];
  const outro = es
    ? '¿Quiere saber qué significa esto para usted o cuánto vale su casa hoy? Responda a este correo o llámeme al ' + PHONE + '.'
    : 'Want to know what this means for you, or what your home is worth today? Just reply to this email or call me at ' + PHONE + '.';
  const body = '<p>' + intro[0] + '</p><p>' + intro[1] + '</p>' +
    '<table cellspacing="0" style="border-collapse:collapse;margin:14px 0;width:100%;max-width:480px">' + rows + '</table>' +
    '<p>' + button_(rep.url, es ? 'Ver el reporte completo' : 'See the full report') + '</p><p>' + outro + '</p>';
  sendNurture_(email, subject, body, es);
}

function marketWelcome_(lead, first, es) {
  const url = SITE + (es ? '/es/mercado/' : '/market/');
  const body = es
    ? '<p>Hola ' + esc_(first) + ',</p><p>¡Gracias por suscribirse! Cada mes le mando un correo corto con lo que pasa en el mercado de casas de Sioux Falls: precios, casas vendidas y qué significa para compradores y vendedores.</p><p>Mientras tanto, aquí está el reporte de este mes:</p><p>' + button_(url, 'Ver el reporte del mercado') + '</p><p>Si tiene preguntas, llámeme o envíeme un texto al ' + PHONE + '.</p>'
    : '<p>Hi ' + esc_(first) + ',</p><p>Thanks for signing up! Once a month I’ll send you a short email on what’s happening in the Sioux Falls housing market: prices, homes sold, and what it means for buyers and sellers.</p><p>In the meantime, here’s this month’s report:</p><p>' + button_(url, 'See the market report') + '</p><p>Questions anytime? Call or text me at ' + PHONE + '.</p>';
  sendNurture_(lead.email, es ? 'Bienvenido: el mercado de Sioux Falls cada mes' : 'You’re in: the Sioux Falls market, monthly', body, es);
}

// ---------- The follow-up emails (short, personal, one idea each) ----------
function sendFollowUp_(email, first, es, track, n) {
  const L = function (enPath, esPath) { return SITE + (es ? esPath : enPath); };
  const hi = es ? 'Hola ' + esc_(first) + ',' : 'Hi ' + esc_(first) + ',';
  const E = {
    buyer: [
      { s: ['Quick question about your home search', 'Una pregunta sobre su búsqueda de casa'],
        en: '<p>What does your perfect home look like? Reply with the areas you like, your price range and how many bedrooms you need, and I’ll send you homes that fit before they’re gone.</p><p>You can also save a search and get new listings by email:</p><p>' + button_(L('/search/', '/es/buscar-casas/'), 'Search homes') + '</p>',
        es: '<p>¿Cómo es la casa ideal para usted? Respóndame con las zonas que le gustan, su presupuesto y cuántas recámaras necesita, y le mando casas que le queden antes de que se vendan.</p><p>También puede guardar una búsqueda y recibir casas nuevas por correo:</p><p>' + button_(L('/search/', '/es/buscar-casas/'), 'Buscar casas') + '</p>' },
      { s: ['You may need less down than you think', 'Puede necesitar menos de lo que cree para el pago inicial'],
        en: '<p>A lot of buyers wait years longer than they need to. Between low-down-payment loans, VA loans and South Dakota programs like Give Me Five, many people can buy sooner than they think.</p><p>' + button_(L('/down-payment-assistance/', '/es/ayuda-pago-inicial/'), 'See down payment help') + '</p><p>And when you buy with me after filling out my form, I put $500 toward your home inspection. Some conditions apply.</p>',
        es: '<p>Muchas personas esperan años sin necesidad. Con préstamos de pago inicial bajo, préstamos VA y programas de Dakota del Sur como Give Me Five, muchos pueden comprar antes de lo que creen.</p><p>' + button_(L('/down-payment-assistance/', '/es/ayuda-pago-inicial/'), 'Ver la ayuda para el pago inicial') + '</p><p>Y si compra su casa conmigo después de llenar mi formulario, le doy $500 para su inspección de casa. Aplican algunas condiciones.</p>' },
      { s: ['Your step-by-step plan to buy', 'Su plan paso a paso para comprar'],
        en: '<p>Buying a home is a lot easier with a plan. My free Buyer’s Guide walks you through every step, from pre-approval to the day you get the keys.</p><p>' + button_(L('/guides/', '/es/guias/'), 'Get the free Buyer’s Guide') + '</p><p>Want to talk it through? Grab a 15-minute call: <a href="' + BOOK_CALL + '">book a time</a>.</p>',
        es: '<p>Comprar casa es mucho más fácil con un plan. Mi Guía para Compradores gratis le explica cada paso, desde la preaprobación hasta el día que recibe las llaves.</p><p>' + button_(L('/guides/', '/es/guias/'), 'Recibir la guía gratis') + '</p><p>¿Quiere hablarlo? Agende una llamada de 15 minutos: <a href="' + BOOK_CALL + '">escoger un horario</a>.</p>' },
      { s: ['What’s happening in the Sioux Falls market', 'Qué está pasando en el mercado de Sioux Falls'],
        en: '<p>Prices, how fast homes are selling and how many are for sale all change what a smart offer looks like. Here’s the latest report for Sioux Falls:</p><p>' + button_(L('/market/', '/es/mercado/'), 'See the market report') + '</p><p>If you’d like, I can send you a short list of homes that fit what you want. Just reply to this email.</p>',
        es: '<p>Los precios, qué tan rápido se venden las casas y cuántas hay en venta cambian cómo debe ser una buena oferta. Aquí está el reporte más reciente de Sioux Falls:</p><p>' + button_(L('/market/', '/es/mercado/'), 'Ver el reporte del mercado') + '</p><p>Si quiere, le mando una lista corta de casas que le queden. Solo responda a este correo.</p>' },
      { s: ['Still thinking about buying?', '¿Todavía piensa en comprar?'],
        en: '<p>Just checking in. Are you still thinking about buying a home? Whether it’s next month or next year, I’m happy to help you get ready, with no pressure.</p><p>' + button_(BOOK_CALL, 'Book a 15-minute call') + '</p><p>From here on I’ll just send you a short Sioux Falls market update once a month.</p>',
        es: '<p>Solo quería saludarle. ¿Todavía piensa en comprar casa? Sea el próximo mes o el próximo año, con gusto le ayudo a prepararse, sin presión.</p><p>' + button_(BOOK_CALL, 'Agendar una llamada de 15 minutos') + '</p><p>De aquí en adelante solo le mandaré un reporte corto del mercado de Sioux Falls una vez al mes.</p>' },
    ],
    seller: [
      { s: ['About your home’s value', 'Sobre el valor de su casa'],
        en: '<p>Online estimates can be off by a lot, because they can’t see your updates, your layout or your street. The most accurate number comes from a quick walk-through and recent sales right near you.</p><p>If you’d like a free, no-pressure walk-through, just reply to this email or <a href="' + BOOK_CALL + '">book a time</a>.</p>',
        es: '<p>Los cálculos en internet pueden fallar mucho, porque no ven sus mejoras, su distribución ni su calle. El número más exacto sale de una visita rápida y de ventas recientes cerca de usted.</p><p>Si quiere una visita gratis y sin compromiso, responda a este correo o <a href="' + BOOK_CALL + '">escoja un horario</a>.</p>' },
      { s: ['How much would you walk away with?', '¿Cuánto le quedaría al vender?'],
        en: '<p>The sale price is only part of the story. What matters is what you walk away with after your payoff and closing costs. My free calculator gives you a quick estimate:</p><p>' + button_(L('/calculators/seller-net-sheet/', '/es/calculadoras/hoja-neta-vendedor/'), 'Estimate my net proceeds') + '</p>',
        es: '<p>El precio de venta es solo una parte. Lo importante es cuánto le queda después de pagar su hipoteca y los costos de cierre. Mi calculadora gratis le da un estimado rápido:</p><p>' + button_(L('/calculators/seller-net-sheet/', '/es/calculadoras/hoja-neta-vendedor/'), 'Calcular cuánto me queda') + '</p>' },
      { s: ['3 things that help a home sell for more', 'Tres cosas que ayudan a vender su casa mejor'],
        en: '<p>Three things make the biggest difference: a price based on real nearby sales, a clean and bright home in the photos, and getting it in front of as many buyers as possible in the first week.</p><p>My free Seller’s Guide covers how to do each one:</p><p>' + button_(L('/guides/', '/es/guias/'), 'Get the free Seller’s Guide') + '</p>',
        es: '<p>Tres cosas hacen la mayor diferencia: un precio basado en ventas reales cerca de usted, una casa limpia y con luz en las fotos, y que muchos compradores la vean en la primera semana.</p><p>Mi Guía para Vendedores gratis le explica cómo hacer cada una:</p><p>' + button_(L('/guides/', '/es/guias/'), 'Recibir la guía gratis') + '</p>' },
      { s: ['What’s happening in the Sioux Falls market', 'Qué está pasando en el mercado de Sioux Falls'],
        en: '<p>Timing matters when you sell. Here’s the latest on prices, homes sold and how long homes are taking to sell in Sioux Falls:</p><p>' + button_(L('/market/', '/es/mercado/'), 'See the market report') + '</p><p>Want to know what it means for your home? Just reply.</p>',
        es: '<p>El momento importa cuando vende. Aquí está lo más reciente sobre precios, casas vendidas y cuánto tardan en venderse en Sioux Falls:</p><p>' + button_(L('/market/', '/es/mercado/'), 'Ver el reporte del mercado') + '</p><p>¿Quiere saber qué significa para su casa? Solo responda.</p>' },
      { s: ['Still thinking about selling?', '¿Todavía piensa en vender?'],
        en: '<p>Just checking in. Are you still thinking about selling? Whether it’s soon or down the road, I’m happy to put together a plan for you, with no pressure.</p><p>' + button_(BOOK_CALL, 'Book a 15-minute call') + '</p><p>From here on I’ll just send you a short Sioux Falls market update once a month.</p>',
        es: '<p>Solo quería saludarle. ¿Todavía piensa en vender? Sea pronto o más adelante, con gusto le preparo un plan, sin presión.</p><p>' + button_(BOOK_CALL, 'Agendar una llamada de 15 minutos') + '</p><p>De aquí en adelante solo le mandaré un reporte corto del mercado de Sioux Falls una vez al mes.</p>' },
    ],
  };
  const e = E[track][n];
  sendNurture_(email, e.s[es ? 1 : 0], '<p>' + hi + '</p>' + (es ? e.es : e.en), es);
}

// Wraps every follow-up/market email with Marcos's signature, the unsubscribe link and the office address
function sendNurture_(email, subject, bodyHtml, es) {
  const unsub = WEB_APP_URL + '?unsub=' + encodeURIComponent(email) + '&t=' + token_(email);
  const sig = 'Marcos Diaz<br>Broker Associate · REALTOR® · Keller Williams Realty Sioux Falls<br>' + PHONE + ' · <a href="' + SITE + '">605homesearch.com</a>' + (es ? '' : '<br>Se habla español');
  const foot = es
    ? 'Recibe este correo porque pidió información en 605homesearch.com. <a href="' + unsub + '" style="color:#6b665b">Cancelar suscripción</a>.<br>' + OFFICE_ADDRESS + '. Cada oficina es de propiedad y operación independiente.'
    : 'You’re getting this because you requested information on 605homesearch.com. <a href="' + unsub + '" style="color:#6b665b">Unsubscribe</a>.<br>' + OFFICE_ADDRESS + '. Each office is independently owned and operated.';
  const html = '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#1a2237;max-width:560px">' + bodyHtml +
    '<p>' + (es ? 'Saludos,' : 'Talk soon,') + '<br>' + sig + '</p>' +
    '<p style="margin-top:28px;font-size:11px;line-height:1.5;color:#6b665b;border-top:1px solid #e2d8ca;padding-top:12px">' + foot + '</p></div>';
  const text = strip_(html.replace(/<br>|<\/p>/g, '\n')) + '\n\n' + (es ? 'Cancelar suscripción: ' : 'Unsubscribe: ') + unsub;
  GmailApp.sendEmail(email, subject, text, { htmlBody: html, name: OWNER_NAME, replyTo: OWNER_EMAIL });
}

function button_(url, label) {
  return '<a href="' + url + '" style="display:inline-block;background:#9a6b3c;color:#ffffff;padding:11px 20px;border-radius:6px;text-decoration:none;font-weight:bold">' + label + '</a>';
}
function token_(email) {
  const secret = PropertiesService.getScriptProperties().getProperty('UNSUB_SECRET') || 'md605';
  const sig = Utilities.computeHmacSha256Signature(String(email).toLowerCase(), secret);
  return sig.slice(0, 12).map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}
function strip_(s) { return String(s || '').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&rsquo;/g, '’').replace(/[ \t]+/g, ' ').trim(); }

// Run from the editor to email yourself every follow-up (EN) so you can see them. Nothing goes to leads.
function previewFollowUps() {
  ['buyer', 'seller'].forEach(function (track) {
    for (let n = 0; n < FOLLOW_UP_DAYS.length; n++) sendFollowUp_(OWNER_EMAIL, 'Marcos', false, track, n);
  });
  const rep = marketReport_(false);
  if (rep) sendMarketEmail_(OWNER_EMAIL, 'Marcos', false, rep, false);
}

// ---------- Helpers ----------
function sheet_() { return SpreadsheetApp.getActive().getSheets()[0]; }
function clean_(v, max) { return String(v || '').replace(/[\r\n\t]+/g, ' ').trim().slice(0, max); }
function validEmail_(e) { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e); }
function esc_(s) { return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function row_(label, value, raw) { return '<p style="margin:4px 0"><b style="display:inline-block;width:100px;color:#b98b5c">' + label + '</b>' + (raw ? value : esc_(value || '—')) + '</p>'; }
function out_(obj) { return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON); }
function underDailyLimit_() {
  const props = PropertiesService.getScriptProperties();
  const key = 'replies_' + Utilities.formatDate(new Date(), 'UTC', 'yyyyMMdd');
  const n = Number(props.getProperty(key) || 0);
  if (n >= MAX_AUTOREPLIES_PER_DAY) return false;
  props.setProperty(key, String(n + 1));
  return true;
}

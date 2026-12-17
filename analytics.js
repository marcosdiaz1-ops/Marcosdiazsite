// Visitor tracking for 605homesearch.com: Google Analytics 4 + Meta (Facebook/Instagram) Pixel.
// Loaded on every page by site.js. Paste the two IDs below. If an ID is left empty, that tool stays off.
//
//   GA_ID:    Google Analytics → Admin → Data streams → your site → "Measurement ID" (looks like G-AB12CD34EF)
//   PIXEL_ID: Meta Events Manager → Data sources → your Pixel/dataset → "ID" (15–16 digits)
//
// Meta events are also sent server side through the Conversions API (see sendMeta below and tools/simplyrets-worker.js).
//
// Lead events sent to both tools:
//   generate_lead / Lead       → contact form, home value form, guide download, market update signup,
//                                listing alert signup, "ask about this home", ad landing pages
//   schedule_showing / Schedule → a showing booked through Calendly
//   contact_click / Contact    → someone taps to call, text or email Marcos
(function () {
  var GA_ID = 'G-P0MLBTYWCZ';
  var PIXEL_ID = '1122392776904091';

  if (window.__mdAnalytics) return;
  window.__mdAnalytics = true;

  // Marcos's own visits: open the site once with ?notrack=1 on each phone/computer/browser and that device stops
  // counting in Google Analytics, Cloudflare Web Analytics and the Meta Pixel. ?notrack=0 turns counting back on.
  try {
    var nt = (location.search.match(/[?&]notrack=([01])/) || [])[1];
    if (nt === '1') localStorage.setItem('mdNoTrack', '1');
    if (nt === '0') localStorage.removeItem('mdNoTrack');
    if (localStorage.getItem('mdNoTrack') === '1') {
      window.gtag = function () {}; window.mdTrack = function () {};
      if (nt === '1') setTimeout(function () { alert('This device will no longer be counted in your website visitor numbers.'); }, 300);
      return;
    }
  } catch (e) {}

  var META = { generate_lead: 'Lead', schedule_showing: 'Schedule', contact_click: 'Contact' };

  // Cloudflare Web Analytics (free, counts real visitors only, no cookies).
  // The site isn't proxied through Cloudflare, so the snippet is loaded here instead of auto-injected.
  var CF_BEACON = '292ccb20b8944c0ab03e9266bab65050';
  if (CF_BEACON && !/^\/(crm|es\/crm)\b/.test(location.pathname)) {
    var cf = document.createElement('script');
    cf.defer = true; cf.src = 'https://static.cloudflareinsights.com/beacon.min.js';
    cf.setAttribute('data-cf-beacon', JSON.stringify({ token: CF_BEACON }));
    document.head.appendChild(cf);
  }

  // Google Analytics
  window.dataLayer = window.dataLayer || [];
  function ga() { window.dataLayer.push(arguments); }
  if (GA_ID) {
    var s = document.createElement('script');
    s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA_ID;
    document.head.appendChild(s);
    ga('js', new Date());
    ga('config', GA_ID);
  }

  // Meta Pixel (standard snippet)
  if (PIXEL_ID) {
    !function (f, b, e, v, n, t, s) { if (f.fbq) return; n = f.fbq = function () { n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments); };
      if (!f._fbq) f._fbq = n; n.push = n; n.loaded = !0; n.version = '2.0'; n.queue = []; t = b.createElement(e); t.async = !0;
      t.src = v; s = b.getElementsByTagName(e)[0]; s.parentNode.insertBefore(t, s); }(window, document, 'script', 'https://connect.facebook.net/en_US/fbevents.js');
    window.fbq('init', PIXEL_ID);
    window.fbq('track', 'PageView');
  }

  // Meta Conversions API: each Meta event is also sent to Meta from the listings Worker (/capi) with the same
  // event ID, so Meta counts it once even when the Pixel is blocked. The contact details from the form just sent
  // go along and are hashed in the Worker before they reach Meta.
  var CAPI_URL = 'https://listings.605homesearch.com/capi';
  var contact = {};
  document.addEventListener('submit', function (e) {
    var f = e.target, get = function (sel) { var el = f.querySelector && f.querySelector(sel); return el ? String(el.value || '').trim() : ''; };
    var em = get('input[type="email"]'), ph = get('input[type="tel"]'), nm = get('[name="Name"],[name="name"],[name="First name"],[name="first_name"]');
    if (em || ph) contact = { em: em, ph: ph, name: nm };
  }, true);
  function cookie(n) { var m = document.cookie.match('(?:^|; )' + n + '=([^;]*)'); return m ? decodeURIComponent(m[1]) : ''; }
  function fbc() {
    var c = cookie('_fbc'); if (c) return c;
    var id = new URLSearchParams(location.search).get('fbclid');
    return id ? 'fb.1.' + Date.now() + '.' + id : '';
  }
  function sendMeta(eventName, contentName) {
    var id = eventName.toLowerCase() + '-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
    if (window.fbq) window.fbq('track', eventName, { content_name: contentName }, { eventID: id });
    if (!PIXEL_ID) return;
    var body = { event_name: eventName, event_id: id, content_name: contentName, url: location.href, fbp: cookie('_fbp'), fbc: fbc() };
    if (eventName === 'Lead' || eventName === 'Schedule') { body.em = contact.em; body.ph = contact.ph; body.name = contact.name; }
    try { fetch(CAPI_URL, { method: 'POST', body: JSON.stringify(body), keepalive: true, mode: 'cors', headers: { 'Content-Type': 'text/plain' } }).catch(function () {}); } catch (_) {}
  }

  // One gtag() for the whole site: sends to Google, and copies lead events to Meta
  var last = {};
  window.gtag = function () {
    var a = arguments;
    if (a[0] === 'event') {
      var key = a[1] + '|' + ((a[2] && a[2].method) || '');
      if (last[key] && Date.now() - last[key] < 3000) return; // ignore double fires
      last[key] = Date.now();
      if (META[a[1]]) sendMeta(META[a[1]], (a[2] && a[2].method) || a[1]);
    }
    if (GA_ID) ga.apply(null, a);
  };
  window.mdTrack = function (name, method) { window.gtag('event', name, { method: method || name }); };

  // Visitors sent by AI assistants (ChatGPT, Perplexity, Gemini, Claude, Copilot...): one "ai_referral" event per
  // visit in Google Analytics, with the assistant's name in "ai_source". See it in GA → Reports → Engagement → Events.
  try {
    var AI = [['chatgpt', /(^|\.)chatgpt\.com$|(^|\.)openai\.com$/], ['perplexity', /(^|\.)perplexity\.ai$/],
      ['gemini', /^gemini\.google\.com$|^bard\.google\.com$/], ['claude', /(^|\.)claude\.ai$/],
      ['copilot', /^copilot\.microsoft\.com$|(^|\.)copilot\.cloud\.microsoft$/], ['meta_ai', /(^|\.)meta\.ai$/],
      ['grok', /(^|\.)grok\.com$/], ['deepseek', /(^|\.)deepseek\.com$/], ['you', /(^|\.)you\.com$/]];
    var refHost = document.referrer ? new URL(document.referrer).hostname.toLowerCase() : '';
    var utm = (new URLSearchParams(location.search).get('utm_source') || '').toLowerCase().replace(/^www\./, '');
    var aiSrc = '';
    for (var i = 0; i < AI.length && !aiSrc; i++) {
      if ((refHost && AI[i][1].test(refHost)) || (utm && AI[i][1].test(utm))) aiSrc = AI[i][0];
    }
    if (aiSrc && !sessionStorage.getItem('mdAiRef')) {
      sessionStorage.setItem('mdAiRef', aiSrc);
      if (GA_ID) ga('event', 'ai_referral', { ai_source: aiSrc, landing_page: location.pathname });
    }
  } catch (e) {}

  // Main contact / home value forms (site.js wizard) — fires only after the lead is sent
  document.addEventListener('wizard:sent', function (e) {
    var f = e.target, kind = (f && f.dataset && f.dataset.kind) || 'contact';
    window.mdTrack('generate_lead', kind);
  }, true);

  // Showing booked in Calendly
  window.addEventListener('message', function (e) {
    if (/calendly\.com$/.test(String(e.origin).replace(/^https?:\/\//, '')) && e.data && e.data.event === 'calendly.event_scheduled') {
      window.mdTrack('schedule_showing', 'calendly');
    }
  });

  // Taps on call / text / email links
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="tel:"],a[href^="sms:"],a[href^="mailto:"]');
    if (a) window.mdTrack('contact_click', a.getAttribute('href').split(':')[0]);
  }, true);
})();

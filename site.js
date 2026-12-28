// Shared site behavior for 605homesearch.com (English + Spanish pages)
// Visitor tracking (Google Analytics + Meta Pixel): IDs live in /analytics.js
// Spam guard for lead forms: a signup is treated as a bot (not saved to the lead sheet, so no auto-emails go out)
// when the hidden "botcheck" box is ticked, the form is sent within 3 seconds of the page opening,
// or the email uses a throwaway inbox service. Real visitors still see the normal "you're signed up" message.
// Where a visitor came from (ad, group post, Google...), remembered for 30 days so a lead is
// still tagged when they click around the site, switch to Spanish, or come back later before
// filling out a form. A new tagged link (?utm_source=...) always replaces the old one.
var MD_SRC = (function () {
  // The search page tidies its address before this file runs, which drops ?utm_source=..., so read the address the page was opened with
  var opened = location.search;
  try { opened = new URL(performance.getEntriesByType('navigation')[0].name).search || opened; } catch (e) {}
  var KEY = 'mdSrc', q = new URLSearchParams(opened), now = Date.now(), saved = null;
  try { saved = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) {}
  if (saved && now - (saved.t || 0) > 30 * 864e5) saved = null;
  var src = (q.get('utm_source') || '').trim().slice(0, 20);
  if (src) {
    saved = { s: src, m: (q.get('utm_medium') || '').trim().slice(0, 20), c: (q.get('utm_campaign') || '').trim().slice(0, 40), p: location.pathname, t: now };
  } else if (!saved) {
    var ref = '';
    try { ref = document.referrer ? new URL(document.referrer).hostname.replace(/^www\./, '').toLowerCase() : ''; } catch (e) {}
    // Facebook and Instagram apps often hide the referring site, but add fbclid to the link
    if (!ref && q.get('fbclid')) ref = 'facebook.com';
    if (ref && ref !== location.hostname.replace(/^www\./, '')) {
      saved = { s: /facebook\.com$/.test(ref) ? 'facebook' : /instagram\.com$/.test(ref) ? 'instagram' : ref.slice(0, 30), m: 'referral', c: '', p: location.pathname, t: now };
    }
  }
  if (saved) { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {} }
  return saved || {};
})();
// Short label for the lead alert: "FB ad", "FB group", "Facebook (no tag)", "google.com"...
function mdSrcLabel(S) {
  if (!S || !S.s) return '';
  var fb = /^(fb|facebook|ig|instagram|meta)$/i.test(S.s);
  if (fb && S.m === 'group') return 'FB group';
  if (fb && S.m === 'referral') return (/^ig|insta/i.test(S.s) ? 'Instagram' : 'Facebook') + ' (no tag)';
  if (fb) return 'FB ad';
  return S.s;
}
// Same label for the sign-ups that keep it in their message or "source" box (listing alerts, chat, listing questions,
// guides, market update). No tag and no referring site = "Direct or unknown". Commas are dropped: the CRM splits tags on them.
function mdSrcText() {
  var l = mdSrcLabel(MD_SRC) || 'Direct or unknown';
  return (l + (MD_SRC.c ? ' (' + MD_SRC.c + ')' : '')).replace(/,/g, ' ');
}
var LEAD_T0 = Date.now();
var THROWAWAY = /@(mailchuwee\.com|mailinator\.|guerrillamail\.|sharklasers\.com|grr\.la|yopmail\.|10minutemail\.|temp-?mail\.|tempmail\.|tempr\.email|dispostable\.com|trashmail\.|getnada\.com|maildrop\.cc|mohmal\.com|emailondeck\.com|fakeinbox\.com|throwawaymail\.com|mailnesia\.com|burnermail\.io|spamgourmet\.com|mintemail\.com|mailpoof\.com|emailfake\.com|tmpmail\.|moakt\.)/i;
function looksLikeSpam(form, fd) {
  if (fd.get('botcheck')) return true;
  if (Date.now() - LEAD_T0 < 3000) return true;
  return THROWAWAY.test(String(fd.get('email') || '').trim());
}
// Accessibility: "Skip to main content" link for keyboard and screen-reader users (EN + ES)
(function () {
  function add() {
    var main = document.querySelector('main');
    if (!main || document.querySelector('.skip-link')) return;
    if (!main.id) main.id = 'main';
    if (!main.hasAttribute('tabindex')) main.setAttribute('tabindex', '-1');
    var a = document.createElement('a');
    a.className = 'skip-link';
    a.href = '#' + main.id;
    a.textContent = document.documentElement.lang === 'es' ? 'Saltar al contenido principal' : 'Skip to main content';
    document.body.insertBefore(a, document.body.firstChild);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add();
})();
(function () {
  if (window.__mdAnalytics || document.querySelector('script[src^="/analytics.js"]')) return;
  var s = document.createElement('script'); s.src = '/analytics.js?v=5'; s.async = true; document.head.appendChild(s);
})();
(function () {
  const ES = (document.documentElement.lang || 'en').toLowerCase().startsWith('es');
  const T = ES ? {
    step: (n, t) => 'Paso <b>' + n + '</b> de ' + t,
    sent: 'Enviado',
    sending: 'Enviando…',
    retry: 'Intentar de nuevo',
    need: label => 'Por favor agregue su ' + label + '.',
    fail: 'Lo sentimos, su mensaje no se envió. Inténtelo de nuevo o llame/envíe un texto al <a href="tel:+16058389140">605-838-9140</a>.',
    timeout: 'tiempo agotado',
    showReview: n => 'Mostrar reseña ' + n
  } : {
    step: (n, t) => 'Step <b>' + n + '</b> of ' + t,
    sent: 'Sent',
    sending: 'Sending…',
    retry: 'Try Again',
    need: label => 'Please add your ' + label + '.',
    fail: 'Sorry, your message didn\'t go through. Please try again, or call/text <a href="tel:+16058389140">605-838-9140</a>.',
    timeout: 'timed out',
    showReview: n => 'Show review ' + n
  };

  // Footer year
  document.querySelectorAll('.year').forEach(el => { el.textContent = new Date().getFullYear(); });

  // Header: solid after scrolling (always solid on pages without a photo hero)
  const header = document.getElementById('header');
  if (header) {
    const solid = document.body.classList.contains('subpage');
    const onScroll = () => header.classList.toggle('scrolled', solid || window.scrollY > 40);
    onScroll(); window.addEventListener('scroll', onScroll, { passive: true });
    const btn = header.querySelector('.menu-btn'), links = header.querySelector('.links');
    if (btn && links) {
      btn.addEventListener('click', () => {
        const open = links.classList.toggle('open');
        header.classList.toggle('menu-open', open);
        btn.setAttribute('aria-expanded', open);
      });
      links.querySelectorAll('a').forEach(a => a.addEventListener('click', () => { links.classList.remove('open'); header.classList.remove('menu-open'); }));
    }
  }

  // Lead form: one question per step, Continue after selecting, send in background
  (function () {
    const form = document.getElementById('leadForm');
    if (!form) return;
    const steps = [...form.querySelectorAll('fieldset.step')];
    const sent = form.querySelector('.sent');
    const bar = form.querySelector('.progress span');
    const count = form.querySelector('.step-count');
    let i = 0;
    const show = n => {
      form.classList.toggle('going-back', n < i);
      steps.forEach((s, k) => s.classList.toggle('active', k === n));
      bar.style.width = ((n + 1) / steps.length * 100) + '%';
      count.innerHTML = T.step(n + 1, steps.length);
      i = n;
      form.dispatchEvent(new CustomEvent('wizard:step', { detail: { step: steps[n] } }));
      // which step people reach on each form (shows where they quit), e.g. form_step / method: ad-new-listings step 3
      if (window.gtag && n > 0) gtag('event', 'form_step', { method: (form.dataset.kind || location.pathname) + ' step ' + (n + 1), form_kind: form.dataset.kind || location.pathname, step: n + 1 });
      if (n === steps.length - 1) setTimeout(() => form.querySelector('[name="Name"]').focus({ preventScroll: true }), 450);
    };
    steps.forEach((step, k) => {
      const next = step.querySelector('.next');
      if (!next) return;
      if (step.classList.contains('info')) next.disabled = false;
      const texts = [...step.querySelectorAll('input[type=text]')];
      const ready = () => step.classList.contains('info') || step.querySelector('input:checked') || (texts.length && texts.every(t => t.value.trim().length > 3));
      step.querySelectorAll('input[type=radio]').forEach(r => r.addEventListener('change', () => { next.disabled = false; }));
      texts.forEach(t => {
        t.addEventListener('input', () => { next.disabled = !ready(); });
        t.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (ready()) show(k + 1); } });
      });
      next.addEventListener('click', () => { if (ready()) show(k + 1); });
    });
    form.querySelectorAll('.back').forEach(b => b.addEventListener('click', () => show(i - 1)));
    form.addEventListener('submit', async e => {
      e.preventDefault();
      const last = steps[steps.length - 1];
      const err = last.querySelector('.error');
      for (const el of last.querySelectorAll('[required]')) {
        if (!el.checkValidity()) { err.textContent = T.need(el.closest('label').firstChild.textContent.trim().toLowerCase()); el.focus(); return; }
      }
      err.textContent = '';
      const btn = last.querySelector('button[type=submit]');
      btn.disabled = true; btn.textContent = T.sending;
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 15000);
      const fd = new FormData(form);
      fd.set('Language', ES ? 'Español' : 'English');
      if (form.dataset.kind === 'home-value') fd.set('Looking to', 'Home value: ' + (fd.get('Address') || '').trim());
      // Tag leads that came from an ad link (?utm_source=facebook etc.) so Marcos knows which ad worked
      // (uses where they first came from this visit, even if they clicked to another page first)
      if (MD_SRC.s) {
        fd.set('Source', MD_SRC.s);
        fd.set('Looking to', mdSrcLabel(MD_SRC) + ' · ' + fd.get('Looking to'));
        if (MD_SRC.c) fd.set('Campaign', MD_SRC.c);
        if (MD_SRC.p && MD_SRC.p !== location.pathname) fd.set('First page', MD_SRC.p);
      }
      form.dispatchEvent(new CustomEvent('wizard:submit', { detail: { fd } }));
      // Lead tracker + instant alert + auto-reply (Google Apps Script), sent alongside the email
      const sheetUrl = form.dataset.sheet;
      if (sheetUrl && !looksLikeSpam(form, fd)) {
        fetch(sheetUrl, { method: 'POST', mode: 'no-cors', body: new URLSearchParams(fd), keepalive: true }).catch(() => {});
      }
      try {
        const res = await fetch(form.action, {
          method: 'POST', headers: { 'Accept': 'application/json' }, body: fd, signal: ctrl.signal
        });
        clearTimeout(timer);
        const data = await res.json().catch(() => ({}));
        if (!res.ok || data.success !== true) throw new Error(data.message || 'send failed');
        const first = form.querySelector('[name="Name"]').value.trim().split(' ')[0];
        sent.querySelector('.sent-name').textContent = first ? ', ' + first : '';
        form.dispatchEvent(new CustomEvent('wizard:sent'));
        steps.forEach(s => s.classList.remove('active'));
        bar.style.width = '100%'; count.textContent = T.sent;
        sent.classList.add('active');
      } catch (e2) {
        clearTimeout(timer);
        btn.disabled = false; btn.textContent = T.retry;
        const why = e2 && e2.name === 'AbortError' ? T.timeout : (e2 && e2.message ? e2.message : 'unknown');
        console.warn('Lead form error:', why);
        err.innerHTML = T.fail + '<br><small class="why">(' + String(why).replace(/</g, '') + ')</small>';
      }
    });
    show(0);
  })();

  // Ad landing pages for new listings: also sign the person up for listing alerts,
  // so they get an email right away with homes that match their area and price,
  // then new matches every morning (same system as the search page's alerts).
  (function () {
    const form = document.getElementById('leadForm');
    if (!form || !/^(ad-new-listings|ad-casas-nuevas)$/.test(form.dataset.kind || '')) return;
    const ALERTS_URL = 'https://script.google.com/macros/s/AKfycbxklqP-b5JNN1e2hsuwLXQvC0P6_4ZmJBORJLDojLWMwqWiUx5JFn0oiKDVXvu4c-6-/exec';
    const PRICES = {
      'Under $250k': ['', '250000'],
      'Under $300k': ['', '300000'],
      '$300k–$400k': ['300000', '400000'],
      '$400k–$500k': ['400000', '500000'],
      '$250k–$350k': ['250000', '350000'],
      '$350k–$500k': ['350000', '500000'],
      '$500k+': ['500000', ''],
    };
    form.addEventListener('wizard:submit', (e) => {
      try {
        const fd = e.detail.fd;
        const email = (fd.get('email') || '').trim();
        if (!email) return;
        const uuid = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : '';
        const d = new URLSearchParams();
        if (uuid) d.set('id', uuid);
        d.set('name', (fd.get('Name') || '').trim());
        d.set('email', email);
        d.set('phone', (fd.get('Phone') || '').trim());
        const area = fd.get('Area') || '';
        if (area && area !== 'Anywhere nearby') d.set('q', area);
        const p = PRICES[fd.get('Price range')] || ['', ''];
        if (p[0]) d.set('minprice', p[0]);
        if (p[1]) d.set('maxprice', p[1]);
        d.set('freq', 'Daily');
        d.set('lang', document.documentElement.lang === 'es' ? 'es' : 'en');
        d.set('consent', 'yes');
        d.set('source', 'Ad page: ' + location.pathname + ' | Came from: ' + mdSrcText());
        fetch(ALERTS_URL, { method: 'POST', mode: 'no-cors', body: d, keepalive: true }).catch(() => {});
        if (uuid) { try { localStorage.setItem('mdAlertId', uuid); } catch (_) {} }
      } catch (_) { /* never block the lead form */ }
    });
  })();

  // Mobile: sticky Text / Call bar
  (function () {
    const bar = document.createElement('div');
    bar.className = 'mobile-cta';
    bar.innerHTML = '<a href="sms:+16058389140" class="m-text">' +
      '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M4 3h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/></svg>' +
      (ES ? 'Enviar texto' : 'Text Marcos') + '</a>' +
      '<a href="tel:+16058389140" class="m-call">' +
      '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1z"/></svg>' +
      (ES ? 'Llamar' : 'Call') + '</a>';
    document.body.appendChild(bar);
    document.body.classList.add('has-mobile-cta');
  })();

  // Reviews slider: one at a time, auto-advance
  (function () {
    const slider = document.querySelector('.review-slider');
    if (!slider) return;
    const slides = [...slider.querySelectorAll('.review')];
    const dotsBox = slider.querySelector('.dots');
    let i = 0, timer = null;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const dots = slides.map((_, k) => {
      const d = document.createElement('button');
      d.type = 'button'; d.className = 'dot'; d.setAttribute('aria-label', T.showReview(k + 1));
      d.addEventListener('click', () => { go(k); restart(); });
      dotsBox.appendChild(d); return d;
    });
    // Long reviews show the first few lines with a "Read more" link, so the box stays a good size
    const ES = document.documentElement.lang === 'es';
    slides.forEach(s => {
      const q = s.querySelector('blockquote'); if (!q) return;
      q.classList.add('clamp');
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'review-more'; b.hidden = true;
      b.textContent = ES ? 'Leer más' : 'Read more';
      b.addEventListener('click', () => {
        const open = q.classList.toggle('clamp');
        b.textContent = open ? (ES ? 'Leer más' : 'Read more') : (ES ? 'Leer menos' : 'Read less');
        b.setAttribute('aria-expanded', String(!open));
        if (!open) clearInterval(timer); else restart();
      });
      q.after(b);
    });
    function checkMore() {
      slides.forEach(s => {
        const q = s.querySelector('blockquote'), b = s.querySelector('.review-more'); if (!q || !b) return;
        if (!q.classList.contains('clamp')) return;
        b.hidden = q.scrollHeight <= q.clientHeight + 2;
      });
    }
    checkMore();
    window.addEventListener('resize', checkMore);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(checkMore);
    function go(n) {
      slides.forEach(s => {
        const q = s.querySelector('blockquote'), b = s.querySelector('.review-more');
        if (q && b && !q.classList.contains('clamp')) { q.classList.add('clamp'); b.textContent = ES ? 'Leer más' : 'Read more'; b.setAttribute('aria-expanded', 'false'); }
      });
      i = (n + slides.length) % slides.length;
      slides.forEach((s, k) => { s.classList.toggle('active', k === i); s.setAttribute('aria-hidden', k !== i); });
      dots.forEach((d, k) => d.classList.toggle('active', k === i));
    }
    function restart() { clearInterval(timer); if (!reduce) timer = setInterval(() => go(i + 1), 7000); }
    slider.querySelector('.prev').addEventListener('click', () => { go(i - 1); restart(); });
    slider.querySelector('.next').addEventListener('click', () => { go(i + 1); restart(); });
    slider.addEventListener('mouseenter', () => clearInterval(timer));
    slider.addEventListener('mouseleave', restart);
    let x0 = null;
    slider.addEventListener('touchstart', e => { x0 = e.touches[0].clientX; }, { passive: true });
    slider.addEventListener('touchend', e => {
      if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null;
      if (Math.abs(dx) > 40) { go(i + (dx < 0 ? 1 : -1)); restart(); }
    });
    go(0); restart();
  })();

  // Mortgage calculator
  (function () {
    const calc = document.getElementById('mortgageCalc');
    if (!calc) return;
    const $ = n => calc.querySelector('[name="' + n + '"]');
    const money = v => '$' + Math.round(v).toLocaleString(ES ? 'es-US' : 'en-US');
    const num = el => parseFloat(String(el.value).replace(/[^0-9.]/g, '')) || 0;
    const out = k => calc.querySelector('[data-out="' + k + '"]');
    function update() {
      const price = num($('price'));
      const downPct = Math.min(num($('down')), 100);
      const rate = num($('rate'));
      const years = num($('term')) || 30;
      const taxPct = num($('tax'));
      const ins = num($('insurance'));
      const hoa = num($('hoa'));
      const loan = Math.max(price * (1 - downPct / 100), 0);
      const n = years * 12, r = rate / 100 / 12;
      const pi = loan === 0 ? 0 : (r === 0 ? loan / n : loan * r / (1 - Math.pow(1 + r, -n)));
      const tax = price * taxPct / 100 / 12;
      const insM = ins / 12;
      const total = pi + tax + insM + hoa;
      out('total').textContent = money(total);
      out('pi').textContent = money(pi);
      out('tax').textContent = money(tax);
      out('ins').textContent = money(insM);
      out('hoa').textContent = money(hoa);
      out('loan').textContent = money(loan);
      out('downAmt').textContent = money(price * downPct / 100);
      const parts = [pi, tax, insM, hoa];
      const bars = calc.querySelectorAll('.calc-bar span');
      bars.forEach((b, k) => { b.style.width = (total ? parts[k] / total * 100 : 0) + '%'; });
    }
    calc.addEventListener('input', update);
    calc.addEventListener('change', update);
    // Opened from a home on the search (?price=289900#calculator): start at that price
    const qp = parseInt(new URLSearchParams(location.search).get('price') || '', 10);
    if (qp > 10000 && qp < 20000000) $('price').value = qp.toLocaleString(ES ? 'es-US' : 'en-US');
    // This week's average rate (updated weekly from Freddie Mac)
    let rateTouched = false;
    $('rate').addEventListener('input', () => { rateTouched = true; });
    fetch('/data/rate.json', { cache: 'no-cache' }).then(r => r.json()).then(d => { if (d && d.rate && !rateTouched) { $('rate').value = d.rate; update(); } }).catch(() => {});
    update();
  })();

  // Affordability calculator
  (function () {
    const c = document.getElementById('affordCalc');
    if (!c) return;
    const $ = n => c.querySelector('[name="' + n + '"]');
    const num = el => parseFloat(String(el.value).replace(/[^0-9.]/g, '')) || 0;
    const money = v => '$' + Math.round(Math.max(v, 0)).toLocaleString(ES ? 'es-US' : 'en-US');
    const out = k => c.querySelector('[data-out="' + k + '"]');
    function update() {
      const income = num($('income')), debts = num($('debts')), down = num($('down'));
      const rate = num($('rate')), dti = num($('dti')) / 100, taxPct = num($('tax')) / 100, ins = num($('insurance'));
      const maxPay = income / 12 * dti - debts;          // max total monthly housing payment
      const r = rate / 100 / 12, n = 360;
      const k = r === 0 ? 1 / n : r / (1 - Math.pow(1 + r, -n)); // P&I per $1 of loan
      let price = 0, pmiRate = 0.005;
      for (let i = 0; i < 3; i++) {                        // PMI depends on down %, iterate
        const pmi = price > 0 && down / price >= 0.2 ? 0 : pmiRate;
        price = (maxPay - ins / 12 + down * (k + pmi / 12)) / (k + taxPct / 12 + pmi / 12);
        price = Math.max(price, 0);
      }
      const pmi = price > 0 && down / price >= 0.2 ? 0 : pmiRate;
      const loan = Math.max(price - down, 0);
      const pi = loan * k, tip = price * taxPct / 12 + ins / 12 + loan * pmi / 12;
      const ok = maxPay > ins / 12 && price > down;
      out('price').textContent = ok ? money(Math.floor(price / 1000) * 1000) : '$0';
      out('payment').textContent = ok ? money(pi + tip) : '$0';
      out('pi').textContent = ok ? money(pi) : '$0';
      out('tip').textContent = ok ? money(tip) : '$0';
      out('loan').textContent = ok ? money(loan) : '$0';
      out('downPct').textContent = ok && price ? (down / price * 100).toFixed(1) + '%' : '0%';
      out('warn').hidden = ok;
    }
    c.addEventListener('input', update); c.addEventListener('change', update); update();
  })();

  // Seller net sheet
  (function () {
    const c = document.getElementById('netSheet');
    if (!c) return;
    const $ = n => c.querySelector('[name="' + n + '"]');
    const num = el => parseFloat(String(el.value).replace(/[^0-9.]/g, '')) || 0;
    const money = v => (v < 0 ? '-$' : '$') + Math.abs(Math.round(v)).toLocaleString(ES ? 'es-US' : 'en-US');
    const out = k => c.querySelector('[data-out="' + k + '"]');
    function update() {
      const price = num($('price')), payoff = num($('payoff'));
      const comm = price * num($('commission')) / 100;
      const transfer = Math.ceil(price / 500) * 0.5;       // SDCL 43-4-21: 50 cents per $500 or fraction
      const other = num($('closing')) + num($('concessions')) + num($('repairs')) + num($('taxes'));
      const net = price - payoff - comm - transfer - other;
      out('net').textContent = money(net);
      out('price').textContent = money(price);
      out('payoff').textContent = '-' + money(payoff);
      out('commission').textContent = '-' + money(comm);
      out('transfer').textContent = '-' + money(transfer);
      out('other').textContent = '-' + money(other);
    }
    c.addEventListener('input', update); c.addEventListener('change', update); update();
  })();

  // ---------- Free guides: lead capture + download reveal ----------
  (() => {
    const form = document.getElementById('guideForm');
    if (!form) return;
    const ES = document.documentElement.lang === 'es';
    const err = form.querySelector('.error');
    const btn = form.querySelector('button[type=submit]');
    const only = new URLSearchParams(location.search).get('g');
    if (only && form.querySelector(`[name=guide][value="${only}"]`)) {
      form.querySelectorAll('[name=guide]').forEach(c => { c.checked = c.value === only; });
    }
    const NAMES = ES ? { buyer: 'Guía para Compradores', seller: 'Guía para Vendedores', moving: 'Mudarse a Sioux Falls' }
                     : { buyer: "Buyer's Guide", seller: "Seller's Guide", moving: 'Moving to Sioux Falls' };
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const picked = [...form.querySelectorAll('[name=guide]:checked')].map(c => c.value);
      if (!picked.length) { err.textContent = ES ? 'Escoja al menos una guía.' : 'Pick at least one guide.'; return; }
      for (const el of form.querySelectorAll('.guide-fields [required]')) {
        if (!el.checkValidity()) {
          err.textContent = ES ? 'Escriba su nombre y un correo válido.' : 'Please enter your name and a valid email.';
          el.focus(); return;
        }
      }
      err.textContent = '';
      btn.disabled = true; btn.textContent = ES ? 'Enviando…' : 'Sending…';
      const fd = new FormData(form);
      fd.delete('guide');
      const list = picked.map(k => NAMES[k]).join(', ');
      fd.set('Looking to', 'Guide: ' + list);
      fd.set('Timeline', 'Guide download');
      fd.set('Language', ES ? 'Español' : 'English');
      fd.set('message', 'Downloaded free guide(s): ' + list);
      fd.set('message', fd.get('message') + ' · Source: ' + mdSrcText());
      if (form.dataset.sheet && !looksLikeSpam(form, fd)) {
        fetch(form.dataset.sheet, { method: 'POST', mode: 'no-cors', body: new URLSearchParams(fd), keepalive: true }).catch(() => {});
      }
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 10000);
      try {
        await fetch(form.action, { method: 'POST', headers: { 'Accept': 'application/json' }, body: fd, signal: ctrl.signal });
      } catch (_) { /* still give them the guides */ }
      clearTimeout(timer);
      const first = (fd.get('Name') || '').trim().split(' ')[0];
      const done = form.querySelector('.guide-done');
      done.querySelector('.sent-name').textContent = first ? ', ' + first : '';
      form.querySelectorAll('.guide-dl').forEach(a => { a.hidden = !picked.includes(a.dataset.guide); });
      form.querySelector('.guides-list').hidden = true;
      form.querySelector('.guide-form').hidden = true;
      form.querySelectorAll('.eyebrow').forEach(x => x.hidden = true);
      done.hidden = false;
      done.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (window.gtag) gtag('event', 'generate_lead', { method: 'guide' });
    });
  })();

  // ---------- Monthly market update signup ----------
  document.querySelectorAll('.news-form').forEach(form => {
    const ES = document.documentElement.lang === 'es';
    const msg = form.querySelector('.news-msg');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      for (const el of form.querySelectorAll('[required]')) {
        if (!el.checkValidity()) { msg.textContent = ES ? 'Escriba su nombre y un correo válido.' : 'Please enter your name and a valid email.'; el.focus(); return; }
      }
      const btn = form.querySelector('button'); btn.disabled = true;
      const btnText = btn.textContent; btn.textContent = ES ? 'Enviando…' : 'Signing you up…';
      const fd = new FormData(form);
      fd.set('Looking to', form.dataset.looking || 'Monthly market update email');
      fd.set('Timeline', form.dataset.timeline || 'Newsletter signup');
      fd.set('Language', ES ? 'Español' : 'English');
      fd.set('message', (form.dataset.looking || 'Signed up for the monthly Sioux Falls market update') + ' — from ' + location.pathname);
      fd.set('message', fd.get('message') + ' · Source: ' + mdSrcText());
      if (!looksLikeSpam(form, fd)) {
        if (form.dataset.sheet) fetch(form.dataset.sheet, { method: 'POST', mode: 'no-cors', body: new URLSearchParams(fd), keepalive: true }).catch(() => {});
        const ctrl = new AbortController(); const timer = setTimeout(() => ctrl.abort(), 10000);
        try { await fetch(form.action, { method: 'POST', headers: { 'Accept': 'application/json' }, body: fd, signal: ctrl.signal }); } catch (_) {}
        clearTimeout(timer);
      }
      const first = (fd.get('Name') || '').trim().split(' ')[0];
      form.classList.add('done');
      btn.textContent = btnText;
      // Big, clear confirmation so people know it worked
      const title = form.dataset.done ? form.dataset.done.replace('{name}', first ? ', ' + first : '') : (ES ? `¡Listo${first ? ', ' + first : ''}!` : `You're signed up${first ? ', ' + first : ''}!`);
      const sub = form.dataset.done ? '' : (ES ? 'Recibirá el próximo reporte del mercado de Sioux Falls en su correo. Si no lo ve, revise su carpeta de spam.' : "Watch your inbox for the next Sioux Falls market update. If you don't see it, check your spam folder.");
      msg.innerHTML = '<span class="news-check" aria-hidden="true">✓</span><span><strong></strong>' + (sub ? '<span class="news-sub"></span>' : '') + '</span>';
      msg.querySelector('strong').textContent = title;
      if (sub) msg.querySelector('.news-sub').textContent = sub;
      msg.setAttribute('tabindex', '-1'); msg.focus({ preventScroll: true });
      if (window.gtag) gtag('event', 'generate_lead', { method: 'newsletter' });
    });
  });

  // ---------- Listing-alerts pop-up (popup.js): shows once per visitor; it skips the pages it shouldn't run on ----------
  (function () {
    var me = document.currentScript, v = me && me.src ? (me.src.split('?')[1] || '') : '';
    var s = document.createElement('script');
    s.src = '/popup.js' + (v ? '?' + v : ''); s.defer = true;
    document.body.appendChild(s);
  })();

  // ---------- Chat helper (chat.js): every page except the /lp/ ad landing pages ----------
  (function () {
    if (/^\/(es\/)?lp\//.test(location.pathname)) return;
    var me = document.currentScript, v = me && me.src ? (me.src.split('?')[1] || '') : '';
    var s = document.createElement('script');
    s.src = '/chat.js' + (v ? '?' + v : ''); s.defer = true;
    document.body.appendChild(s);
  })();

})();

// Language switch (EN <-> ES): a clear "Español" / "English" button in the header on every page,
// including phones (outside the menu), plus a one-time offer to switch for visitors whose
// phone or browser is set to the other language. Remembers the visitor's choice.
(function () {
  function run() {
    var ES = (document.documentElement.lang || 'en').toLowerCase().indexOf('es') === 0;
    var other = ES ? 'en' : 'es';
    var href = '';
    var old = document.querySelector('.links .lang');
    if (old) href = old.getAttribute('href');
    if (!href) { var alt = document.querySelector('link[rel="alternate"][hreflang="' + other + '"]'); if (alt) href = alt.getAttribute('href'); }
    if (!href) { var lp = document.querySelector('.hv-lang a'); if (lp) href = lp.getAttribute('href'); }
    if (!href) return;
    try { var u = new URL(href, location.href); if (u.origin === location.origin || /605homesearch\.com$/.test(u.hostname)) href = u.pathname + location.search + location.hash; } catch (e) {}
    var label = ES ? 'English' : 'Español';
    function remember(l) { try { localStorage.setItem('md-lang', l); } catch (e) {} }

    var globe = '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c2.6 2.8 3.9 6 3.9 9.5s-1.3 6.7-3.9 9.5M12 2.5C9.4 5.3 8.1 8.5 8.1 12s1.3 6.7 3.9 9.5"/></svg>';
    var pill = document.createElement('a');
    pill.className = 'lang-pill';
    pill.href = href;
    pill.lang = other; pill.hreflang = other;
    pill.innerHTML = globe + '<span>' + label + '</span>';
    pill.setAttribute('aria-label', ES ? 'View this page in English' : 'Ver esta página en español');
    pill.addEventListener('click', function () { remember(other); });
    var nav = document.querySelector('#header .nav') || document.querySelector('.lp-header .wrap');
    if (nav) {
      var call = nav.querySelector('.lp-call');
      if (call) nav.insertBefore(pill, call); else nav.appendChild(pill);
      document.body.classList.add('has-lang-pill');
    }

    // Offer to switch if the visitor's saved choice or device language is the other language
    var saved = ''; try { saved = localStorage.getItem('md-lang') || ''; } catch (e) {}
    var device = ((navigator.languages && navigator.languages[0]) || navigator.language || '').toLowerCase().slice(0, 2);
    var wants = saved || device;
    var dismissed = false; try { dismissed = !!sessionStorage.getItem('md-lang-dismissed'); } catch (e) {}
    if (wants !== other || dismissed) return;
    var bar = document.createElement('div');
    bar.className = 'lang-offer';
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', ES ? 'Language' : 'Idioma');
    bar.lang = other;
    bar.innerHTML = '<span>' + (ES ? 'Prefer English?' : '¿Prefiere español?') + '</span>' +
      '<a class="lang-offer-go" href="' + href + '">' + (ES ? 'View in English' : 'Ver en español') + '</a>' +
      '<button type="button" class="lang-offer-x" aria-label="' + (ES ? 'Close' : 'Cerrar') + '">&times;</button>';
    bar.querySelector('.lang-offer-go').addEventListener('click', function () { remember(other); });
    bar.querySelector('.lang-offer-x').addEventListener('click', function () {
      bar.remove(); remember(ES ? 'es' : 'en');
      try { sessionStorage.setItem('md-lang-dismissed', '1'); } catch (e) {}
    });
    document.body.appendChild(bar);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();

// Market numbers count up once when they scroll into view (homepage market band + market report, EN and ES).
// The real numbers stay in the HTML, so search engines, screen readers and visitors with motion turned off see them as they are.
(function () {
  function run() {
    var els = [].slice.call(document.querySelectorAll('.market-band .mini dt, .mstats dt'));
    if (!els.length || !('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    function count(el) {
      var full = el.textContent, m = full.match(/[\d,]*\d(?:\.\d+)?/);
      if (el.children.length || !m) return;
      var to = parseFloat(m[0].replace(/,/g, '')), dec = (m[0].split('.')[1] || '').length, comma = m[0].indexOf(',') > -1;
      var from = to >= 10000 ? to * 0.6 : 0, start = 0, len = 3000;
      if (/[KM]$/.test(full.trim())) from = to * 0.6;
      el.setAttribute('aria-label', full);
      el.style.minWidth = el.offsetWidth + 'px';
      function step(t) {
        if (!start) start = t;
        var k = Math.min((t - start) / len, 1);
        if (k === 1) { el.textContent = full; el.removeAttribute('aria-label'); el.style.minWidth = ''; return; }
        var v = (from + (to - from) * (1 - Math.pow(1 - k, 3))).toFixed(dec);
        if (comma) v = v.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
        el.textContent = full.replace(m[0], v);
        requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    }
    var io = new IntersectionObserver(function (list) {
      list.forEach(function (e) { if (e.isIntersecting) { io.unobserve(e.target); count(e.target); } });
    }, { threshold: 0.6, rootMargin: '0px 0px -18% 0px' });
    els.forEach(function (el) { io.observe(el); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();

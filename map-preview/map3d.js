// 3D map of the Sioux Falls area. The map library loads only after the visitor taps "Open the 3D map".
// Map data: OpenStreetMap, served free by OpenFreeMap (no key, no monthly fee).
(function () {
  var TOWNS = [
    // id, name, lng, lat, zoom, compass turn
    ['sioux-falls', 'Sioux Falls', -96.7270, 43.5475, 15.3, -25],
    ['tea', 'Tea', -96.8359, 43.4464, 14.4, 20],
    ['harrisburg', 'Harrisburg', -96.6973, 43.4314, 14.4, -20],
    ['brandon', 'Brandon', -96.5720, 43.5947, 14.3, 25],
    ['dell-rapids', 'Dell Rapids', -96.7062, 43.8261, 14.5, -20],
    ['garretson', 'Garretson', -96.5028, 43.7175, 14.6, 20],
    ['hartford', 'Hartford', -96.9425, 43.6230, 14.5, -25],
    ['crooks', 'Crooks', -96.8111, 43.6647, 14.7, 20],
    ['lennox', 'Lennox', -96.8920, 43.3541, 14.6, -20],
    ['canton', 'Canton', -96.5928, 43.3008, 14.5, 25]
  ];
  var V = '/vendor/maplibre-gl-5/maplibre-gl';
  var $ = function (id) { return document.getElementById(id); };
  var stage = $('m3-stage'), cover = $('m3-cover'), open = $('m3-open'), msg = $('m3-msg');
  var chips = $('m3-chips'), card = $('m3-card'), tools = $('m3-tools'), spinBtn = $('m3-spin');
  var calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var map, spinning = false, raf = 0, last = 0, failTimer = 0;

  function lib() {
    if (window.maplibregl) return Promise.resolve();
    return new Promise(function (ok, no) {
      var c = document.createElement('link'); c.rel = 'stylesheet'; c.href = V + '.css'; document.head.appendChild(c);
      var s = document.createElement('script'); s.src = V + '.js'; s.onload = ok; s.onerror = no; document.head.appendChild(s);
    });
  }

  function line(id, classes, color, w14, w17, minzoom) {
    return { id: id, type: 'line', source: 'omt', 'source-layer': 'transportation', minzoom: minzoom || 5,
      filter: ['in', ['get', 'class'], ['literal', classes]], layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-color': color, 'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 8, w14 / 5, 14, w14, 17, w17] } };
  }
  var H = ['coalesce', ['get', 'render_height'], 5];
  var STYLE = {
    version: 8,
    glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
    sources: { omt: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' } },
    light: { anchor: 'map', position: [1.3, 215, 40], color: '#fff6ea', intensity: 0.42 },
    layers: [
      { id: 'bg', type: 'background', paint: { 'background-color': '#f1ebe1' } },
      { id: 'green', type: 'fill', source: 'omt', 'source-layer': 'landcover', filter: ['in', ['get', 'class'], ['literal', ['grass', 'wood']]], paint: { 'fill-color': '#d5dcc0', 'fill-opacity': 0.75 } },
      { id: 'park', type: 'fill', source: 'omt', 'source-layer': 'park', paint: { 'fill-color': '#cbd6b3', 'fill-opacity': 0.8 } },
      { id: 'water', type: 'fill', source: 'omt', 'source-layer': 'water', paint: { 'fill-color': '#8fb1c6' } },
      { id: 'river', type: 'line', source: 'omt', 'source-layer': 'waterway', paint: { 'line-color': '#8fb1c6', 'line-width': ['interpolate', ['linear'], ['zoom'], 9, 0.8, 16, 5] } },
      line('minor', ['minor', 'service', 'track'], '#ffffff', 1.6, 11, 12),
      line('mid', ['secondary', 'tertiary'], '#ffffff', 3.6, 18, 9),
      line('major', ['primary', 'trunk'], '#ecd2b0', 4.6, 21),
      line('hwy', ['motorway'], '#d7b48c', 5.4, 24),
      { id: 'buildings', type: 'fill-extrusion', source: 'omt', 'source-layer': 'building', minzoom: 13,
        filter: ['!=', ['get', 'hide_3d'], true],
        paint: {
          'fill-extrusion-color': ['interpolate', ['linear'], H, 0, '#eadfce', 8, '#d7b48c', 20, '#b98b5c', 38, '#33456e', 70, '#13203b'],
          'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 13, 0, 14, H],
          'fill-extrusion-base': ['interpolate', ['linear'], ['zoom'], 13, 0, 14, ['coalesce', ['get', 'render_min_height'], 0]],
          'fill-extrusion-opacity': 0.94 } },
      { id: 'streets', type: 'symbol', source: 'omt', 'source-layer': 'transportation_name', minzoom: 14.5,
        layout: { 'symbol-placement': 'line', 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Regular'], 'text-size': 12 },
        paint: { 'text-color': '#383e50', 'text-halo-color': '#f8f5f0', 'text-halo-width': 1.6 } }
    ]
  };

  function stopSpin() { spinning = false; cancelAnimationFrame(raf); spinBtn.setAttribute('aria-pressed', 'false'); spinBtn.textContent = 'Spin'; }
  function step(t) {
    if (!spinning) return;
    if (last) map.setBearing(map.getBearing() + Math.min(t - last, 50) * 0.006);
    last = t; raf = requestAnimationFrame(step);
  }
  function pick(id) {
    [].forEach.call(chips.children, function (b) { b.setAttribute('aria-pressed', String(b.dataset.id === id)); });
    var t = TOWNS.filter(function (x) { return x[0] === id; })[0];
    card.hidden = !t;
    if (t) { card.href = '/homes-for-sale/' + id + '-sd/'; card.querySelector('b').textContent = 'Homes for sale in ' + t[1]; }
    return t;
  }
  function go(id) {
    stopSpin();
    var t = pick(id);
    if (!t) return;
    var v = { center: [t[2], t[3]], zoom: t[4], pitch: 60, bearing: t[5] };
    if (calm) map.jumpTo(v); else { v.duration = 3200; map.flyTo(v); }
  }
  function all() {
    stopSpin(); pick('');
    map.fitBounds([[-96.97, 43.28], [-96.48, 43.85]], { padding: 46, pitch: 30, bearing: 0, duration: calm ? 0 : 2200 });
  }
  function fail() {
    clearTimeout(failTimer);
    if (map) { map.remove(); map = null; }
    cover.hidden = false; tools.hidden = chips.hidden = card.hidden = true;
    open.disabled = false; open.textContent = 'Try again';
    msg.textContent = 'The map did not load. Check your connection and try again.';
  }

  open.addEventListener('click', function () {
    open.disabled = true; open.textContent = 'Opening…'; msg.textContent = '';
    lib().then(function () {
      var s = TOWNS[0];
      map = new maplibregl.Map({ container: 'm3-map', style: STYLE, center: [s[2], s[3]], zoom: s[4] - 1.2, pitch: 45, bearing: 0,
        maxPitch: 72, minZoom: 8, maxZoom: 18, attributionControl: { compact: true }, maxBounds: [[-98.2, 42.6], [-95.2, 44.5]] });
      map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
      failTimer = setTimeout(fail, 25000);
      TOWNS.forEach(function (t) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'm3-pin'; b.textContent = t[1];
        b.addEventListener('click', function (e) { e.stopPropagation(); go(t[0]); });
        new maplibregl.Marker({ element: b, anchor: 'bottom' }).setLngLat([t[2], t[3]]).addTo(map);
      });
      function zoomed() { stage.classList.toggle('m3-near', map.getZoom() > 12.5); }
      map.on('zoom', zoomed); zoomed();
      ['mousedown', 'touchstart', 'wheel'].forEach(function (e) { map.on(e, stopSpin); });
      map.once('load', function () {
        clearTimeout(failTimer);
        cover.hidden = true; tools.hidden = chips.hidden = false;
        go('sioux-falls');
      });
    }).catch(fail);
  });

  TOWNS.forEach(function (t) {
    var b = document.createElement('button');
    b.type = 'button'; b.dataset.id = t[0]; b.textContent = t[1]; b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { go(t[0]); });
    chips.appendChild(b);
  });
  $('m3-all').addEventListener('click', all);
  spinBtn.addEventListener('click', function () {
    if (spinning) return stopSpin();
    map.stop(); spinning = true; last = 0; spinBtn.textContent = 'Stop'; spinBtn.setAttribute('aria-pressed', 'true');
    raf = requestAnimationFrame(step);
  });
})();

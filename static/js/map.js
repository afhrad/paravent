// A map in its viewer (documentation/MAPS.md): Leaflet in its flat-picture mode, a large
// map from its tiles, a small one as one picture; where it was left kept per user; the
// ruler; and the line drawn for the scale. Everything is measured in the original's
// pixels, by the scale's feet per pixel. Pins point at the world's places, people and
// stories, and other maps lie on this one as frames; each sits on a layer, shown or hidden
// for this user, and names are written on the map at the picture's own scale.
(function () {
  'use strict';

  var el = document.getElementById('map-stage');
  if (!el || !window.L) return;

  var W = +el.dataset.width, H = +el.dataset.height, Z = +el.dataset.zoom;
  var words = JSON.parse(el.dataset.words || '{}');
  var feetPerPx = parseFloat(el.dataset.feet) || 0;
  var long = !!el.dataset.long, metric = !!el.dataset.metric;
  var lang = el.dataset.lang || 'en';
  var mapId = el.dataset.map;
  // The gamemaster's map, or the same map as the players see it: nothing to change.
  var base = el.dataset.base || '/gm/maps/' + mapId;
  var player = !!el.dataset.player;
  var readout = document.querySelector('[data-map-readout]');
  var grid = el.dataset.grid ? JSON.parse(el.dataset.grid) : null;
  var partyTrail = el.dataset.trail ? JSON.parse(el.dataset.trail) : null;

  var map = L.map(el, {
    crs: L.CRS.Simple,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    wheelPxPerZoomLevel: 90,
    attributionControl: false,
    maxZoom: Z + 2,
    minZoom: -6
  });

  // The original's pixels and the map's coordinates.
  function toLatLng(x, y) { return map.unproject([x, y], Z); }
  function toPixels(latlng) { var p = map.project(latlng, Z); return [p.x, p.y]; }

  var bounds = L.latLngBounds(toLatLng(0, H), toLatLng(W, 0));
  if (el.dataset.tiles) {
    L.tileLayer(el.dataset.tiles + '/{z}/{x}/{y}.webp?d=' + el.dataset.digest, {
      bounds: bounds,
      tileSize: 256,
      minNativeZoom: 0,
      maxNativeZoom: Z,
      minZoom: -6,
      maxZoom: Z + 2,
      noWrap: true,
      keepBuffer: 3
    }).addTo(map);
  } else {
    L.imageOverlay(el.dataset.image, bounds).addTo(map);
  }
  map.setMinZoom(Math.min(map.getBoundsZoom(bounds), 0) - 1);
  map.setMaxBounds(bounds.pad(0.25));

  var shown = el.dataset.view ? JSON.parse(el.dataset.view) : null;
  if (shown) map.setView(toLatLng(shown.x, shown.y), shown.zoom, { animate: false });
  else map.fitBounds(bounds, { animate: false });

  // -- where it was left (app/services/maps.py keep_view) ------------------------------

  var saveTimer = null;
  function report(beacon) {
    var centre = toPixels(map.getCenter());
    var data = new FormData();
    data.append('x', centre[0].toFixed(1));
    data.append('y', centre[1].toFixed(1));
    data.append('zoom', map.getZoom().toFixed(2));
    var url = base + '/view';
    if (beacon && navigator.sendBeacon) navigator.sendBeacon(url, data);
    else fetch(url, { method: 'POST', body: data, credentials: 'same-origin' });
  }
  map.on('moveend', function () {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () { saveTimer = null; report(false); }, 700);
  });
  window.addEventListener('pagehide', function () {
    if (saveTimer) { clearTimeout(saveTimer); report(true); }
  });

  // -- distances --------------------------------------------------------------------

  function number(value) {
    var digits = value >= 100 ? 0 : value >= 10 ? 1 : 2;
    return new Intl.NumberFormat(lang, { maximumFractionDigits: digits, useGrouping: false })
      .format(value);
  }

  // A distance in the reader's units, by Paravent's own factors: 1 mile = 1.5 km,
  // 1 ft = 0.3 m (app/services/units.py).
  function distance(feet) {
    if (long) {
      var miles = feet / 5280;
      return metric ? number(miles * 1.5) + ' km' : number(miles) + ' mi.';
    }
    return metric ? number(feet * 0.3) + ' m' : number(feet) + ' ft.';
  }

  function fill(template, values) {
    return String(template || '').replace(/\{(\w+)\}/g, function (all, key) {
      return key in values ? values[key] : all;
    });
  }

  // How long the way takes on foot at each pace: 2, 3 and 4 miles an hour, eight
  // travelling hours to the day.
  function travel(feet) {
    var miles = feet / 5280;
    return [['slow', 2], ['normal', 3], ['fast', 4]].map(function (pace) {
      var hours = miles / pace[1];
      var time;
      if (hours < 8) {
        time = fill(words.hours, { n: number(Math.max(hours, 0.1)) });
      } else {
        var days = Math.round(hours / 8 * 10) / 10;
        time = fill(days === 1 ? words.days.one : words.days.other, { n: number(days) });
      }
      return (words.pace[pace[0]] || pace[0]) + ' ' + time;
    }).join(' · ');
  }

  function pathFeet(points) {
    var total = 0;
    for (var i = 1; i < points.length; i++) {
      var a = toPixels(points[i - 1]), b = toPixels(points[i]);
      total += Math.hypot(b[0] - a[0], b[1] - a[1]);
    }
    return total * feetPerPx;
  }

  function say(text) { if (readout) readout.textContent = text; }

  // -- the tools: the ruler, and the line of the scale ----------------------------------

  var mode = '';
  var points = [];
  var layer = L.layerGroup().addTo(map);
  var line = null, trail = null;
  var rulerButton = document.querySelector('[data-map-tool="ruler"]');

  function clearDrawing() {
    layer.clearLayers();
    points = [];
    line = trail = null;
  }

  // The tools that draw: while one is in hand, a drag draws instead of moving the map,
  // and a tap still sets a point. The arrow keys and the zoom still move the map.
  var DRAWING = { ruler: true, line: true, frame: true, route: true };

  function setMode(next) {
    mode = next;
    el.classList.toggle('map-drawing', !!mode);
    if (mode) map.doubleClickZoom.disable(); else map.doubleClickZoom.enable();
    if (DRAWING[mode]) map.dragging.disable(); else map.dragging.enable();
    if (rulerButton) rulerButton.setAttribute('aria-pressed', mode === 'ruler' ? 'true' : 'false');
    ['pin', 'label', 'route', 'party'].forEach(function (tool) {
      var b = document.querySelector('[data-map-tool="' + tool + '"]');
      if (b) b.setAttribute('aria-pressed', mode === tool ? 'true' : 'false');
    });
  }

  function showRuler(extra) {
    var all = extra ? points.concat([extra]) : points;
    if (all.length < 2) { say(words.start || ''); return; }
    var feet = pathFeet(all);
    var text = fill(words.total, { distance: distance(feet) });
    if (grid) {
      var hexes = Math.round(feet / feetPerPx / grid.across);
      text += ' · ' + fill(hexes === 1 ? words.hexes.one : words.hexes.other, { n: hexes });
    }
    if (long) text += ' · ' + travel(feet);
    say(text);
  }

  function addPoint(latlng) {
    points.push(latlng);
    L.circleMarker(latlng, { radius: 4, className: 'map-ruler-point', interactive: false })
      .addTo(layer);
    if (!line) line = L.polyline(points, { className: 'map-ruler-line', interactive: false }).addTo(layer);
    else line.setLatLngs(points);
  }

  function endRuler() {
    setMode('');
    if (trail) { layer.removeLayer(trail); trail = null; }
    if (points.length < 2) { clearDrawing(); say(''); }
  }

  if (rulerButton) {
    rulerButton.addEventListener('click', function () {
      if (mode === 'ruler') { endRuler(); return; }
      clearDrawing();
      setMode('ruler');
      say(words.start || '');
    });
  }

  // The scale's line: two taps on the map, then back to the dialog with it.
  var dialog = document.getElementById('tool-scale');
  function drawn(a, b) {
    var form = dialog && dialog.querySelector('.map-scale-form');
    if (!form) return;
    var pa = toPixels(a), pb = toPixels(b);
    form.elements.x1.value = pa[0].toFixed(1);
    form.elements.y1.value = pa[1].toFixed(1);
    form.elements.x2.value = pb[0].toFixed(1);
    form.elements.y2.value = pb[1].toFixed(1);
    var radio = form.querySelector('input[name="way"][value="line"]');
    if (radio) radio.checked = true;
    var state = form.querySelector('[data-line-state]');
    if (state) state.textContent = words.line_drawn || '';
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    var amount = form.elements.amount;
    if (amount) amount.focus();
  }
  if (dialog) {
    dialog.addEventListener('click', function (e) {
      var draw = e.target.closest ? e.target.closest('[data-map-draw]') : null;
      if (!draw) return;
      e.preventDefault();
      dialog.close();
      clearDrawing();
      setMode('line');
      say(words.line_start || '');
    });
  }

  // -- pins and the maps lying on this one (documentation/MAPS.md §6) ----------------

  var pins = JSON.parse(el.dataset.pins || '[]');
  var frames = JSON.parse(el.dataset.frames || '[]');
  var layers = JSON.parse(el.dataset.layers || '[]');
  var labels = JSON.parse(el.dataset.labels || '[]');
  var markers = {};

  // -- layers (documentation/MAPS.md §7): a group and a pane each, the last on top ----

  var groups = {}, byId = {};
  layers.forEach(function (layer, index) {
    var pane = map.createPane('layer-' + layer.id);
    pane.style.zIndex = String(601 + index);  // above the tiles, below tooltips and cards
    groups[layer.id] = L.layerGroup();
    byId[layer.id] = layer;
  });
  function groupOf(id) {
    return groups[id] ? id : (layers[0] ? layers[0].id : '');
  }
  function paneOf(id) { return groups[groupOf(id)] ? 'layer-' + groupOf(id) : 'markerPane'; }
  function isLocked(id) { var l = byId[groupOf(id)]; return !!(l && l.locked); }
  // A pin, name or road stays put when the whole map is locked, its layer, or itself.
  var mapLocked = el.dataset.locked === '1';
  function fixed(item) { return mapLocked || !!item.locked || isLocked(item.layer); }
  var loose = L.layerGroup().addTo(map);  // a map without layers yet
  function holder(id) { return groups[groupOf(id)] || loose; }

  // A layer shows when the user shows it and the map is zoomed in far enough.
  function showLayers() {
    var zoom = map.getZoom();
    layers.forEach(function (layer) {
      var on = layer.shown && (layer.from_zoom === null || zoom >= layer.from_zoom - 1e-6);
      var group = groups[layer.id];
      if (on && !map.hasLayer(group)) group.addTo(map);
      else if (!on && map.hasLayer(group)) map.removeLayer(group);
    });
  }

  function layerSelect(current) {
    var select = node('select', { name: 'layer', 'aria-label': words.layer });
    layers.forEach(function (layer) {
      var opt = node('option', { value: layer.id, text: layer.name });
      if (layer.id === groupOf(current)) opt.selected = true;
      select.appendChild(opt);
    });
    return select;
  }

  function post(url, fields) {
    var data = new FormData();
    Object.keys(fields || {}).forEach(function (k) { data.append(k, fields[k]); });
    return fetch(url, { method: 'POST', body: data, credentials: 'same-origin' });
  }

  // Names go into the page as text, never as markup: a tooltip given a string would be
  // read as HTML by Leaflet.
  function node(tag, attrs, children) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') n.textContent = attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }

  function shownName(pin) { return pin.label || pin.name; }

  // A card's lock (MAPS.md §7): keeps this one pin, name or road from being dragged or
  // reshaped, whatever its layer; its other edits stay open.
  function lockButton(item, what, changed) {
    var button = node('button', { type: 'button', 'class': 'btn btn-sm btn-ghost map-card-lock' });
    function show() {
      button.setAttribute('aria-pressed', item.locked ? 'true' : 'false');
      button.title = item.locked ? words.item_locked : words.lock_item;
      button.innerHTML = words.lock_icon;  // the server's own icon markup
      button.appendChild(node('span', { text: item.locked ? words.unlock_item : words.lock_item }));
    }
    show();
    button.addEventListener('click', function () {
      var next = !item.locked;
      post(base + '/' + what + '/' + item.id + '/lock', { locked: next ? '1' : '' }).then(function (r) {
        if (!r.ok) return;
        item.locked = next;
        show();
        changed();
      });
    });
    return button;
  }
  function holdStill(marker, item) {
    if (!marker.dragging) return;
    if (fixed(item)) marker.dragging.disable(); else marker.dragging.enable();
  }

  function pinIcon(pin) {
    var name = node('span', { 'class': 'map-pin-name', text: shownName(pin) });
    var holder = node('span', { 'class': 'map-pin-token' });
    holder.innerHTML = pin.token;  // the server's own markup of the element's token
    var wrap = node('span', {}, [holder, name]);
    return L.divIcon({
      className: 'map-pin map-pin-' + pin.kind + (pin.gone ? ' map-pin-gone' : ''),
      html: wrap.innerHTML,
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      popupAnchor: [0, -14]
    });
  }

  function pinCard(pin, marker) {
    var url = base + '/pins/' + pin.id;
    var kind = (words.kinds || {})[pin.kind] || pin.kind;
    var links = node('p', { 'class': 'map-card-links' }, [
      pin.url ? node('a', { href: pin.url, 'class': 'btn btn-sm', text: words.open }) : null,
      pin.map_url ? node('a', { href: pin.map_url, 'class': 'btn btn-sm', text: words.go_to_map }) : null
    ]);
    if (player) {
      return node('div', { 'class': 'map-card' }, [
        node('span', { 'class': 'eyebrow', text: kind }),
        node('b', { 'class': 'map-card-title', text: shownName(pin) }),
        pin.note ? node('p', { 'class': 'map-card-text', text: pin.note }) : null,
        pin.map_url ? links : null
      ]);
    }
    var labelInput = node('input', { type: 'text', name: 'label', value: pin.label || '',
      maxlength: '120', 'aria-label': words.label, placeholder: pin.name || words.label });
    var noteInput = pin.kind === 'note'
      ? node('textarea', { name: 'note', rows: '3', 'aria-label': words.note_text }) : null;
    if (noteInput) noteInput.value = pin.note || '';
    var save = node('button', { type: 'submit', 'class': 'btn btn-sm btn-primary', text: words.save });
    var remove = node('button', { type: 'button', 'class': 'btn btn-sm btn-ghost btn-danger', text: words.remove });
    var layerInput = layers.length > 1 ? layerSelect(pin.layer) : null;
    var lock = lockButton(pin, 'pins', function () { holdStill(marker, pin); });
    var form = node('form', { 'class': 'map-card-form' }, [
      labelInput, noteInput, layerInput,
      node('span', { 'class': 'map-card-actions' }, [save, lock, remove])
    ]);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var fields = { label: labelInput.value, note: noteInput ? noteInput.value : '' };
      if (layerInput) fields.layer = layerInput.value;
      post(url, fields).then(function (r) {
        if (!r.ok) return;
        pin.label = labelInput.value.trim();
        if (noteInput) { pin.note = noteInput.value; pin.excerpt = noteInput.value.split('\n')[0]; }
        marker.closePopup();
        holder(pin.layer).removeLayer(marker);
        if (layerInput) pin.layer = layerInput.value;
        addPin(pin);  // again, on its layer
      });
    });
    remove.addEventListener('click', function () {
      post(url + '/delete').then(function (r) {
        if (r.ok) { holder(pin.layer).removeLayer(marker); delete markers[pin.id]; }
      });
    });
    return node('div', { 'class': 'map-card' }, [
      node('span', { 'class': 'eyebrow', text: kind + (pin.gone ? ' · ' + words.gone : '') }),
      node('b', { 'class': 'map-card-title', text: shownName(pin) }),
      pin.label && pin.name && pin.label !== pin.name
        ? node('span', { 'class': 'muted', text: pin.name }) : null,
      pin.excerpt ? node('p', { 'class': 'map-card-text', text: pin.excerpt }) : null,
      links,
      form
    ]);
  }

  // While a tool is in hand, a tap on a pin or a name is a tap on the map.
  function passTaps(marker) {
    marker.on('click', function (e) {
      if (!mode) return;
      marker.closePopup();
      if (!DRAWING[mode]) tap(e.latlng);  // a drawing tool reads the pointer itself
    });
  }

  function pinHover(pin) {
    var picture = node('span', { 'class': 'map-pin-hover-picture' });
    picture.innerHTML = pin.picture || pin.token;  // the server's own markup
    // Its title image, portrait, cover or map above, where it has one.
    var wide = pin.image ? node('img', { 'class': 'map-pin-hover-image', src: pin.image, alt: '',
      decoding: 'async' }) : null;
    return node('div', { 'class': 'map-pin-hover' + (wide ? ' has-image' : '') }, [
      wide,
      picture,
      node('span', { 'class': 'map-pin-hover-text' }, [
        node('span', { 'class': 'eyebrow', text: (words.kinds || {})[pin.kind] || pin.kind }),
        node('b', { text: shownName(pin) || '' }),
        pin.label && pin.name && pin.label !== pin.name
          ? node('span', { 'class': 'muted', text: pin.name }) : null,
        pin.excerpt ? node('span', { 'class': 'map-pin-hover-excerpt', text: pin.excerpt }) : null
      ])
    ]);
  }

  function addPin(pin) {
    var marker = L.marker(toLatLng(pin.x, pin.y), {
      icon: pinIcon(pin), draggable: !player && !fixed(pin), keyboard: true,
      title: shownName(pin),
      riseOnHover: true, pane: paneOf(pin.layer)
    });
    marker.options.layerId = groupOf(pin.layer);
    marker.options.item = pin;
    marker.bindPopup(function () { return pinCard(pin, marker); }, { minWidth: 220, maxWidth: 300 });
    // Hovering shows what the pin is: its picture, name, kind and a line of its notes.
    // Not on touch, where a tap opens the card; not while the card is open.
    if (window.matchMedia && window.matchMedia('(hover: hover)').matches) {
      marker.bindTooltip(function () { return pinHover(pin); }, {
        direction: 'top', offset: [0, -16], className: 'map-pin-tip', opacity: 1
      });
      marker.on('popupopen', function () { marker.closeTooltip(); });
    }
    passTaps(marker);
    marker.on('dragend', function () {
      var at = toPixels(marker.getLatLng());
      pin.x = at[0]; pin.y = at[1];
      post(base + '/pins/' + pin.id + '/move', { x: at[0].toFixed(1), y: at[1].toFixed(1) });
    });
    marker.addTo(holder(pin.layer));
    markers[pin.id] = marker;
  }
  pins.forEach(addPin);

  // -- names written on the map: sized in the picture's pixels, turned, styled ----------

  // The world's name styles (documentation/MAPS.md §7b): how each is measured for its
  // curve, and the size a new name of it starts at beside a settlement's.
  var nameStyles = {};
  JSON.parse(el.dataset.styles || '[]').forEach(function (s) { nameStyles[s.key] = s; });
  // A style's text height, in percent of the map's longer side; a name is that large.
  var STYLE_HEIGHT = { settlement: 1, region: 1.5, water: 1.1, feature: 0.8 };
  Object.keys(nameStyles).forEach(function (k) { STYLE_HEIGHT[k] = nameStyles[k].scale; });
  function heightSize(height) {
    var side = Math.max(+el.dataset.width || 0, +el.dataset.height || 0);
    return Math.round(side * height / 100 * 10) / 10;
  }
  function styleSize(key) { return heightSize(STYLE_HEIGHT[key] || 1); }
  // A name's size: its own look's height, else its style's.
  function sizeOf(label) { return label.look ? heightSize(label.look.scale) : styleSize(label.style); }
  // How a style writes its names, as a name's own look starts from it.
  function styleLook(key) {
    var own = nameStyles[key];
    if (own) {
      return { color: own.color || '', font: Object.keys(words.fonts || {}).filter(function (k) {
        return words.fonts[k][1] === own.font; })[0] || 'body', bold: own.bold, italic: own.italic,
        caps: own.caps, spacing: own.spacing, scale: own.scale,
        opacity: own.opacity == null ? 1 : own.opacity };
    }
    return { color: '', font: 'body', bold: key === 'settlement', italic: key === 'water' || key === 'feature',
      caps: key === 'region', spacing: key === 'region' ? 0.3 : 0, scale: STYLE_HEIGHT[key] || 1, opacity: 1 };
  }
  function lookFont(look) {
    return look.css_font || ((words.fonts || {})[look.font] || [])[1] || 'var(--font-body)';
  }

  // A name's width at a font size of 100, as its style draws it, to bend it by.
  var measure = document.createElement('canvas').getContext('2d');
  var bodyFont = getComputedStyle(el).fontFamily || 'sans-serif';
  // A canvas reads no CSS variables: a style's ``var(--font-body)`` becomes its value.
  function fontOf(css) {
    var found = /^var\((--[\w-]+)\)$/.exec((css || '').trim());
    if (!found) return css || bodyFont;
    return getComputedStyle(document.documentElement).getPropertyValue(found[1]).trim() || bodyFont;
  }
  function textWidth(label) {
    var own = label.look ? { italic: label.look.italic, bold: label.look.bold, caps: label.look.caps,
      spacing: label.look.spacing, font: lookFont(label.look) } : nameStyles[label.style];
    var region = label.style === 'region';
    var italic = own ? own.italic : label.style === 'water' || label.style === 'feature';
    var weight = own ? (own.bold ? '700' : '400') : label.style === 'settlement' ? '700' : region ? '600' : '400';
    var caps = own ? own.caps : region;
    var spacing = own ? own.spacing : region ? 0.3 : 0;
    var text = caps ? label.text.toUpperCase() : label.text;
    measure.font = (italic ? 'italic ' : '') + weight + ' 100px ' + (own ? fontOf(own.font) : bodyFont);
    return measure.measureText(text).width + 100 * spacing * text.length;
  }

  // A curved name (MAPS.md §7): SVG text along a circle's arc, in units where 100 is the
  // name's font size, so it grows with the map as a straight one does; 100 arches it up,
  // -100 sags it down.
  var SVG = 'http://www.w3.org/2000/svg';
  // How far 100 bends a name (about 110°, not a half circle: gentle enough to read), and
  // the letter spacing a bent name gains, in letter heights at full curve, so its letters
  // do not crowd at their feet. The picture bends the same (app/services/map_picture.py).
  var CURVE_MAX = Math.PI * 0.6;
  var CURVE_SPACING = 0.12;
  function curvedText(label) {
    var amount = Math.abs(label.curve) / 100;
    var extra = 0.03 + CURVE_SPACING * amount;  // added letter spacing, in letter heights
    var w = Math.max(textWidth(label) + 100 * extra * label.text.length, 1);
    var bend = amount * CURVE_MAX;  // the arc the name spans
    var r = w / bend;
    var room = Math.min(bend * 1.6 + 0.4, Math.PI * 1.9);  // a path longer than the name
    var up = label.curve > 0;
    var cx = w / 2, cy = up ? 70 + r : 70 - r;
    var mid = up ? -Math.PI / 2 : Math.PI / 2;
    var a1 = up ? mid - room / 2 : mid + room / 2;
    var a2 = up ? mid + room / 2 : mid - room / 2;
    var d = 'M ' + (cx + r * Math.cos(a1)).toFixed(2) + ' ' + (cy + r * Math.sin(a1)).toFixed(2) +
      ' A ' + r.toFixed(2) + ' ' + r.toFixed(2) + ' 0 ' + (room > Math.PI ? 1 : 0) + ' ' +
      (up ? 1 : 0) + ' ' + (cx + r * Math.cos(a2)).toFixed(2) + ' ' + (cy + r * Math.sin(a2)).toFixed(2);
    var id = 'map-curve-' + label.id;
    var svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('class', 'map-label-curve');
    svg.setAttribute('viewBox', '0 0 ' + w.toFixed(2) + ' 100');
    svg.style.width = (w / 100) + 'em';
    var path = document.createElementNS(SVG, 'path');
    path.setAttribute('id', id);
    path.setAttribute('d', d);
    path.setAttribute('fill', 'none');
    var text = document.createElementNS(SVG, 'text');
    text.setAttribute('font-size', '100');
    var own = label.look || nameStyles[label.style];
    var spacing = own ? own.spacing : label.style === 'region' ? 0.3 : 0;
    text.style.letterSpacing = (100 * (spacing + extra)).toFixed(1) + 'px';
    var along = document.createElementNS(SVG, 'textPath');
    along.setAttribute('href', '#' + id);
    along.setAttribute('startOffset', '50%');
    along.setAttribute('text-anchor', 'middle');
    along.textContent = label.text;
    text.appendChild(along);
    svg.appendChild(path);
    svg.appendChild(text);
    return svg;
  }

  function labelIcon(label) {
    var curved = label.curve && Math.abs(label.curve) >= 1;
    var text = node('span', { 'class': 'map-label map-label-' + label.style +
      (curved ? ' is-curved' : ''), text: curved ? '' : label.text });
    if (curved) text.appendChild(curvedText(label));
    text.style.setProperty('--s', String(label.size));
    text.style.setProperty('--a', label.angle + 'deg');
    // Its own look, written over its style's rules.
    var look = label.look;
    if (look) {
      text.style.fontFamily = lookFont(look);
      text.style.fontWeight = look.bold ? '700' : '400';
      text.style.fontStyle = look.italic ? 'italic' : 'normal';
      text.style.textTransform = look.caps ? 'uppercase' : 'none';
      text.style.letterSpacing = look.spacing + 'em';
      if (look.color) text.style.color = look.color;
      text.style.opacity = String(look.opacity == null ? 1 : look.opacity);
    }
    return L.divIcon({ className: 'map-label-anchor', html: text.outerHTML, iconSize: [0, 0] });
  }

  // The straight positions a name's turn and curve snap to while dragged, marked as
  // ticks under their sliders: level, upright and upside down; no curve.
  var ANGLE_SNAPS = [-180, -90, 0, 90, 180];
  var CURVE_SNAPS = [-100, -75, -50, -25, 0, 25, 50, 75, 100];
  var SNAP = 4;  // how near, in the slider's own steps
  function snapping(slider, snaps, id) {
    var list = node('datalist', { id: id }, snaps.map(function (v) {
      return node('option', { value: String(v) });
    }));
    slider.setAttribute('list', id);
    slider.snapList = list;
    // Registered first, so the listeners after it read the snapped value.
    slider.addEventListener('input', function () {
      var v = +slider.value;
      snaps.forEach(function (p) { if (Math.abs(v - p) <= SNAP) v = p; });
      if (v !== +slider.value) slider.value = String(v);
      slider.classList.toggle('is-snapped', snaps.indexOf(v) >= 0);
    });
    slider.classList.toggle('is-snapped', snaps.indexOf(+slider.value) >= 0);
  }

  function labelCard(label, marker) {
    var url = base + '/labels/' + label.id;
    var text = node('input', { type: 'text', name: 'text', value: label.text, maxlength: '80',
      'aria-label': words.text, required: '' });
    var style = node('select', { name: 'style', 'aria-label': words.style });
    Object.keys(words.styles || {}).forEach(function (k) {
      var opt = node('option', { value: k, text: words.styles[k] });
      if (k === label.style) opt.selected = true;
      style.appendChild(opt);
    });
    var angle = node('input', { type: 'range', name: 'angle', min: '-180', max: '180', step: '1',
      value: String(label.angle), 'aria-label': words.angle, title: words.angle });
    snapping(angle, ANGLE_SNAPS, 'map-angle-snaps-' + label.id);
    angle.addEventListener('input', function () {
      label.angle = +angle.value;
      marker.setIcon(labelIcon(label));
      scaleLabels();
    });
    var curve = node('input', { type: 'range', name: 'curve', min: '-100', max: '100', step: '1',
      value: String(label.curve || 0), 'aria-label': words.curve, title: words.curve });
    snapping(curve, CURVE_SNAPS, 'map-curve-snaps-' + label.id);
    curve.addEventListener('input', function () {
      label.curve = +curve.value;
      marker.setIcon(labelIcon(label));
      scaleLabels();
    });
    // Its own look (MAPS.md §7): a height, colour, font, weight, slant, capitals and
    // spacing of its own, starting from its style's; every change shows at once.
    var start = label.look || styleLook(label.style);
    var own = node('input', { type: 'checkbox', name: 'own', value: '1' });
    own.checked = !!label.look;
    var look = {
      scale: node('input', { type: 'number', min: '0.2', max: '5', step: '0.1',
        value: String(start.scale), 'aria-label': words.look.scale }),
      colorOn: node('input', { type: 'checkbox', 'aria-label': words.look.colour, title: words.look.colour }),
      color: node('input', { type: 'color', value: start.color || '#4560dc', 'aria-label': words.look.colour }),
      font: node('select', { 'aria-label': words.look.font }),
      spacing: node('input', { type: 'number', min: '0', max: '1', step: '0.05',
        value: String(start.spacing), 'aria-label': words.look.spacing }),
      opacity: node('input', { type: 'range', min: '0.1', max: '1', step: '0.05',
        value: String(start.opacity == null ? 1 : start.opacity), 'aria-label': words.look.opacity })
    };
    look.colorOn.checked = !!start.color;
    Object.keys(words.fonts || {}).forEach(function (k) {
      var opt = node('option', { value: k, text: words.fonts[k][0] });
      if (k === start.font) opt.selected = true;
      look.font.appendChild(opt);
    });
    function toggle(key, glyph, on) {
      var box = node('input', { type: 'checkbox', 'class': 'sr-only', 'aria-label': words.look[key] });
      box.checked = !!on;
      look[key] = box;
      return node('label', { 'class': 'style-toggle', title: words.look[key] },
        [box, node('span', { 'aria-hidden': 'true', text: glyph })]);
    }
    var toggles = node('span', { 'class': 'style-flags' }, [
      toggle('bold', 'B', start.bold), toggle('italic', 'I', start.italic), toggle('caps', 'AA', start.caps)
    ]);
    function readLook() {
      if (!own.checked) return null;
      return { scale: Math.min(Math.max(+look.scale.value || 1, 0.2), 5),
        color: look.colorOn.checked ? look.color.value : '', font: look.font.value,
        bold: look.bold.checked, italic: look.italic.checked, caps: look.caps.checked,
        spacing: Math.min(Math.max(+look.spacing.value || 0, 0), 1),
        opacity: Math.min(Math.max(+look.opacity.value || 1, 0.1), 1) };
    }
    function captioned(caption, field) {
      return node('label', { 'class': 'map-look-field' }, [node('span', { 'class': 'muted', text: caption }), field]);
    }
    var lookBox = node('div', { 'class': 'map-card-look' }, [
      captioned(words.look.scale, look.scale), captioned(words.look.spacing, look.spacing),
      captioned(words.look.opacity, look.opacity),
      look.font, toggles,
      node('span', { 'class': 'style-colour' }, [look.colorOn, look.color])
    ]);
    lookBox.hidden = !own.checked;
    function redraw() {
      label.look = readLook();
      label.size = sizeOf(label);
      marker.setIcon(labelIcon(label));
      scaleLabels();
    }
    own.addEventListener('change', function () {
      if (own.checked && !label.look) {
        // Starts from the style it is written in now.
        var from = styleLook(style.value);
        look.scale.value = String(from.scale); look.spacing.value = String(from.spacing);
        look.font.value = from.font; look.bold.checked = from.bold; look.italic.checked = from.italic;
        look.caps.checked = from.caps; look.colorOn.checked = !!from.color;
        look.opacity.value = String(from.opacity);
        if (from.color) look.color.value = from.color;
      }
      lookBox.hidden = !own.checked;
      redraw();
    });
    lookBox.addEventListener('input', redraw);
    lookBox.addEventListener('change', redraw);
    // Another style shows at once: its look and its height.
    style.addEventListener('change', function () {
      label.style = style.value;
      redraw();
    });
    var layerInput = layers.length > 1 ? layerSelect(label.layer) : null;
    var save = node('button', { type: 'submit', 'class': 'btn btn-sm btn-primary', text: words.save });
    var remove = node('button', { type: 'button', 'class': 'btn btn-sm btn-ghost btn-danger',
      text: words.remove_label });
    var lock = lockButton(label, 'labels', function () { holdStill(marker, label); });
    var form = node('form', { 'class': 'map-card-form' }, [
      text, style,
      node('label', { 'class': 'check-inline map-card-own' }, [own, node('span', { text: words.own_look })]),
      lookBox,
      node('span', { 'class': 'map-card-row' }, [angle, angle.snapList]),
      node('label', { 'class': 'map-card-row map-card-curve' }, [
        node('span', { 'class': 'muted', text: words.curve }), curve, curve.snapList
      ]), layerInput,
      node('span', { 'class': 'map-card-actions' }, [save, lock, remove])
    ]);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var fields = { text: text.value, style: style.value, angle: angle.value, curve: curve.value,
        own: own.checked ? '1' : '0' };
      var chosen = readLook();
      if (chosen) {
        fields.look_scale = String(chosen.scale); fields.look_spacing = String(chosen.spacing);
        fields.look_font = chosen.font; fields.look_color = chosen.color;
        fields.look_opacity = String(chosen.opacity);
        ['bold', 'italic', 'caps'].forEach(function (k) { if (chosen[k]) fields['look_' + k] = '1'; });
      }
      if (layerInput) fields.layer = layerInput.value;
      post(url, fields).then(function (r) {
        if (!r.ok) return;
        marker.closePopup();
        holder(label.layer).removeLayer(marker);
        label.text = text.value.trim(); label.style = style.value; label.look = chosen;
        label.size = sizeOf(label); label.angle = +angle.value; label.curve = +curve.value;
        if (layerInput) label.layer = layerInput.value;
        addLabel(label);
        scaleLabels();
      });
    });
    remove.addEventListener('click', function () {
      post(url + '/delete').then(function (r) { if (r.ok) holder(label.layer).removeLayer(marker); });
    });
    return node('div', { 'class': 'map-card' }, [
      node('span', { 'class': 'eyebrow', text: (words.styles || {})[label.style] || '' }), form
    ]);
  }

  function addLabel(label) {
    var marker = L.marker(toLatLng(label.x, label.y), {
      icon: labelIcon(label), draggable: !player && !fixed(label), keyboard: !player,
      title: label.text, pane: paneOf(label.layer), interactive: !player
    });
    marker.options.layerId = groupOf(label.layer);
    marker.options.item = label;
    if (!player) marker.bindPopup(function () { return labelCard(label, marker); }, { minWidth: 240 });
    passTaps(marker);
    marker.on('dragend', function () {
      var at = toPixels(marker.getLatLng());
      label.x = at[0]; label.y = at[1];
      post(base + '/labels/' + label.id + '/move',
        { x: at[0].toFixed(1), y: at[1].toFixed(1) });
    });
    marker.addTo(holder(label.layer));
  }
  labels.forEach(addLabel);

  // How large a picture pixel is on screen now; a name smaller than a few pixels hides.
  function scaleLabels() {
    var k = Math.pow(2, map.getZoom() - Z);
    el.style.setProperty('--k', String(k));
    el.querySelectorAll('.map-label').forEach(function (n) {
      var px = parseFloat(n.style.getPropertyValue('--s')) * k;
      n.classList.toggle('is-tiny', px < 5);
    });
  }

  frames.forEach(function (f) {
    var rect = L.rectangle(
      L.latLngBounds(toLatLng(f.x, f.y + f.height), toLatLng(f.x + f.width, f.y)),
      { className: 'map-frame', weight: 2 }
    ).addTo(map);
    rect.bindTooltip(node('span', { text: f.name }), { permanent: true, direction: 'center', className: 'map-frame-name' });
    var open = node('a', { href: f.url, 'class': 'btn btn-sm btn-primary', text: words.go_to_map });
    var unframe = player ? null : node('form', { method: 'post', action: '/gm/maps/' + f.id + '/frame/clear' }, [
      node('input', { type: 'hidden', name: 'next', value: location.pathname }),
      node('button', { type: 'submit', 'class': 'btn btn-sm btn-ghost btn-danger', text: words.unframe })
    ]);
    var card = L.popup().setContent(node('div', { 'class': 'map-card' }, [
      node('b', { 'class': 'map-card-title', text: f.name }),
      node('p', { 'class': 'map-card-links' }, [open]),
      unframe
    ]));
    // While a tool is in hand, a tap inside a frame is a tap on the map.
    rect.on('click', function (e) {
      L.DomEvent.stop(e);
      if (mode && !DRAWING[mode]) tap(e.latlng);
      else if (!mode) card.setLatLng(e.latlng).openOn(map);
    });
  });

  // The names beside the pins show once the map is zoomed in.
  function pinNames() { el.classList.toggle('map-show-names', map.getZoom() >= Z - 3); }
  map.on('zoomend', function () { pinNames(); showLayers(); scaleLabels(); });
  pinNames();
  showLayers();
  scaleLabels();

  // -- the hex grid (documentation/MAPS.md §8b): drawn on a canvas over the picture ----

  var gridPane = map.createPane('grid');
  gridPane.style.zIndex = '450';  // above the picture, beneath every layer
  gridPane.style.pointerEvents = 'none';
  var gridCanvas = null;

  // The hexes in view, as one path: each hex's centre from the grid's own, its columns
  // (flat side up) or rows (corner up) shifted by half a hex every other one.
  function drawGrid() {
    if (!gridCanvas) return;
    var size = map.getSize();
    var ratio = window.devicePixelRatio || 1;
    var pad = { x: size.x / 2, y: size.y / 2 };
    var w = size.x + 2 * pad.x, h = size.y + 2 * pad.y;
    gridCanvas.width = Math.round(w * ratio);
    gridCanvas.height = Math.round(h * ratio);
    gridCanvas.style.width = w + 'px';
    gridCanvas.style.height = h + 'px';
    L.DomUtil.setPosition(gridCanvas, map.containerPointToLayerPoint([-pad.x, -pad.y]));
    var ctx = gridCanvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    var k = Math.pow(2, map.getZoom() - Z);
    var d = grid.across, r = d / Math.sqrt(3);
    if (d * k < 10) return;  // too small to read
    var o = map.latLngToContainerPoint(toLatLng(0, 0));
    function sx(x) { return o.x + x * k + pad.x; }
    function sy(y) { return o.y + y * k + pad.y; }
    // The view in the original's pixels.
    var x0 = (-pad.x - o.x) / k, x1 = (size.x + pad.x - o.x) / k;
    var y0 = (-pad.y - o.y) / k, y1 = (size.y + pad.y - o.y) / k;
    // Only over the picture itself, not the margin around it.
    ctx.save();
    ctx.beginPath();
    ctx.rect(sx(0), sy(0), W * k, H * k);
    ctx.clip();
    var flat = grid.orientation !== 'pointy';
    var stepA = flat ? 1.5 * r : d, stepB = flat ? d : 1.5 * r;
    var a0 = Math.floor(((flat ? x0 : y0) - (flat ? grid.x : grid.y)) / stepA) - 1;
    var a1 = Math.ceil(((flat ? x1 : y1) - (flat ? grid.x : grid.y)) / stepA) + 1;
    ctx.beginPath();
    for (var a = a0; a <= a1; a++) {
      var shift = ((a % 2) + 2) % 2 ? stepB / 2 : 0;
      var lo = flat ? y0 - grid.y : x0 - grid.x, hi = flat ? y1 - grid.y : x1 - grid.x;
      var b0 = Math.floor((lo - shift) / stepB) - 1, b1 = Math.ceil((hi - shift) / stepB) + 1;
      for (var b = b0; b <= b1; b++) {
        var cx = flat ? grid.x + a * stepA : grid.x + b * stepB + shift;
        var cy = flat ? grid.y + b * stepB + shift : grid.y + a * stepA;
        for (var i = 0; i <= 6; i++) {
          var angle = Math.PI / 3 * i + (flat ? 0 : Math.PI / 6);
          var px = sx(cx + r * Math.cos(angle)), py = sy(cy + r * Math.sin(angle));
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
      }
    }
    // The world's map style may give the line its colour, opacity and width (§7b).
    ctx.strokeStyle = grid.color || 'rgb(20, 20, 20)';
    ctx.globalAlpha = grid.opacity || 0.45;
    ctx.lineWidth = grid.width || 1;
    ctx.stroke();
    ctx.restore();
  }

  function showGrid() {
    var on = grid && grid.shown;
    if (on && !gridCanvas) {
      gridCanvas = L.DomUtil.create('canvas', 'map-grid', gridPane);
      drawGrid();
    } else if (!on && gridCanvas) {
      gridCanvas.remove();
      gridCanvas = null;
    }
  }
  map.on('moveend resize', drawGrid);
  map.on('zoomstart', function () { if (gridCanvas) gridCanvas.style.visibility = 'hidden'; });
  map.on('zoomend', function () {
    if (gridCanvas) { gridCanvas.style.visibility = ''; drawGrid(); }
  });
  showGrid();

  // Lining the grid up: a tap on a hex's centre, then back to the dialog with it.
  var gridDialog = document.getElementById('tool-grid');
  if (gridDialog) {
    gridDialog.addEventListener('click', function (e) {
      var place = e.target.closest ? e.target.closest('[data-map-grid-place]') : null;
      if (!place) return;
      e.preventDefault();
      gridDialog.close();
      clearDrawing();
      setMode('grid');
      say(words.grid_place || '');
    });
  }
  function gridPlaced(latlng) {
    var form = gridDialog && gridDialog.querySelector('.map-grid-form');
    if (!form) return;
    var at = toPixels(latlng);
    form.elements.x.value = at[0].toFixed(1);
    form.elements.y.value = at[1].toFixed(1);
    var state = form.querySelector('[data-grid-state]');
    if (state) state.textContent = words.grid_placed || '';
    if (gridDialog.showModal) gridDialog.showModal(); else gridDialog.setAttribute('open', '');
  }

  // -- the map as a picture (documentation/MAPS.md §9b): the part in view, sent along ---

  var pictureOpen = document.querySelector('[data-picture-open]');
  var pictureDialog = document.getElementById('tool-picture');
  if (pictureOpen && pictureDialog) {
    pictureOpen.addEventListener('click', function () {
      var view = map.getBounds();
      var a = toPixels(view.getNorthWest()), b = toPixels(view.getSouthEast());
      var fields = pictureDialog.querySelectorAll('input[name="area"]');
      [a[0], a[1], b[0] - a[0], b[1] - a[1]].forEach(function (v, i) {
        if (fields[i]) fields[i].value = v.toFixed(1);
      });
    }, true);
  }

  // -- roads (documentation/MAPS.md §8) ------------------------------------------------

  var routes = JSON.parse(el.dataset.routes || '[]');
  var party = el.dataset.party ? JSON.parse(el.dataset.party) : null;
  var canTravel = !!el.dataset.travel;
  var editing = null;  // the road whose points are shown to drag

  function stopName(route, stop) {
    if (stop.name) return stop.name;
    if (stop.index === 0) return words.route_start;
    if (stop.index === route.points.length - 1) return words.route_end;
    return fill(words.point, { n: stop.index });
  }

  function miles(m) { return distance(m * 5280); }

  function routeCard(route) {
    var url = base + '/routes/' + route.id;
    var name = node('input', { type: 'text', name: 'name', value: route.name, maxlength: '80',
      'aria-label': words.route_name, placeholder: words.route_name });
    var kind = node('select', { name: 'kind', 'aria-label': words.route_name });
    Object.keys(words.route_kinds || {}).forEach(function (k) {
      var opt = node('option', { value: k, text: words.route_kinds[k] });
      if (k === route.kind) opt.selected = true;
      kind.appendChild(opt);
    });
    var layerInput = layers.length > 1 ? layerSelect(route.layer) : null;
    var rows = route.stretches.map(function (st, i) {
      var terrain = node('select', { name: 'terrain_' + i, 'aria-label': words.no_terrain });
      terrain.appendChild(node('option', { value: '', text: words.no_terrain }));
      Object.keys(words.terrains || {}).forEach(function (k) {
        var opt = node('option', { value: k, text: words.terrains[k] });
        if (k === st.terrain) opt.selected = true;
        terrain.appendChild(opt);
      });
      var hard = node('input', { type: 'checkbox', name: 'difficult_' + i, value: '1',
        'aria-label': words.difficult, title: words.difficult });
      hard.checked = !!st.difficult;
      return node('li', { 'class': 'map-route-stretch' }, [
        terrain, hard,
        node('span', { 'class': 'muted', text: st.miles === null ? '' : miles(st.miles) })
      ]);
    });
    var save = node('button', { type: 'submit', 'class': 'btn btn-sm btn-primary', text: words.save });
    var form = node('form', { 'class': 'map-card-form' }, [
      name, kind, layerInput, node('ul', { 'class': 'map-route-stretches' }, rows),
      node('span', { 'class': 'map-card-actions' }, [save])
    ]);
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      post(url, Object.fromEntries(new FormData(form).entries())).then(function (r) {
        if (r.ok) location.reload();
      });
    });
    var travel = canTravel && route.miles
      ? node('button', { type: 'button', 'class': 'btn btn-sm btn-primary', text: words.travel }) : null;
    if (travel) travel.addEventListener('click', function () { map.closePopup(); openTravel(route); });
    var points = player || isLocked(route.layer) ? null
      : node('button', { type: 'button', 'class': 'btn btn-sm', text: words.edit_points });
    if (points) points.addEventListener('click', function () { map.closePopup(); editPoints(route); });
    if (points) points.style.display = route.locked || mapLocked ? 'none' : '';
    var lock = player ? null : lockButton(route, 'routes', function () {
      if (points) points.style.display = route.locked || mapLocked ? 'none' : '';
      if (route.locked && editing === route) { pointLayer.clearLayers(); editing = null; }
    });
    var remove = node('button', { type: 'button', 'class': 'btn btn-sm btn-ghost btn-danger',
      text: words.remove_route });
    remove.addEventListener('click', function () {
      post(url + '/delete').then(function (r) { if (r.ok) location.reload(); });
    });
    var head = (words.route_kinds || {})[route.kind] || '';
    if (route.miles !== null) head += ' · ' + miles(route.miles);
    var terrains = route.stretches.map(function (st) {
      return ((words.terrains || {})[st.terrain] || words.no_terrain) +
        (st.difficult ? ' (' + words.difficult + ')' : '');
    }).filter(function (v, i, all) { return all.indexOf(v) === i; }).join(', ');
    if (player) {
      return node('div', { 'class': 'map-card map-route-card' }, [
        node('span', { 'class': 'eyebrow', text: head }),
        route.name ? node('b', { 'class': 'map-card-title', text: route.name }) : null,
        node('span', { 'class': 'map-card-text', text: terrains })
      ]);
    }
    var more = node('details', { 'class': 'map-route-more' }, [
      node('summary', { text: words.edit }), form, node('p', { 'class': 'map-card-links' }, [remove])
    ]);
    return node('div', { 'class': 'map-card map-route-card' }, [
      node('span', { 'class': 'eyebrow', text: head }),
      route.name ? node('b', { 'class': 'map-card-title', text: route.name }) : null,
      node('span', { 'class': 'map-card-text', text: terrains }),
      node('p', { 'class': 'map-card-links' }, [travel, points, lock]),
      more
    ]);
  }

  function addRoute(route) {
    var group = holder(route.layer);
    var latlngs = route.points.map(function (p) { return toLatLng(p[0], p[1]); });
    var card = L.popup({ minWidth: 260, maxWidth: 320 });
    route.stretches.forEach(function (st, i) {
      var end = i + 1 < route.stretches.length ? route.stretches[i + 1].start : latlngs.length - 1;
      var line = L.polyline(latlngs.slice(st.start, end + 1), {
        pane: paneOf(route.layer),
        className: 'map-route map-route-' + (route.kind || 'country') +
          (st.difficult ? ' map-route-difficult' : ''),
        weight: 5
      }).addTo(group);
      line.on('click', function (e) {
        L.DomEvent.stop(e);
        if (mode) { if (!DRAWING[mode]) tap(e.latlng); return; }
        card.setLatLng(e.latlng).setContent(routeCard(route)).openOn(map);
      });
      if (route.name && i === Math.floor(route.stretches.length / 2)) {
        line.bindTooltip(node('span', { text: route.name }), { permanent: true, direction: 'center',
          className: 'map-route-name' });
      }
    });
  }
  routes.forEach(addRoute);

  // A road's points to drag, each with a card to split the road there or take it out.
  var pointLayer = L.layerGroup().addTo(map);
  function editPoints(route) {
    pointLayer.clearLayers();
    editing = route;
    var pointsUrl = base + '/routes/' + route.id + '/points/';
    var starts = route.stretches.map(function (st) { return st.start; });
    route.points.forEach(function (p, i) {
      var handle = L.marker(toLatLng(p[0], p[1]), {
        draggable: true,
        icon: L.divIcon({ className: 'map-route-point' + (starts.indexOf(i) >= 0 ? ' is-start' : ''),
          iconSize: [14, 14], iconAnchor: [7, 7] }),
        zIndexOffset: 500
      }).addTo(pointLayer);
      handle.on('dragend', function () {
        var at = toPixels(handle.getLatLng());
        post(pointsUrl + i + '/move', { x: at[0].toFixed(1), y: at[1].toFixed(1) }).then(function (r) {
          if (r.ok) location.reload();
        });
      });
      var actions = [];
      if (i > 0 && i < route.points.length - 1 && starts.indexOf(i) < 0) {
        var split = node('button', { type: 'button', 'class': 'btn btn-sm', text: words.split });
        split.addEventListener('click', function () {
          post(pointsUrl + i + '/split').then(function (r) { if (r.ok) location.reload(); });
        });
        actions.push(split);
      }
      if (route.points.length > 2) {
        var drop = node('button', { type: 'button', 'class': 'btn btn-sm btn-ghost btn-danger',
          text: words.remove_point });
        drop.addEventListener('click', function () {
          post(pointsUrl + i + '/delete').then(function (r) { if (r.ok) location.reload(); });
        });
        actions.push(drop);
      }
      if (actions.length) handle.bindPopup(node('div', { 'class': 'map-card' }, actions));
    });
  }

  // Travel along a road: from where to where, then the road's choices.
  var travelDialog = document.getElementById('tool-travel');
  function openTravel(route) {
    if (!travelDialog) return;
    var form = travelDialog.querySelector('form');
    var from = form.querySelector('[data-travel-from]');
    var to = form.querySelector('[data-travel-to]');
    var way = form.querySelector('[data-travel-way]');
    form.elements.route.value = route.id;
    [from, to].forEach(function (select) { select.innerHTML = ''; });
    var here = party && party.route === route.id ? party : null;
    if (here) from.appendChild(node('option', { value: String(here.at), text: words.party }));
    route.stops.forEach(function (stop) {
      var text = stopName(route, stop) + ' · ' + miles(stop.at);
      from.appendChild(node('option', { value: String(stop.at), text: text }));
      to.appendChild(node('option', { value: String(stop.at), text: text }));
    });
    var last = route.stops[route.stops.length - 1].at;
    var goal = here && here.to !== null && Math.abs(here.to - here.at) > 1e-3 ? here.to
      : (here && Math.abs(here.at - last) < 1e-3 ? 0 : last);
    to.value = String(goal);
    if (!to.value && to.options.length) to.selectedIndex = to.options.length - 1;
    function show() {
      way.textContent = miles(Math.abs(parseFloat(to.value) - parseFloat(from.value)));
    }
    from.onchange = to.onchange = show;
    show();
    if (travelDialog.showModal) travelDialog.showModal(); else travelDialog.setAttribute('open', '');
  }

  // The party's trail (documentation/MAPS.md §8c): each journey a dotted line, saying
  // when and how far; beneath the party's marker.
  // Its own pane above every layer's roads, beneath tooltips; only the dots take the
  // pointer, so a pin on the road is still reached between them.
  var trailPane = map.createPane('trail');
  trailPane.style.zIndex = '640';
  var partyPane = map.createPane('party');
  partyPane.style.zIndex = '645';
  var trailGroup = L.layerGroup();
  if (partyTrail) {
    partyTrail.legs.forEach(function (leg) {
      if (leg.points.length < 2) return;
      L.polyline(leg.points.map(function (p) { return toLatLng(p[0], p[1]); }), {
        pane: 'trail', className: 'map-trail', interactive: true
      }).bindTooltip(node('span', { text: leg.text }), { sticky: true }).addTo(trailGroup);
    });
  }
  function showTrail() {
    if (partyTrail && partyTrail.shown) trailGroup.addTo(map); else trailGroup.remove();
  }
  showTrail();

  if (party) {
    L.marker(toLatLng(party.x, party.y), {
      icon: L.divIcon({ className: 'map-party', html: '<span></span>', iconSize: [22, 22],
        iconAnchor: [11, 11] }),
      title: words.party, keyboard: false, zIndexOffset: 1000, interactive: false,
      pane: 'party'
    }).addTo(map);
  }

  // The road tool: tap or drag its points, the terrain chosen as it goes, then done.
  var routeButton = document.querySelector('[data-map-tool="route"]');
  var routeBar = document.querySelector('[data-route-bar]');
  var routeDialog = document.getElementById('tool-route');
  var segTerrains = [], segHard = [];
  function routeEnd(keep) {
    if (routeBar) routeBar.hidden = true;
    var drawnPoints = points.slice();
    setMode('');
    say('');
    if (!keep || drawnPoints.length < 2) { clearDrawing(); return; }
    var form = routeDialog.querySelector('.map-route-form');
    form.elements.points.value = JSON.stringify(drawnPoints.map(function (ll) {
      var at = toPixels(ll);
      return [Math.round(at[0] * 10) / 10, Math.round(at[1] * 10) / 10];
    }));
    form.elements.terrains.value = JSON.stringify(segTerrains);
    form.elements.difficult.value = JSON.stringify(segHard);
    form.elements.layer.value = currentLayer();
    if (routeDialog.showModal) routeDialog.showModal(); else routeDialog.setAttribute('open', '');
  }
  if (routeButton && routeBar) {
    routeButton.addEventListener('click', function () {
      if (mode === 'route') { routeEnd(true); return; }
      clearDrawing();
      segTerrains = []; segHard = [];
      setMode('route');
      routeBar.hidden = false;
      say(words.route_place || '');
    });
    routeBar.querySelector('[data-route-done]').addEventListener('click', function () { routeEnd(true); });
    routeBar.querySelector('[data-route-cancel]').addEventListener('click', function () { routeEnd(false); });
  }
  function routePoint(latlng) {
    addPoint(latlng);
    if (points.length > 1) {
      segTerrains.push(routeBar.querySelector('[data-route-terrain]').value);
      segHard.push(routeBar.querySelector('[data-route-difficult]').checked);
    }
    if (feetPerPx && points.length > 1) say(fill(words.total, { distance: distance(pathFeet(points)) }));
  }

  // -- the layer panel ----------------------------------------------------------------

  var currentKey = 'paravent-map-layer-' + mapId;
  function currentLayer() {
    var id = '';
    try { id = localStorage.getItem(currentKey) || ''; } catch (err) { id = ''; }
    return byId[id] && !byId[id].locked ? id : '';
  }
  var panel = document.getElementById('layers');
  if (panel) {
    var chosen = currentLayer();
    if (chosen) {
      var radio = panel.querySelector('input[name="current-layer"][value="' + chosen + '"]');
      if (radio) radio.checked = true;
    }
    panel.addEventListener('change', function (e) {
      if (e.target.name !== 'current-layer') return;
      try { localStorage.setItem(currentKey, e.target.value); } catch (err) { /* private */ }
    });
    panel.addEventListener('click', function (e) {
      var eye = e.target.closest ? e.target.closest('[data-layer-eye]') : null;
      var lock = e.target.closest ? e.target.closest('[data-layer-lock]') : null;
      var here = e.target.closest ? e.target.closest('[data-layer-zoom-here]') : null;
      if (eye) {
        var which = eye.dataset.layerEye;
        var layer = which === 'grid' ? grid : which === 'trail' ? partyTrail : byId[which];
        layer.shown = !layer.shown;
        eye.setAttribute('aria-pressed', layer.shown ? 'true' : 'false');
        eye.closest('.map-layer').classList.toggle('is-hidden', !layer.shown);
        post(base + '/layers/' + eye.dataset.layerEye + '/shown', { shown: layer.shown ? '1' : '0' });
        if (layer === grid) showGrid();
        if (layer === partyTrail) showTrail();
        showLayers();
        scaleLabels();
      } else if (lock) {
        var locked = byId[lock.dataset.layerLock];
        locked.locked = !locked.locked;
        lock.setAttribute('aria-pressed', locked.locked ? 'true' : 'false');
        var row = lock.closest('.map-layer');
        var current = row.querySelector('input[name="current-layer"]');
        if (current) { current.disabled = locked.locked; if (locked.locked) current.checked = false; }
        post(base + '/layers/' + locked.id + '/lock', { locked: locked.locked ? '1' : '' });
        groups[locked.id].eachLayer(function (m) {
          if (m.options.item) holdStill(m, m.options.item);
        });
      } else if (here) {
        here.form.elements.zoom.value = map.getZoom().toFixed(2);
      }
    });
  }

  // The toolbar's lock (MAPS.md §7): nothing on the map drags or reshapes while it is
  // on, so panning cannot take a pin or a name along; the map itself still pans.
  var mapLock = document.querySelector('[data-map-lock]');
  if (mapLock) {
    mapLock.addEventListener('click', function () {
      var next = !mapLocked;
      post(base + '/lock', { locked: next ? '1' : '' }).then(function (r) {
        if (!r.ok) return;
        mapLocked = next;
        mapLock.setAttribute('aria-pressed', next ? 'true' : 'false');
        mapLock.querySelector('span').textContent = next ? words.map_unlock : words.map_lock;
        Object.keys(groups).forEach(function (id) {
          groups[id].eachLayer(function (m) { if (m.options.item) holdStill(m, m.options.item); });
        });
        if (next && editing) { pointLayer.clearLayers(); editing = null; }
      });
    });
  }

  var focus = el.dataset.focus && markers[el.dataset.focus];
  if (focus) {
    map.setView(focus.getLatLng(), Math.max(map.getZoom(), Z - 2), { animate: false });
    focus.openPopup();
  }

  // The pin tool: a tap, then the dialog with the spot filled in.
  var pinButton = document.querySelector('[data-map-tool="pin"]');
  var pinDialog = document.getElementById('tool-pin');
  if (pinButton) {
    pinButton.addEventListener('click', function () {
      if (mode === 'pin') { setMode(''); say(''); return; }
      clearDrawing();
      setMode('pin');
      pinButton.setAttribute('aria-pressed', 'true');
      say(words.pin_place || '');
    });
  }
  function placePin(latlng) {
    var form = pinDialog && pinDialog.querySelector('.map-pin-form');
    if (!form) return;
    var at = toPixels(latlng);
    form.elements.x.value = at[0].toFixed(1);
    form.elements.y.value = at[1].toFixed(1);
    form.elements.layer.value = currentLayer();
    if (pinDialog.showModal) pinDialog.showModal(); else pinDialog.setAttribute('open', '');
    var filter = form.querySelector('[data-pin-filter]');
    var chosen = pinFor && form.querySelector('input[name="choice"][value="' + CSS.escape(pinFor) + '"]');
    if (chosen) {
      // Opened from its page: it is chosen, the list shows it alone, one press pins it.
      chosen.checked = true;
      showKind(chosen.closest('[data-pin-kind]').dataset.pinKind);
      if (filter) {
        filter.value = el.dataset.pinForName || '';
        filter.dispatchEvent(new Event('input'));
      }
      var submit = form.querySelector('button[type="submit"]');
      if (submit) submit.focus();
      pinFor = '';
    } else {
      // A new place is what a pin most often is: its name has the focus.
      var name = form.querySelector('input[name="place_name"]');
      if (name) name.focus(); else if (filter) filter.focus();
    }
  }
  // The pills narrow the list to a kind ('' all), the filter's words within it.
  function narrowPins() {
    if (!pinDialog) return;
    var list = pinDialog.querySelector('.map-pin-list[data-pin-kind-shown]');
    var kind = list ? list.dataset.pinKindShown : '';
    var box = pinDialog.querySelector('[data-pin-filter]');
    var q = box ? box.value.trim().toLowerCase() : '';
    pinDialog.querySelectorAll('[data-pin-text]').forEach(function (row) {
      row.hidden = (!!kind && row.dataset.pinKind !== kind) || (!!q && row.dataset.pinText.indexOf(q) < 0);
    });
  }
  function showKind(kind) {
    if (!pinDialog) return;
    var list = pinDialog.querySelector('.map-pin-list[data-pin-kind-shown]');
    if (!list) return;
    list.dataset.pinKindShown = kind;
    pinDialog.querySelectorAll('[data-pin-kind-pill]').forEach(function (pill) {
      pill.setAttribute('aria-pressed', String(pill.dataset.pinKindPill === kind));
    });
    narrowPins();
  }
  // Opened to pin something (?pin_for=): the pin tool is on at once.
  var pinFor = el.dataset.pinFor || '';
  if (pinFor && pinButton) {
    clearDrawing();
    setMode('pin');
    say(fill(words.pin_for, { name: el.dataset.pinForName || '' }));
  }
  if (pinDialog) {
    var filter = pinDialog.querySelector('[data-pin-filter]');
    if (filter) filter.addEventListener('input', narrowPins);
    pinDialog.querySelectorAll('[data-pin-kind-pill]').forEach(function (pill) {
      pill.addEventListener('click', function () { showKind(pill.dataset.pinKindPill); });
    });
    narrowPins();
    // Typing a new place's name chooses "new place".
    var newName = pinDialog.querySelector('input[name="place_name"]');
    if (newName) {
      newName.addEventListener('input', function () {
        var radio = pinDialog.querySelector('input[name="choice"][value="new"]');
        if (radio && newName.value.trim()) radio.checked = true;
      });
    }
  }

  // Find on the map: pins, names, roads and the maps lying on it, by name; the one
  // chosen is centred, a pin's card opened (documentation/MAPS.md §6).
  (function () {
  var finder = document.querySelector('[data-map-find]');
  if (finder) {
    var findInput = finder.querySelector('input');
    var findList = finder.querySelector('ul');
    var found = [];
    var middle = function (pts) {
      var p = pts[Math.floor(pts.length / 2)] || [0, 0];
      return p;
    };
    var everything = function () {
      var out = [];
      pins.forEach(function (pin) {
        out.push({ text: shownName(pin) || pin.excerpt || '', kind: (words.kinds || {})[pin.kind] || pin.kind,
          x: pin.x, y: pin.y, marker: markers[pin.id] });
      });
      labels.forEach(function (label) {
        out.push({ text: label.text, kind: words.find_label, x: label.x, y: label.y });
      });
      routes.forEach(function (route) {
        if (!route.name || !route.points.length) return;
        var p = middle(route.points);
        out.push({ text: route.name, kind: words.find_route, x: p[0], y: p[1] });
      });
      frames.forEach(function (frame) {
        out.push({ text: frame.name, kind: words.find_frame,
          x: frame.x + frame.width / 2, y: frame.y + frame.height / 2 });
      });
      return out.filter(function (item) { return item.text; });
    };
    var go = function (item) {
      findList.hidden = true;
      findInput.value = item.text;
      map.setView(toLatLng(item.x, item.y), Math.max(map.getZoom(), Z - 2));
      if (item.marker && map.hasLayer(item.marker)) item.marker.openPopup();
    };
    var list = function () {
      var q = findInput.value.trim().toLowerCase();
      findList.innerHTML = '';
      if (!q) { findList.hidden = true; found = []; return; }
      found = everything().filter(function (item) {
        return item.text.toLowerCase().indexOf(q) >= 0;
      }).slice(0, 12);
      if (!found.length) {
        findList.appendChild(node('li', { 'class': 'map-find-none muted', text: words.find_none }));
      }
      found.forEach(function (item, i) {
        var li = node('li', { role: 'option', 'class': 'map-find-hit', tabindex: '-1' }, [
          node('span', { text: item.text }),
          node('span', { 'class': 'muted', text: item.kind })
        ]);
        li.addEventListener('mousedown', function (e) { e.preventDefault(); go(found[i]); });
        findList.appendChild(li);
      });
      findList.hidden = false;
    };
    findInput.addEventListener('input', list);
    findInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && found.length) { e.preventDefault(); go(found[0]); }
      if (e.key === 'Escape') { findList.hidden = true; }
    });
    findInput.addEventListener('blur', function () { findList.hidden = true; });
    findInput.addEventListener('focus', function () { if (findInput.value.trim()) list(); });
  }
  })();

  // The party tool: a tap, then the dialog with the spot filled in (MAPS.md §8c).
  var partyButton = document.querySelector('[data-map-tool="party"]');
  var partyDialog = document.getElementById('tool-party');
  if (partyButton) {
    partyButton.addEventListener('click', function () {
      if (mode === 'party') { setMode(''); say(''); return; }
      clearDrawing();
      setMode('party');
      say(words.party_place || '');
    });
  }
  function placeParty(latlng) {
    var form = partyDialog && partyDialog.querySelector('.map-party-form');
    if (!form) return;
    var at = toPixels(latlng);
    form.elements.x.value = at[0].toFixed(1);
    form.elements.y.value = at[1].toFixed(1);
    if (partyDialog.showModal) partyDialog.showModal(); else partyDialog.setAttribute('open', '');
    var submit = form.querySelector('button[type="submit"]');
    if (submit) submit.focus();
  }

  // The name tool: a tap, then the dialog, a size filled in that reads well now.
  var labelButton = document.querySelector('[data-map-tool="label"]');
  var labelDialog = document.getElementById('tool-label');
  if (labelButton) {
    labelButton.addEventListener('click', function () {
      if (mode === 'label') { setMode(''); say(''); return; }
      clearDrawing();
      setMode('label');
      say(words.label_place || '');
    });
  }
  function placeLabel(latlng) {
    var form = labelDialog && labelDialog.querySelector('.map-label-form');
    if (!form) return;
    var at = toPixels(latlng);
    form.elements.x.value = at[0].toFixed(1);
    form.elements.y.value = at[1].toFixed(1);
    form.elements.layer.value = currentLayer();
    if (labelDialog.showModal) labelDialog.showModal(); else labelDialog.setAttribute('open', '');
    form.elements.text.focus();
  }

  // The frame tool: choose the map, then its rectangle with two taps.
  var frameButton = document.querySelector('[data-map-tool="frame"]');
  var frameDialog = document.getElementById('tool-frame');
  if (frameButton && frameDialog) {
    frameButton.addEventListener('click', function () {
      if (frameDialog.showModal) frameDialog.showModal(); else frameDialog.setAttribute('open', '');
    });
    frameDialog.addEventListener('click', function (e) {
      var draw = e.target.closest ? e.target.closest('[data-map-frame-draw]') : null;
      if (!draw) return;
      e.preventDefault();
      frameDialog.close();
      clearDrawing();
      setMode('frame');
      say(words.frame_start || '');
    });
  }
  function framed(a, b) {
    var form = frameDialog && frameDialog.querySelector('.map-frame-form');
    if (!form) return;
    var pa = toPixels(a), pb = toPixels(b);
    L.rectangle(L.latLngBounds(a, b), { className: 'map-frame map-frame-new', interactive: false }).addTo(layer);
    form.elements.x1.value = pa[0].toFixed(1);
    form.elements.y1.value = pa[1].toFixed(1);
    form.elements.x2.value = pb[0].toFixed(1);
    form.elements.y2.value = pb[1].toFixed(1);
    var state = form.querySelector('[data-frame-state]');
    if (state) state.textContent = words.frame_drawn || '';
    if (frameDialog.showModal) frameDialog.showModal(); else frameDialog.setAttribute('open', '');
  }

  function tap(latlng) {
    if (mode === 'ruler') {
      addPoint(latlng);
      showRuler();
    } else if (mode === 'line' || mode === 'frame') {
      addPoint(latlng);
      if (points.length === 1) {
        say(mode === 'line' ? words.line_end || '' : words.frame_end || '');
        return;
      }
      var a = points[0], b = points[1], was = mode;
      setMode('');
      say('');
      if (was === 'line') drawn(a, b); else { clearDrawing(); framed(a, b); }
    } else if (mode === 'pin') {
      setMode('');
      say('');
      placePin(latlng);
    } else if (mode === 'label') {
      setMode('');
      say('');
      placeLabel(latlng);
    } else if (mode === 'party') {
      setMode('');
      say('');
      placeParty(latlng);
    } else if (mode === 'route') {
      routePoint(latlng);
    } else if (mode === 'grid') {
      setMode('');
      say('');
      gridPlaced(latlng);
    }
  }
  map.on('click', function (e) { if (!DRAWING[mode]) tap(e.latlng); });

  function follow(latlng) {
    if (!mode || !points.length) return;
    var last = points[points.length - 1];
    if (!trail) {
      trail = L.polyline([last, latlng], { className: 'map-ruler-trail', interactive: false })
        .addTo(layer);
    } else {
      trail.setLatLngs([last, latlng]);
    }
    if (mode === 'ruler') showRuler(latlng);
  }
  map.on('mousemove', function (e) { if (!pressed) follow(e.latlng); });

  // Drawing with the pointer: a press and a release where it was is a tap; a drag
  // draws from where it began (or from the last point of the ruler) to where it ends.
  var pressed = null;
  function at(e) { return map.mouseEventToLatLng(e); }
  el.addEventListener('pointerdown', function (e) {
    if (!DRAWING[mode] || e.button > 0 || !e.isPrimary) return;
    if (e.target.closest && e.target.closest('.leaflet-control')) return;
    pressed = { x: e.clientX, y: e.clientY, latlng: at(e), moved: false };
    if (el.setPointerCapture) el.setPointerCapture(e.pointerId);
    e.stopPropagation();  // a road, pin or name beneath is drawn over, not opened
  }, true);
  el.addEventListener('pointermove', function (e) {
    if (!pressed) return;
    if (Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 6 && !pressed.moved) {
      pressed.moved = true;
      // The drag's start is the first point, unless the ruler already has one.
      var chained = mode === 'ruler' || mode === 'route';
      if (!points.length || !chained) { if (!chained) clearDrawing(); tap(pressed.latlng); }
    }
    if (pressed.moved) follow(at(e));
  }, true);
  function release(e) {
    if (!pressed) return;
    var was = pressed;
    pressed = null;
    if (e.type === 'pointercancel') return;
    if (was.moved && points.length) tap(at(e));
    else if (!was.moved) tap(was.latlng);
  }
  // Listened for before anything on the map can stop them: drawing works over a road,
  // a pin or a name as well as over bare map.
  el.addEventListener('pointerup', release, true);
  el.addEventListener('pointercancel', release, true);

  map.on('dblclick', function () {
    if (mode === 'ruler') endRuler();
    else if (mode === 'route') routeEnd(true);
  });

  // A card moves by its heading, dragged anywhere over the map; it comes back to its
  // place the next time it opens. Only its position changes, never its fields.
  var GRIP = '.leaflet-popup .map-card > .eyebrow, .leaflet-popup .map-card > .map-card-title';
  var held = null;
  el.addEventListener('pointerdown', function (ev) {
    var grip = ev.target.closest && ev.target.closest(GRIP);
    var popup = map._popup;
    if (!grip || ev.button || !popup || !map.hasLayer(popup)) return;
    var offset = L.point(popup.options.offset || [0, 7]);
    if (!popup.homeOffset) popup.homeOffset = offset;
    held = { popup: popup, grip: grip, x: ev.clientX, y: ev.clientY, offset: offset };
    popup.options.autoPan = false;
    grip.setPointerCapture(ev.pointerId);
    ev.preventDefault();
    ev.stopPropagation();
  });
  el.addEventListener('pointermove', function (ev) {
    if (!held) return;
    held.popup.options.offset = held.offset.add([ev.clientX - held.x, ev.clientY - held.y]);
    held.popup._updatePosition();
    held.popup.getElement().classList.add('is-moved');
  });
  function letGo() { held = null; }
  el.addEventListener('pointerup', letGo);
  el.addEventListener('pointercancel', letGo);
  map.on('popupclose', function (e) {
    var popup = e.popup;
    if (popup.homeOffset) {
      popup.options.offset = popup.homeOffset;
      popup.options.autoPan = true;
      popup.homeOffset = null;
      var box = popup.getElement();
      if (box) box.classList.remove('is-moved');
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    // Esc closes an open card first (a modal dialog closes itself).
    if (!document.querySelector('dialog[open]') && map.hasLayer && map._popup && map.hasLayer(map._popup)) {
      map.closePopup();
      return;
    }
    if (!mode) return;
    if (mode === 'ruler') endRuler();
    else if (mode === 'route') routeEnd(false);
    else { setMode(''); clearDrawing(); say(''); }
  });
})();

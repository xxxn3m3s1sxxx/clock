(() => {
  "use strict";
  if (window.KioskCore && window.KioskCore.__loaded) return;

  var ALLOWED_THEMES = { light:1, dark:1, oled:1, amber:1, phosphor:1, blueprint:1, eink:1 };
  var ALLOWED_FONTS = { default:1, mono:1, tech:1, grotesk:1 };
  var ALLOWED_DATE = { "0":1, "1":1, iso:1, short:1 };
  var WD = ['SONNTAG','MONTAG','DIENSTAG','MITTWOCH','DONNERSTAG','FREITAG','SAMSTAG'];
  var MO = ['JANUAR','FEBRUAR','M\u00c4RZ','APRIL','MAI','JUNI','JULI','AUGUST','SEPTEMBER','OKTOBER','NOVEMBER','DEZEMBER'];
  // Default-Reihenfolge der manuellen Navigation (nur echte Seiten).
  var NAV_DEFAULT = [
    'index.html','analog.html','digital.html','lcd.html','nixie.html','odometer.html',
    'segment.html','splitflap.html','matrix.html','balken.html','radar.html','world.html',
    'swiss.html','regulator.html','ring.html','chronometer.html','wortuhr.html','binaer.html',
    'progress.html','studio.html'
  ];
  var NAV_SELECTOR = 'a,button,input,textarea,select,label,option,' +
    '[contenteditable=""],[contenteditable="true"],#kiosk-setup,#kiosk-dbg,[data-kiosk-nav="off"]';

  function qsRaw() { return window.location.search || ""; }
  function readParam(name, def) {
    var re = new RegExp('[?&]' + name + '=([^&]*)');
    var m = re.exec(qsRaw());
    if (!m) return def;
    try { return decodeURIComponent(m[1].replace(/\+/g, ' ')); } catch (e) { return m[1]; }
  }
  function hasFlag(name) { return new RegExp('[?&]' + name + '(=1|=true|&|$)').test(qsRaw()); }
  function numParam(name, def, min, max) {
    var raw = readParam(name, null);
    if (raw === null || raw === '') return def;
    var v = Number(raw);
    if (!isFinite(v)) return def;
    if (typeof min === 'number') v = Math.max(min, v);
    if (typeof max === 'number') v = Math.min(max, v);
    return v;
  }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function parseConfig() {
    var theme = readParam('theme', 'light');
    if (!ALLOWED_THEMES[theme]) theme = 'light';
    var font = readParam('font', 'default');
    if (!ALLOWED_FONTS[font]) font = 'default';
    var date = readParam('date', '1');
    if (!ALLOWED_DATE[date]) date = '1';
    var tz = readParam('tz', '');
    if (!tz) {
      try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch (e) { tz = 'UTC'; }
    }
    var src = readParam('src', '') === 'local' ? 'local' : 'github';
    var modes = (readParam('modes', '') || '').split(',').map(function(s){ return s.trim(); }).filter(Boolean);
    return {
      theme: theme,
      font: font,
      sec: readParam('sec', '1') === '0' ? 0 : 1,
      date: date,
      h12: hasFlag('h12') ? 1 : 0,
      tz: tz,
      burnin: hasFlag('burnin') ? 1 : 0,
      cycle: numParam('cycle', 0, 0, 86400),
      modes: modes,
      scale: clamp(numParam('scale', 1, 0.1, 5), 0.1, 5),
      ox: clamp(numParam('ox', 0, -50, 50), -50, 50),
      oy: clamp(numParam('oy', 0, -50, 50), -50, 50),
      anchor: readParam('anchor', 'center'),
      vanchor: readParam('vanchor', 'middle'),
      setup: hasFlag('setup'),
      debug: hasFlag('debug'),
      nav: readParam('nav', '1') !== '0',
      src: src
    };
  }

  var config = parseConfig();
  var offsetMs = 0;
  var rttMs = -1;
  var srcStatus = config.src === 'local' ? 'local' : 'github?';
  var lastSyncOk = false;
  var lastSyncAt = 0;
  var lastSecond = -1;
  var lastMinute = -1;
  var lastDay = -1;
  var rafId = 0;
  var wakeLock = null;
  var cursorTimer = 0;

  function emit(name, detail) {
    try { window.dispatchEvent(new CustomEvent(name, { detail: detail })); } catch (e) {}
  }

  function applyTheme() {
    var root = document.documentElement;
    root.setAttribute('data-theme', config.theme);
    if (config.font && config.font !== 'default') root.setAttribute('data-font', config.font);
    else root.removeAttribute('data-font');
    root.style.setProperty('--kiosk-scale', String(config.scale));
    // ox/oy sind laut README Prozent der Fensterbreite/-hoehe, nicht Pixel.
    // vw/vh macht sie auf allen Seiten (auch den transform-basierten) einheitlich.
    root.style.setProperty('--kiosk-ox', String(config.ox) + 'vw');
    root.style.setProperty('--kiosk-oy', String(config.oy) + 'vh');
    // keep legacy --user-scale compat
    root.style.setProperty('--user-scale', String(config.scale));
  }

  function getNowMs() { return Date.now() + offsetMs; }

  function partsFor(ms) {
    // Use Intl for tz correctness; fallback to local Date
    var d = new Date(ms);
    var h24 = d.getHours(), mi = d.getMinutes(), se = d.getSeconds(), day = d.getDay(), date = d.getDate(), month = d.getMonth(), year = d.getFullYear();
    try {
      var fmt = new Intl.DateTimeFormat('en-GB', {
        timeZone: config.tz,
        hour12: false,
        weekday: 'short',
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit'
      });
      var parts = fmt.formatToParts(d);
      var map = {};
      for (var i=0;i<parts.length;i++) map[parts[i].type] = parts[i].value;
      h24 = parseInt(map.hour, 10); if (h24 === 24) h24 = 0;
      mi = parseInt(map.minute, 10);
      se = parseInt(map.second, 10);
      date = parseInt(map.day, 10);
      month = parseInt(map.month, 10) - 1;
      year = parseInt(map.year, 10);
      var wdMap = { Sun:0, Mon:1, Tue:2, Wed:3, Thu:4, Fri:5, Sat:6 };
      if (map.weekday && wdMap[map.weekday] !== undefined) day = wdMap[map.weekday];
    } catch (e) { /* fallback local */ }
    var h12 = h24 % 12; if (h12 === 0) h12 = 12;
    var ampm = h24 < 12 ? 'AM' : 'PM';
    return { ms: ms, dateObj: d, hours24: h24, hours12: h12, ampm: ampm, minutes: mi, seconds: se, day: day, date: date, month: month, year: year };
  }

  function formatDate(p) {
    if (config.date === '0') return '';
    if (config.date === 'iso') return p.year + '-' + pad2(p.month+1) + '-' + pad2(p.date);
    if (config.date === 'short') return pad2(p.date) + '.' + pad2(p.month+1) + '.' + p.year;
    return WD[p.day] + ', ' + p.date + '. ' + MO[p.month] + ' ' + p.year;
  }

  function formatTime(p) {
    var h = config.h12 ? p.hours12 : p.hours24;
    var base = pad2(h) + ':' + pad2(p.minutes);
    if (config.sec) base += ':' + pad2(p.seconds);
    return base;
  }

  function parseHeaderDate(header) {
    if (!header) return null;
    var parts = String(header).split(' ');
    if (parts.length < 5) return null;
    var months = { Jan:0, Feb:1, Mar:2, Apr:3, May:4, Jun:5, Jul:6, Aug:7, Sep:8, Oct:9, Nov:10, Dec:11 };
    var mon = months[parts[2]];
    var day = parseInt(parts[1], 10);
    var year = parseInt(parts[3], 10);
    var tm = (parts[4] || '').split(':');
    if (mon === undefined || !tm || tm.length < 3) return null;
    return Date.UTC(year, mon, day, parseInt(tm[0],10), parseInt(tm[1],10), parseInt(tm[2],10));
  }

  function syncTime() {
    if (config.src === 'local') { srcStatus = 'local'; return Promise.resolve(); }
    if (typeof fetch !== 'function') { srcStatus = lastSyncOk ? 'github(cached)' : 'local(fallback)'; return Promise.resolve(); }
    var t0 = Date.now();
    return fetch(window.location.href, { method: 'HEAD', cache: 'no-store' }).then(function (r) {
      var t1 = Date.now();
      var header = null;
      try { header = r.headers.get('Date'); } catch(eh) { header = null; }
      var serverMs = parseHeaderDate(header);
      rttMs = t1 - t0;
      if (serverMs === null) throw new Error('no Date header');
      offsetMs = (serverMs + Math.round(rttMs / 2)) - t1;
      srcStatus = 'github';
      lastSyncOk = true;
      lastSyncAt = Date.now();
    }).catch(function () {
      // keep previous offset; never throw unhandled
      srcStatus = lastSyncOk ? 'github(cached)' : 'local(fallback)';
    });
  }

  function applyBurnIn(nowMs) {
    if (!config.burnin) {
      document.documentElement.style.setProperty('--burnin-x', '0px');
      document.documentElement.style.setProperty('--burnin-y', '0px');
      return;
    }
    var period = 10 * 60 * 1000;
    var step = Math.floor((nowMs % period) / (period / 5)); // 0..4
    var xs = [0, 2, 0, -2, 0];
    var ys = [0, 1, -2, 1, 0];
    document.documentElement.style.setProperty('--burnin-x', xs[step] + 'px');
    document.documentElement.style.setProperty('--burnin-y', ys[step] + 'px');
  }

  function tick(force) {
    var nowMs = getNowMs();
    var p = partsFor(nowMs);
    var secChanged = (p.seconds !== lastSecond) || !!force;
    var minChanged = (p.minutes !== lastMinute) || !!force;
    var dayChanged = (p.day !== lastDay) || !!force;
    lastSecond = p.seconds;
    lastMinute = p.minutes;
    lastDay = p.day;
    if (minChanged) applyBurnIn(nowMs);
    var detail = {
      nowMs: nowMs,
      hours24: p.hours24,
      hours12: p.hours12,
      ampm: p.ampm,
      minutes: p.minutes,
      seconds: p.seconds,
      ms: nowMs % 1000,
      day: p.day,
      date: p.date,
      month: p.month,
      year: p.year,
      timeText: formatTime(p),
      dateText: formatDate(p),
      formattedDate: formatDate(p),
      secondChanged: secChanged,
      minuteChanged: minChanged,
      config: config,
      srcStatus: srcStatus,
      offsetMs: offsetMs,
      rttMs: rttMs
    };
    emit('kiosk:tick', detail);
    updateDebug(detail);
  }

  function loop() {
    rafId = window.requestAnimationFrame(loop);
    tick(false);
  }

  // Wake Lock
  function acquireWakeLock() {
    try {
      if (!('wakeLock' in navigator) || !navigator.wakeLock || !navigator.wakeLock.request) return;
      if (document.visibilityState !== 'visible') return;
      navigator.wakeLock.request('screen').then(function(lock) {
        wakeLock = lock;
        try { wakeLock.addEventListener('release', function(){ wakeLock = null; }); } catch(e) {}
      }).catch(function(){ /* ignore */ });
    } catch(e) {}
  }

  // Cursor auto-hide
  function showCursor() {
    try { document.documentElement.classList.remove('kiosk-cursor-hidden'); } catch(e) {}
    if (cursorTimer) { clearTimeout(cursorTimer); cursorTimer = 0; }
    cursorTimer = setTimeout(function(){
      try { document.documentElement.classList.add('kiosk-cursor-hidden'); } catch(e) {}
    }, 3000);
  }

  function onVisibility() {
    if (document.visibilityState === 'visible') {
      acquireWakeLock();
      // immediate recompute without catch-up animation
      tick(true);
      emit('kiosk:visible', { nowMs: getNowMs(), config: config });
    }
  }

  // Cycle controller
  function setupCycle() {
    if (!config.cycle || config.cycle < 5 || !config.modes || !config.modes.length) return;
    var current = (window.location.pathname.split('/').pop() || 'index.html').toLowerCase();
    var modes = config.modes.map(function(m){
      m = String(m).toLowerCase().trim();
      if (!m) return '';
      if (m.indexOf('.html') === -1) m = m + '.html';
      return m;
    }).filter(Boolean);
    if (!modes.length) return;
    var idx = modes.indexOf(current);
    var next = modes[(idx >= 0 ? idx + 1 : 0) % modes.length];
    if (!next || next === current) return;
    setTimeout(function(){
      try {
        var u = new URL(window.location.href);
        var name = next.replace(/\.html$/i,'');
        u.pathname = u.pathname.replace(/[^\/]*$/, next);
        u.searchParams.delete('setup'); // do not carry setup
        // keep all other params
        window.location.replace(u.toString());
      } catch(e) {}
    }, config.cycle * 1000);
  }

  // Manual navigation: Pfeiltasten, Swipe (Pointer) und Klick auf die Seitenraender.
  // Immer aktiv; ?nav=0 schaltet sie ab. Bei ?setup=1 bleibt sie aus, weil die
  // Seiten dort die Pfeiltasten zum Verschieben der Uhr nutzen.
  var navAt = 0;
  var navPtr = null;
  var navSwipeAt = 0;

  function navOrder() {
    var list = (config.modes && config.modes.length) ? config.modes : NAV_DEFAULT;
    var out = [];
    for (var i = 0; i < list.length; i++) {
      var m = String(list[i]).toLowerCase().trim();
      if (!m) continue;
      if (m.indexOf('.html') === -1) m += '.html';
      if (out.indexOf(m) === -1) out.push(m);
    }
    return out;
  }
  function currentPage() {
    return (window.location.pathname.split('/').pop() || 'index.html').toLowerCase();
  }
  function navBlocked(target) {
    if (!config.nav || config.setup) return true;
    if (target && target.closest && target.closest(NAV_SELECTOR)) return true;
    return false;
  }
  function navigate(dir) {
    if (navBlocked(null)) return;
    var now = Date.now();
    if (now - navAt < 350) return;
    var order = navOrder();
    if (order.length < 2) return;
    var cur = currentPage();
    var idx = order.indexOf(cur);
    var next;
    if (idx === -1) next = dir > 0 ? order[0] : order[order.length - 1];
    else next = order[(idx + (dir > 0 ? 1 : order.length - 1)) % order.length];
    if (!next || next === cur) return;
    navAt = now;
    try {
      var u = new URL(window.location.href);
      u.pathname = u.pathname.replace(/[^\/]*$/, next);
      u.searchParams.delete('setup'); // Einricht-Modus nie mitnehmen
      window.location.replace(u.toString());
    } catch (e) {}
  }
  function onNavKey(e) {
    if (e.defaultPrevented || e.repeat) return;
    if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
    var key = e.key;
    if (key !== 'ArrowLeft' && key !== 'ArrowRight') return;
    if (navBlocked(e.target)) return;
    e.preventDefault();
    navigate(key === 'ArrowRight' ? 1 : -1);
  }
  function onNavPointerDown(e) {
    if (e.button !== undefined && e.button !== 0) return;
    if (navPtr) { navPtr = null; return; } // zweiter Finger/Pointer bricht die Geste ab
    if (navBlocked(e.target)) return;
    navPtr = { id: e.pointerId, x: e.clientX, y: e.clientY, t: Date.now() };
  }
  function onNavPointerUp(e) {
    var p = navPtr;
    navPtr = null;
    if (!p || p.id !== e.pointerId) return;
    var dx = e.clientX - p.x;
    var dy = e.clientY - p.y;
    if (Date.now() - p.t > 700) return;
    var vw = window.innerWidth || 0, vh = window.innerHeight || 0;
    var threshold = Math.max(55, Math.min(100, Math.min(vw, vh) * 0.12));
    if (Math.abs(dx) < threshold) return;
    if (Math.abs(dx) < Math.abs(dy) * 1.4) return;
    navSwipeAt = Date.now();
    try { var sel = window.getSelection && window.getSelection(); if (sel && sel.removeAllRanges) sel.removeAllRanges(); } catch (err) {}
    navigate(dx < 0 ? 1 : -1);
  }
  function onNavPointerCancel() { navPtr = null; }
  function onNavClick(e) {
    if (e.defaultPrevented) return;
    if (Date.now() - navSwipeAt < 600) return; // Klick direkt nach Swipe schlucken
    if (navBlocked(e.target)) return;
    var vw = window.innerWidth || document.documentElement.clientWidth || 0;
    if (!vw || typeof e.clientX !== 'number') return;
    if (e.clientX <= vw * 0.18) navigate(-1);
    else if (e.clientX >= vw * 0.82) navigate(1);
  }
  function setupNav() {
    if (!config.nav || config.setup) return;
    document.addEventListener('keydown', onNavKey, false);
    document.addEventListener('pointerdown', onNavPointerDown, { passive: true });
    document.addEventListener('pointerup', onNavPointerUp, false);
    document.addEventListener('pointercancel', onNavPointerCancel, { passive: true });
    document.addEventListener('click', onNavClick, false);
  }

  // Debug overlay
  var dbgEl = null;
  function ensureDbg() {
    if (!config.debug) return null;
    if (dbgEl) return dbgEl;
    dbgEl = document.getElementById('kiosk-dbg');
    if (!dbgEl) {
      dbgEl = document.createElement('div');
      dbgEl.id = 'kiosk-dbg';
      document.body.appendChild(dbgEl);
    }
    dbgEl.style.display = 'block';
    return dbgEl;
  }
  function updateDebug(detail) {
    var el = ensureDbg();
    if (!el) return;
    el.textContent =
      'src=' + detail.srcStatus +
      ' tz=' + config.tz +
      ' off=' + detail.offsetMs + 'ms rtt=' + detail.rttMs + 'ms' +
      '\n' + detail.timeText + ' ' + detail.dateText +
      ' theme=' + config.theme + ' font=' + config.font +
      ' sec=' + config.sec + ' date=' + config.date +
      ' h12=' + config.h12 + ' burnin=' + config.burnin;
  }

  // Setup overlay (minimal, extensible)
  function ensureSetup() {
    if (!config.setup) return;
    var el = document.getElementById('kiosk-setup') || document.getElementById('setup');
    if (!el) {
      el = document.createElement('div');
      el.id = 'kiosk-setup';
      el.setAttribute('data-kiosk-setup','1');
      document.body.appendChild(el);
      el.style.display = 'block';
      renderSetup(el);
      return;
    }
    // Don't hijack page-specific setup overlays (they may have keyboard controls/renderers)
    if (el.getAttribute('data-kiosk-setup') !== '1') {
      el.style.display = 'block';
      return;
    }
    el.style.display = 'block';
    renderSetup(el);
  }
  function buildUrl(overrides) {
    try {
      var u = new URL(window.location.href);
      Object.keys(overrides || {}).forEach(function(k){
        var v = overrides[k];
        if (v === null || v === undefined || v === '') u.searchParams.delete(k);
        else u.searchParams.set(k, String(v));
      });
      u.searchParams.delete('setup');
      return u.toString();
    } catch(e) { return window.location.href; }
  }
  function renderSetup(el) {
    var clean = buildUrl({});
    var html = '';
    html += 'Kiosk Setup (keine URL-Persistenz ohne Copy)\n';
    html += 'theme=' + config.theme + ' font=' + config.font + ' sec=' + config.sec + ' date=' + config.date + ' h12=' + config.h12 + ' tz=' + config.tz + ' burnin=' + config.burnin + '\n';
    html += 'scale=' + config.scale + ' ox=' + config.ox + ' oy=' + config.oy + ' anchor=' + config.anchor + ' vanchor=' + config.vanchor + ' src=' + config.src + '\n';
    html += 'cycle=' + config.cycle + ' modes=' + (config.modes||[]).join(',') + '\n\n';
    html += '<button id="kiosk-copy-url" style="font:inherit;padding:4px 8px;margin-right:8px">Copy Clean Kiosk URL</button>';
    html += '<span id="kiosk-copy-status" style="opacity:.8"></span>\n';
    html += '<span style="opacity:.8">' + clean.replace(/&/g,'&amp;').replace(/</g,'&lt;') + '</span>';
    el.innerHTML = html;
    var btn = document.getElementById('kiosk-copy-url');
    if (btn) btn.onclick = function(){
      var status = document.getElementById('kiosk-copy-status');
      function done(ok){ if(status) status.textContent = ok ? 'copied' : 'copy failed'; }
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(clean).then(function(){ done(true); }).catch(function(){ fallbackCopy(clean, done); });
        } else { fallbackCopy(clean, done); }
      } catch(e) { fallbackCopy(clean, done); }
    };
  }
  function fallbackCopy(text, cb) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.style.position='fixed'; ta.style.left='-9999px';
      document.body.appendChild(ta); ta.focus(); ta.select();
      var ok = false; try { ok = document.execCommand('copy'); } catch(e) {}
      document.body.removeChild(ta);
      cb(ok);
    } catch(e) { cb(false); }
  }

  // Anchor/vanchor fuer Seiten, die die gemeinsame .kiosk-stage-Klasse nutzen
  // (z. B. wortuhr.html). Seiten mit eigener fit()-Logik positionieren selbst.
  function positionStages() {
    var stages = document.querySelectorAll('.kiosk-stage');
    if (!stages.length) return;
    var vw = window.innerWidth || document.documentElement.clientWidth || 800;
    var vh = window.innerHeight || document.documentElement.clientHeight || 600;
    for (var i = 0; i < stages.length; i++) {
      var el = stages[i];
      el.style.setProperty('--kiosk-anchor-x', '0px');
      el.style.setProperty('--kiosk-anchor-y', '0px');
      var r = el.getBoundingClientRect();
      var dx = 0, dy = 0;
      if (config.anchor === 'left') dx = vw * 0.025 - (vw - r.width) / 2;
      else if (config.anchor === 'right') dx = (vw - r.width - vw * 0.025) - (vw - r.width) / 2;
      if (config.vanchor === 'top') dy = vh * 0.02 - (vh - r.height) / 2;
      else if (config.vanchor === 'bottom') dy = (vh - r.height - vh * 0.02) - (vh - r.height) / 2;
      // Rand-Clamp: bei fast randfuellenden Stages ist der 2.5%-Rand nicht
      // einhaltbar - dann an die Kante andocken statt aus dem Viewport schieben.
      var maxDx = Math.max(0, (vw - r.width) / 2), maxDy = Math.max(0, (vh - r.height) / 2);
      if (dx > maxDx) dx = maxDx; if (dx < -maxDx) dx = -maxDx;
      if (dy > maxDy) dy = maxDy; if (dy < -maxDy) dy = -maxDy;
      el.style.setProperty('--kiosk-anchor-x', dx.toFixed(1) + 'px');
      el.style.setProperty('--kiosk-anchor-y', dy.toFixed(1) + 'px');
    }
  }

  function init() {
    applyTheme();
    ensureSetup();
    ensureDbg();
    emit('kiosk:config', { config: config });
    showCursor();
    document.addEventListener('pointermove', showCursor, { passive: true });
    document.addEventListener('keydown', showCursor, false);
    document.addEventListener('visibilitychange', onVisibility, false);
    acquireWakeLock();
    setupNav();
    setupCycle();
    syncTime().then(function(){ tick(true); });
    // resync every 5 minutes
    setInterval(function(){ syncTime(); }, 5 * 60 * 1000);
    // anchor/vanchor for .kiosk-stage pages (after layout settles)
    positionStages();
    setTimeout(positionStages, 100);
    setTimeout(positionStages, 500);
    window.addEventListener('resize', positionStages);
    window.addEventListener('orientationchange', function(){ setTimeout(positionStages, 150); });
    // start RAF loop (for sub-second clocks / smooth updates)
    loop();
  }

  var api = {
    __loaded: true,
    config: config,
    getNowMs: getNowMs,
    getOffsetMs: function(){ return offsetMs; },
    getSourceStatus: function(){ return srcStatus; },
    formatDate: formatDate,
    formatTime: formatTime,
    syncTime: syncTime,
    partsFor: partsFor,
    navigate: function(dir){ navigate(dir > 0 ? 1 : -1); }
  };
  window.KioskCore = api;

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

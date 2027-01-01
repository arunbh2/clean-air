/* Site search (search.html only). Loads search-index.json once and ranks pages and claims in the browser.
   Nothing typed here leaves the reader's device. */
(function () {
  'use strict';
  var form = document.querySelector('[data-search-form]');
  if (!form) return;
  var input = form.querySelector('input[name=q]');
  var status = document.querySelector('[data-search-status]');
  var out = document.querySelector('[data-search-results]');
  var tips = document.querySelector('[data-search-tips]');
  var index = null, loading = null, timer = null;

  function norm(s) { return (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  function stem(w) { return w.length > 4 ? w.replace(/(ies|es|s)$/, function (m) { return m === 'ies' ? 'y' : ''; }) : w; }
  var STOP = { the: 1, and: 1, of: 1, in: 1, on: 1, a: 1, an: 1, to: 1, for: 1, is: 1, by: 1, with: 1 };
  function terms(q) { return norm(q).split(/[^a-z0-9.%]+/).filter(function (w) { return w && !STOP[w]; }).map(stem); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function mark(text, ts) {
    var h = esc(text);
    ts.forEach(function (t) { if (t.length < 2) return; h = h.replace(new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[a-z]*)', 'gi'), '<mark>$1</mark>'); });
    return h;
  }
  function load() {
    if (!loading) loading = fetch('search-index.json').then(function (r) { return r.json(); }).then(function (d) {
      d.pages.forEach(function (p) { p._t = norm(p.t); p._d = norm(p.d + ' ' + p.s); });
      d.claims.forEach(function (c) { c._t = norm(c.id + ' ' + c.t + ' ' + c.g + ' ' + c.p); });
      index = d; return d;
    });
    return loading;
  }
  function score(ts, title, body) {
    var s = 0;
    for (var i = 0; i < ts.length; i++) {
      var inT = title.indexOf(ts[i]) > -1, inB = body.indexOf(ts[i]) > -1;
      if (!inT && !inB) return 0;
      s += (inT ? 6 : 0) + (inB ? 1 : 0) + (new RegExp('\\b' + ts[i]).test(title) ? 3 : 0);
    }
    return s;
  }
  function run(q) {
    var ts = terms(q);
    tips.hidden = ts.length > 0;
    if (!ts.length) { out.innerHTML = ''; status.textContent = ''; return; }
    var idq = /^c\d{3}$/i.test(q.trim()) ? q.trim().toUpperCase() : null;
    var pages = index.pages.map(function (p) { var v = score(ts, p._t, p._d); if (v) { if (/(^|\/)index\.html$/.test(p.u)) v += 4; if (/^method\b/.test(p._t)) v -= 4; } return [Math.max(v, v ? 1 : 0), p]; }).filter(function (x) { return x[0]; })
      .sort(function (a, b) { return b[0] - a[0] || a[1].t.length - b[1].t.length; }).slice(0, 12);
    var claims = index.claims.map(function (c) { return [c.id === idq ? 99 : score(ts, '', c._t), c]; }).filter(function (x) { return x[0]; })
      .sort(function (a, b) { return b[0] - a[0]; }).slice(0, 15);
    status.textContent = pages.length + claims.length ? pages.length + ' pages and ' + claims.length + ' claims match \u201c' + q.trim() + '\u201d.' : 'Nothing matches \u201c' + q.trim() + '\u201d. Try fewer or different words.';
    var h = '';
    if (pages.length) {
      h += '<h2>Pages</h2><ol class="sr-list">';
      pages.forEach(function (x) { var p = x[1]; h += '<li><p class="sr-sec sans">' + esc(p.s || 'Clean Air') + '</p><a class="sr-title" href="' + esc(p.u) + '">' + mark(p.t, ts) + '</a>' + (p.d ? '<p class="sr-desc">' + mark(p.d, ts) + '</p>' : '') + '</li>'; });
      h += '</ol>';
    }
    if (claims.length) {
      h += '<h2>Claims</h2><ol class="sr-list">';
      claims.forEach(function (x) { var c = x[1]; h += '<li><p class="sr-sec sans"><a href="evidence/claims.html#' + esc(c.id) + '">' + esc(c.id) + '</a>' + (c.g ? ' \u00b7 ' + esc(c.g) : '') + (c.p ? ' \u00b7 ' + esc(c.p) : '') + '</p><p class="sr-claim">' + mark(c.t, ts) + '</p></li>'; });
      h += '</ol>';
    }
    out.innerHTML = h;
  }
  function go() {
    var q = input.value;
    if (history.replaceState) history.replaceState(null, '', q.trim() ? '?q=' + encodeURIComponent(q.trim()) : location.pathname);
    if (!q.trim()) { run(''); return; }
    status.textContent = 'Searching\u2026';
    load().then(function () { run(q); }, function () { status.textContent = 'The search index could not be loaded.'; });
  }
  var q0 = new URLSearchParams(location.search).get('q') || '';
  input.value = q0;
  form.addEventListener('submit', function (e) { e.preventDefault(); go(); });
  input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(go, 160); });
  if (q0) go(); else input.focus();
})();

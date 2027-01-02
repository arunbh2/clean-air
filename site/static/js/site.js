// Progressive enhancement: filters and print button. Content is fully usable without JavaScript.
document.querySelectorAll('[data-filter-for]').forEach(function (box) {
  var target = document.getElementById(box.getAttribute('data-filter-for'));
  if (!target) return;
  var items = target.tagName === 'TABLE' ? target.querySelectorAll('tbody tr') : target.children;
  var count = document.getElementById(box.getAttribute('data-filter-for') + '-count');
  box.hidden = false;
  function apply() {
    var shown = 0;
    Array.prototype.forEach.call(items, function (el) {
      var ok = true;
      box.querySelectorAll('select').forEach(function (s) {
        var v = s.value, key = s.getAttribute('data-key'), have = el.getAttribute('data-' + key) || '';
        if (v && have.indexOf(v) === -1) ok = false;
      });
      el.hidden = !ok; if (ok) shown++;
    });
    if (count) count.textContent = 'Showing ' + shown + ' of ' + items.length;
  }
  box.addEventListener('change', apply); apply();
});
document.querySelectorAll('[data-print]').forEach(function (b) { b.addEventListener('click', function () { window.print(); }); });
// Compare up to three interventions: toggles table columns; without JS three defaults show.
(function () {
  var box = document.querySelector('[data-compare]');
  if (!box) return;
  box.hidden = false;
  var status = document.getElementById('compare-status');
  function apply() {
    var picked = Array.prototype.filter.call(box.querySelectorAll('input'), function (i) { return i.checked; }).map(function (i) { return i.value; });
    document.querySelectorAll('#compare-table [data-col]').forEach(function (c) { c.hidden = picked.indexOf(c.getAttribute('data-col')) === -1; });
    box.querySelectorAll('input').forEach(function (i) { i.disabled = !i.checked && picked.length >= 3; });
    if (status) status.textContent = 'Comparing ' + picked.length + ' of up to 3';
  }
  box.addEventListener('change', apply); apply();
})();
// Open a closed <details> when a link targets something inside it (keeps old #anchors working).
(function () {
  function openFor(hash) {
    if (!hash || hash.length < 2) return;
    var el = document.getElementById(decodeURIComponent(hash.slice(1)));
    if (!el) return;
    for (var p = el.parentElement; p; p = p.parentElement) if (p.tagName === 'DETAILS') p.open = true;
    el.scrollIntoView();
  }
  openFor(location.hash); window.addEventListener('hashchange', function () { openFor(location.hash); });
})();
// Organisations explorer: search, filters, presets, chunked display. Without JS every card is listed.
(function () {
  var form = document.querySelector('[data-explorer]');
  var list = document.getElementById('org-list');
  if (!form || !list) return;
  form.hidden = false;
  var mf = form.querySelector('[data-more-filters]'); if (mf && window.innerWidth >= 768) mf.open = true;
  var cards = Array.prototype.slice.call(list.children), PAGE = window.innerWidth < 600 ? 10 : 24, limit = PAGE;
  var q = form.querySelector('[data-q]'), sels = form.querySelectorAll('select[data-f]');
  var count = document.getElementById('ex-count'), active = document.getElementById('ex-active');
  var more = document.getElementById('ex-more'), none = document.getElementById('ex-none');
  var presetCat = '';
  function match(card) {
    var text = q.value.trim().toLowerCase();
    if (text && card.getAttribute('data-search').indexOf(text) === -1) return false;
    if (presetCat && presetCat.split('|').indexOf(card.getAttribute('data-category')) === -1) return false;
    for (var i = 0; i < sels.length; i++) {
      var v = sels[i].value, k = sels[i].getAttribute('data-f'); if (!v) continue;
      var have = card.getAttribute('data-' + k) || '';
      var parts = k === 'domain' || k === 'fn' ? have.split('|') : have.split(' ');
      if (k === 'funding' || k === 'status' || k === 'ev' || k === 'category') parts = [have];
      if (parts.indexOf(v) === -1) return false;
    }
    return true;
  }
  function apply(resetLimit) {
    if (resetLimit) limit = PAGE;
    var hits = cards.filter(match);
    cards.forEach(function (c) { c.hidden = true; });
    hits.slice(0, limit).forEach(function (c) { c.hidden = false; });
    count.textContent = hits.length + ' of ' + cards.length + ' organisations match' + (hits.length > limit ? ' (showing ' + limit + ')' : '');
    more.hidden = hits.length <= limit;
    none.hidden = hits.length !== 0;
    var labels = [];
    if (presetCat) labels.push(document.querySelector('[data-preset-id].on strong').textContent);
    if (q.value.trim()) labels.push('Search: "' + q.value.trim() + '"');
    sels.forEach(function (s) { if (s.value) labels.push(s.parentNode.firstChild.textContent.trim() + ': ' + s.options[s.selectedIndex].text); });
    active.textContent = labels.length ? 'Active: ' + labels.join(' · ') : '';
  }
  form.addEventListener('input', function () { apply(true); });
  form.addEventListener('change', function () { apply(true); });
  more.addEventListener('click', function () { limit += PAGE; apply(false); });
  form.querySelector('[data-clear]').addEventListener('click', function () {
    q.value = ''; sels.forEach(function (s) { s.value = ''; }); presetCat = '';
    document.querySelectorAll('[data-preset-id]').forEach(function (p) { p.classList.remove('on'); p.setAttribute('aria-pressed', 'false'); });
    apply(true); q.focus();
  });
  document.querySelectorAll('[data-preset]').forEach(function (p) {
    p.setAttribute('role', 'button'); p.setAttribute('aria-pressed', 'false');
    p.addEventListener('click', function (e) {
      if (p.getAttribute('data-preset-id') === 'money') return; // follows the link to the funding page
      e.preventDefault();
      var on = !p.classList.contains('on');
      document.querySelectorAll('[data-preset-id]').forEach(function (x) { x.classList.remove('on'); x.setAttribute('aria-pressed', 'false'); });
      presetCat = on ? p.getAttribute('data-preset') : '';
      if (on) { p.classList.add('on'); p.setAttribute('aria-pressed', 'true'); }
      apply(true);
      document.getElementById('explorer').scrollIntoView();
      count.focus && count.setAttribute('tabindex', '-1');
    });
    p.addEventListener('keydown', function (e) { if (e.key === ' ') { e.preventDefault(); p.click(); } });
  });
  apply(true);
})();
// Latest signals: search and filters over the static list; refresh-delay check. Without JS every record is listed.
(function () {
  var box = document.querySelector('.sig-refresh');
  if (box) {
    var t = Date.parse(box.getAttribute('data-refreshed') || ''), h = +box.getAttribute('data-stale-hours') || 36;
    var d = box.querySelector('.sig-delay');
    if (d && (!t || Date.now() - t > h * 3600000)) d.hidden = false;
  }
  var form = document.querySelector('[data-sig-filter]');
  if (!form) return;
  var id = form.getAttribute('data-sig-filter'), list = document.getElementById(id);
  var items = Array.prototype.slice.call(list.children), q = form.querySelector('[data-q]');
  var sels = form.querySelectorAll('select[data-f]'), count = document.getElementById(id + '-count'), none = document.getElementById(id + '-none');
  form.hidden = false;
  function apply() {
    var text = q.value.trim().toLowerCase(), shown = 0;
    items.forEach(function (el) {
      var ok = !text || (el.getAttribute('data-search') || '').indexOf(text) !== -1;
      sels.forEach(function (s) { if (ok && s.value && (el.getAttribute('data-' + s.getAttribute('data-f')) || '').split(' ').indexOf(s.value) === -1) ok = false; });
      el.hidden = !ok; if (ok) shown++;
    });
    count.textContent = shown + ' of ' + items.length + ' records shown';
    none.hidden = shown !== 0;
  }
  form.addEventListener('input', apply); form.addEventListener('change', apply);
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  form.querySelector('[data-clear]').addEventListener('click', function () { q.value = ''; sels.forEach(function (s) { s.value = ''; }); apply(); q.focus(); });
})();
(function () {
  // Glossary: progressive search over terms and their approved other names. Without JavaScript every term is listed.
  var form = document.querySelector('[data-gl-filter]');
  if (!form) return;
  var id = form.getAttribute('data-gl-filter'), list = document.getElementById(id);
  var items = Array.prototype.slice.call(list.children), q = form.querySelector('[data-q]'), sel = form.querySelector('select[data-f]');
  var count = document.getElementById(id + '-count'), none = document.getElementById(id + '-none');
  function key(s) { return (s || '').normalize('NFKC').toLowerCase().replace(/[µμ]/g, 'u').replace(/[^a-z0-9]+/g, ''); }
  form.hidden = false;
  function apply() {
    var text = key(q.value), g = sel.value, shown = 0;
    items.forEach(function (el) {
      var ok = (!text || key(el.getAttribute('data-search')).indexOf(text) !== -1) && (!g || el.getAttribute('data-group') === g);
      el.hidden = !ok; if (ok) shown++;
    });
    count.textContent = shown + ' of ' + items.length + ' terms shown';
    none.hidden = shown !== 0;
  }
  function clear() { q.value = ''; sel.value = ''; apply(); }
  function reveal() {
    var h = decodeURIComponent(location.hash.slice(1)), t = h && document.getElementById(h);
    if (t && t.closest && t.closest('#' + id) && t.closest('[hidden]')) { clear(); t.scrollIntoView(); }
  }
  form.addEventListener('input', apply); form.addEventListener('change', apply);
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  form.querySelector('[data-clear]').addEventListener('click', function () { clear(); q.focus(); });
  window.addEventListener('hashchange', reveal);
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a) { var t = document.getElementById(decodeURIComponent(a.getAttribute('href').slice(1))); if (t && t.hidden) clear(); }
  });
  apply(); reveal();
})();

/* Share bar: builds the share links from the page's canonical address, adds copy and the device's own share sheet.
   The bar stays hidden without script. Nothing is sent to Clean Air. */
(function () {
  var bar = document.getElementById("share"); if (!bar) return;
  var mu = document.querySelector('meta[property="og:url"]'), mt = document.querySelector('meta[property="og:title"]');
  var url = mu ? mu.content : location.href.split("#")[0], title = mt ? mt.content : document.title, E = encodeURIComponent;
  var hrefs = { wa: "https://wa.me/?text=" + E(title + "\n\n" + url), li: "https://www.linkedin.com/sharing/share-offsite/?url=" + E(url), mail: "mailto:?subject=" + E(title) + "&body=" + E(url) };
  Array.prototype.forEach.call(bar.querySelectorAll("[data-share]"), function (a) { a.href = hrefs[a.getAttribute("data-share")]; });
  var list = bar.querySelector(".share-links"); if (list) list.hidden = false;
  var status = bar.querySelector(".share-status");
  var say = function (t) { if (status) { status.textContent = ""; setTimeout(function () { status.textContent = t; }, 50); } };
  var copy = bar.querySelector("[data-share-copy]");
  if (copy && navigator.clipboard && window.isSecureContext) {
    copy.hidden = false;
    copy.addEventListener("click", function () {
      navigator.clipboard.writeText(url).then(function () { say("Link copied."); }, function () { say("Copying was blocked. The address is in the browser bar."); });
    });
  }
  var nat = bar.querySelector("[data-share-native]");
  if (nat && navigator.share) {
    nat.hidden = false;
    nat.addEventListener("click", function () {
      navigator.share({ title: title, url: url }).catch(function () {});
    });
  }
})();

/* Cite this page: adds today's access date and a copy button (the citation text is in the page without script). */
(function () {
  var t = document.getElementById("cite-text"); if (!t) return;
  var acc = t.querySelector(".cite-acc");
  if (acc) acc.textContent = " (accessed " + new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) + ").";
  var b = document.querySelector("[data-cite-copy]"), st = document.querySelector("#share .share-status");
  if (b && navigator.clipboard && window.isSecureContext) {
    b.hidden = false;
    b.addEventListener("click", function () { navigator.clipboard.writeText(t.textContent.trim()).then(function () { if (st) st.textContent = "Citation copied."; }); });
  }
})();

/* Claim register: a link to one claim (#C111) opens a short card for it above the table. The row stays highlighted. */
(function () {
  var box = document.getElementById("claim-focus"); if (!box) return;
  Array.prototype.forEach.call(document.querySelectorAll('tr[id^="C"] > th[scope="row"]'), function (th) {
    var a = document.createElement("a"); a.className = "cid"; a.href = "#" + th.parentNode.id; a.title = "Link to this claim";
    a.textContent = th.textContent.trim(); th.textContent = ""; th.appendChild(a);
  });
  function show() {
    var id = decodeURIComponent(location.hash.slice(1)), row = /^C\d{3,}$/.test(id) && document.getElementById(id);
    if (!row) { box.hidden = true; box.innerHTML = ""; return; }
    var td = row.querySelectorAll("td"), url = location.href.split("#")[0] + "#" + id;
    box.innerHTML = '<h2>Claim ' + id + '</h2><div class="cf-text"></div><p class="sans small cf-src"></p><p class="sans small muted cf-where"></p><p class="sans small cf-ver"></p>' +
      '<p class="cite-row"><button class="btn secondary share-act" type="button">Copy link to this claim</button> <a href="#' + id + '">See it in the register</a> <span class="share-status" role="status"></span></p>';
    box.querySelector(".cf-text").innerHTML = td[0].innerHTML;
    box.querySelector(".cf-src").innerHTML = "Sources: " + td[1].innerHTML;
    box.querySelector(".cf-where").innerHTML = td[2].innerHTML.replace(/<br>/, " · ");
    if (td[3]) box.querySelector(".cf-ver").innerHTML = "Source type and verification: " + td[3].innerHTML;
    var b = box.querySelector("button"), st = box.querySelector(".share-status");
    if (navigator.clipboard && window.isSecureContext) b.addEventListener("click", function () { navigator.clipboard.writeText(url).then(function () { st.textContent = "Link copied."; }); });
    else b.hidden = true;
    box.hidden = false;
    setTimeout(function () { box.scrollIntoView({ block: "start" }); }, 0);
  }
  window.addEventListener("hashchange", show);
  if (document.readyState === "complete") show(); else window.addEventListener("load", show);
})();

/* Phone menu: one scrolling row; bring the current section into view. */
(function () {
  var cur = document.querySelector('.nav a[aria-current="page"]'), ul = cur && cur.closest("ul");
  if (ul && ul.scrollWidth > ul.clientWidth) ul.scrollLeft = cur.offsetLeft - (ul.clientWidth - cur.offsetWidth) / 2;
})();

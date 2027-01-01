/* Home page: the "Follow the air" scroll sequence, the fitted closing wordmark and quiet reveals.
   Progressive enhancement. Without script, or with reduced motion, every step is a plain list and the
   page is fully readable. The pinned version runs only on large screens when every step fits. */
(function () {
  'use strict';
  var root = document.documentElement;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  var stage = document.querySelector('.breath');

  function clamp(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

  /* Closing wordmark: scale the type so the line fills the column width. */
  var fit = document.querySelector('.h-fit');
  function fitMark() {
    if (!fit) return;
    fit.style.fontSize = '';
    var box = fit.parentNode.clientWidth, w = fit.scrollWidth;
    if (!box || !w) return;
    var px = parseFloat(getComputedStyle(fit).fontSize) * (box / w) * 0.98;
    fit.style.fontSize = Math.max(32, Math.min(px, 260)) + 'px';
  }

  /* Reveals: sections fade in once as they enter the view. */
  function reveals() {
    if (reduce.matches || !('IntersectionObserver' in window)) return;
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    /* Sections already in view are shown at once, before reveals switch on, so they never fade. */
    document.querySelectorAll('[data-reveal]').forEach(function (el) {
      if (el.getBoundingClientRect().top < window.innerHeight) el.classList.add('is-in'); else io.observe(el);
    });
    root.classList.add('reveal');
  }

  /* Place finder: show the one section that matches the chosen country and source. */
  var finder = document.querySelector('[data-finder]');
  function pickPlace() {
    if (!finder) return;
    var c = finder.querySelector('input[name=fc]:checked'), t = finder.querySelector('input[name=ft]:checked');
    document.querySelectorAll('.finder-card').forEach(function (el) {
      el.classList.toggle('on', !!c && !!t && el.getAttribute('data-c') === c.value && el.getAttribute('data-t') === t.value);
    });
  }
  if (finder) { finder.addEventListener('change', pickPlace); root.classList.add('js-home'); pickPlace(); }

  if (!stage) { fitMark(); window.addEventListener('resize', fitMark); reveals(); return; }

  var steps = stage.querySelectorAll('.breath-step');
  var bars = stage.querySelectorAll('.breath-bar li');
  var dots = stage.querySelectorAll('.b-dot');
  var legs = stage.querySelectorAll('.b-leg');
  var rider = stage.querySelector('.b-rider');
  var n = steps.length, current = -1, ticking = false;

  function canPin() {
    return !reduce.matches && window.innerWidth >= 900 && window.innerHeight >= 600 && n > 1 && legs.length === n - 1;
  }

  /* Pin only if the tallest step fits inside the viewport beside the drawing. */
  function fits() {
    var copy = stage.querySelector('.breath-copy');
    var head = copy.offsetHeight - stage.querySelector('.breath-steps').offsetHeight;
    var tallest = 0;
    steps.forEach(function (s) {
      var was = s.classList.contains('on'); s.classList.add('on');
      tallest = Math.max(tallest, s.offsetHeight);
      if (!was) s.classList.remove('on');
    });
    return head + tallest <= window.innerHeight - 48;
  }

  function setStep(i) {
    if (i === current) return;
    var first = current < 0;
    current = i;
    steps.forEach(function (s, k) { s.classList.toggle('on', k === i); s.classList.toggle('enter', k === i && !first); });
    bars.forEach(function (b, k) { b.classList.toggle('on', k === i); });
    dots.forEach(function (d, k) { d.classList.toggle('on', k <= i); d.classList.toggle('now', k === i); });
  }

  function frame() {
    ticking = false;
    if (!stage.classList.contains('is-live')) return;
    var r = stage.getBoundingClientRect();
    var p = clamp(-r.top / (r.height - window.innerHeight));
    /* Progress across n-1 legs, with a short hold at each station so the text can be read. */
    var t = p * (n - 1);
    var leg = Math.min(n - 2, Math.floor(t));
    var within = clamp(((t - leg) - 0.12) / 0.76);
    legs.forEach(function (l, k) {
      l.style.strokeDashoffset = String(1 - (k < leg ? 1 : k === leg ? within : 0));
    });
    var at = legs[leg], len = at.getTotalLength(), pt = at.getPointAtLength(len * within);
    rider.setAttribute('transform', 'translate(' + pt.x.toFixed(1) + ' ' + pt.y.toFixed(1) + ')');
    setStep(Math.min(n - 1, Math.round(t)));
  }

  function onScroll() { if (!ticking) { ticking = true; window.requestAnimationFrame(frame); } }

  function layout() {
    stage.classList.remove('is-live');
    if (canPin()) {
      stage.classList.add('is-live');
      if (!fits()) { stage.classList.remove('is-live'); }
    }
    if (stage.classList.contains('is-live')) {
      current = -1; frame();
    } else {
      steps.forEach(function (s) { s.classList.remove('on', 'enter'); });
    }
    fitMark();
  }

  /* Keyboard and screen reader users: moving focus into a step scrolls the page to that step. */
  steps.forEach(function (s, k) {
    s.addEventListener('focusin', function () {
      if (!stage.classList.contains('is-live') || k === current) return;
      var top = stage.getBoundingClientRect().top + window.pageYOffset;
      window.scrollTo(0, top + (stage.offsetHeight - window.innerHeight) * (k / (n - 1)));
    });
  });

  root.classList.add('js-home');
  layout();
  reveals();
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', layout);
  if (reduce.addEventListener) reduce.addEventListener('change', layout);
})();

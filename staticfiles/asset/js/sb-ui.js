/* SirBrams Tech Virtual Campus — UI behaviours (nav, reveal, counters, toasts) */
(function () {
  'use strict';
  var d = document;

  // Sticky header shadow
  var header = d.querySelector('.sb-header');
  function onScroll() { if (header) header.classList.toggle('is-scrolled', window.scrollY > 8); }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  // Mobile drawer
  var burger = d.getElementById('sbBurger'), drawer = d.getElementById('sbDrawer');
  if (burger && drawer) {
    function setOpen(open) {
      drawer.classList.toggle('is-open', open);
      burger.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    burger.addEventListener('click', function () { setOpen(!drawer.classList.contains('is-open')); });
    d.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });
    drawer.addEventListener('click', function (e) { if (e.target.closest('a')) setOpen(false); });
  }

  // Reveal on scroll
  var items = [].slice.call(d.querySelectorAll('.sb-reveal'));
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } });
    }, { threshold: .12 });
    items.forEach(function (el) { io.observe(el); });
  } else { items.forEach(function (el) { el.classList.add('is-in'); }); }

  // Counters (only exist when the server rendered real numbers)
  [].forEach.call(d.querySelectorAll('[data-count]'), function (el) {
    var target = parseInt(el.getAttribute('data-count'), 10) || 0, suffix = el.getAttribute('data-suffix') || '';
    if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = target.toLocaleString() + suffix; return; }
    var o = new IntersectionObserver(function (es) {
      if (!es[0].isIntersecting) return; o.disconnect();
      var t0 = performance.now(), dur = 1200;
      (function tick(t) {
        var p = Math.min((t - t0) / dur, 1), v = Math.round(target * (1 - Math.pow(1 - p, 3)));
        el.textContent = v.toLocaleString() + suffix; if (p < 1) requestAnimationFrame(tick);
      })(t0);
    }, { threshold: .5 });
    o.observe(el);
  });

  // Toasts (Django messages). Keeps the legacy bramsShowToast() name working.
  var host = d.getElementById('sbToasts');
  function toast(msg, type) {
    if (!host) { host = d.createElement('div'); host.id = 'sbToasts'; host.className = 'sb-toasts'; host.setAttribute('aria-live', 'polite'); d.body.appendChild(host); }
    var t = d.createElement('div'); t.className = 'sb-toast sb-toast--' + (type || 'info'); t.setAttribute('role', 'status');
    var s = d.createElement('span'); s.textContent = msg;
    var b = d.createElement('button'); b.type = 'button'; b.setAttribute('aria-label', 'Dismiss'); b.innerHTML = '&times;';
    t.appendChild(s); t.appendChild(b); host.appendChild(t);
    requestAnimationFrame(function () { t.classList.add('is-in'); });
    function close() { t.classList.remove('is-in'); setTimeout(function () { t.remove(); }, 250); }
    b.addEventListener('click', close); setTimeout(close, 5500);
  }
  window.SBUI = { toast: toast }; window.bramsShowToast = toast;
  [].forEach.call(d.querySelectorAll('[data-sb-message]'), function (el) {
    toast(el.getAttribute('data-sb-message'), el.getAttribute('data-sb-tags') || 'info');
  });

  // Button loading state on form submit
  [].forEach.call(d.querySelectorAll('form[data-sb-loading]'), function (f) {
    f.addEventListener('submit', function () {
      var b = f.querySelector('[type=submit]'); if (b && f.checkValidity()) b.classList.add('is-loading');
    });
  });

  var y = d.getElementById('year'); if (y) y.textContent = new Date().getFullYear();
})();

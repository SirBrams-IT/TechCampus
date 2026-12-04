/* SirBrams Tech Virtual Campus — signed-in shell behaviour */
(function () {
  'use strict';
  var d = document;

  // ---- Off-canvas sidebar (mobile) ----
  var side = d.getElementById('apSide'), scrim = d.getElementById('apScrim'), burger = d.getElementById('apBurger'), more = d.getElementById('apMore');
  function setNav(open) {
    if (!side) return;
    side.classList.toggle('is-open', open);
    if (scrim) scrim.classList.toggle('is-open', open);
    d.body.classList.toggle('ap-lock', open);
    if (burger) burger.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  if (burger) burger.addEventListener('click', function () { setNav(!side.classList.contains('is-open')); });
  if (more) more.addEventListener('click', function (e) { e.preventDefault(); setNav(true); });
  if (scrim) scrim.addEventListener('click', function () { setNav(false); });
  d.addEventListener('keydown', function (e) { if (e.key === 'Escape') setNav(false); });
  if (side) side.addEventListener('click', function (e) { if (e.target.closest('a:not([data-bs-toggle])') && window.innerWidth < 992) setNav(false); });

  // ---- Nairobi clock ----
  var clocks = d.querySelectorAll('.current-time');
  function tick() {
    var t = new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Africa/Nairobi' });
    for (var i = 0; i < clocks.length; i++) clocks[i].textContent = t;
  }
  if (clocks.length) { tick(); setInterval(tick, 20000); }

  // ---- Unread messages badge ----
  var badges = d.querySelectorAll('[data-unread]');
  function setBadge(n) {
    for (var i = 0; i < badges.length; i++) {
      badges[i].textContent = n > 99 ? '99+' : (n || '');
      badges[i].classList.toggle('is-on', n > 0);
    }
  }
  function pollUnread() {
    if (!badges.length || d.hidden) return;
    fetch('/api/unread_count/', { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j && typeof j.count === 'number') setBadge(j.count); })
      .catch(function () {});
  }
  pollUnread(); setInterval(pollUnread, 45000);
  window.SBApp = { setUnread: setBadge, refreshUnread: pollUnread };

  // ---- File pickers: show the chosen name ----
  [].forEach.call(d.querySelectorAll('.ap-drop input[type=file]'), function (inp) {
    inp.addEventListener('change', function () {
      var label = inp.closest('.ap-drop').querySelector('[data-file-name]');
      if (label) label.textContent = inp.files && inp.files[0] ? inp.files[0].name : (label.getAttribute('data-empty') || 'Choose a file');
    });
  });

  // ---- Confirm dangerous actions: <form data-confirm="Delete this?"> or <a data-confirm> ----
  d.addEventListener('submit', function (e) {
    var m = e.target.getAttribute && e.target.getAttribute('data-confirm');
    if (m && !window.confirm(m)) e.preventDefault();
  }, true);
  d.addEventListener('click', function (e) {
    var a = e.target.closest('a[data-confirm]');
    if (a && !window.confirm(a.getAttribute('data-confirm'))) e.preventDefault();
  }, true);

  // ---- Submit buttons show a busy state ----
  [].forEach.call(d.querySelectorAll('form[data-busy]'), function (f) {
    f.addEventListener('submit', function () {
      var b = f.querySelector('[type=submit]');
      if (b && f.checkValidity()) { b.disabled = true; b.dataset.label = b.innerHTML; b.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span>' + (b.getAttribute('data-busy-text') || 'Please wait…'); }
    });
  });
})();

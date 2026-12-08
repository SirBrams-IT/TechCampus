/* PWA: service worker registration + dismissible install banner */
(function () {
  'use strict';
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/service-worker.js', { scope: '/' }).catch(function () {});
    });
  }
  var KEY = 'sb_install_dismissed', DAYS = 14, deferred = null;
  function dismissedRecently() {
    try { var t = parseInt(localStorage.getItem(KEY), 10); return t && (Date.now() - t) < DAYS * 864e5; } catch (e) { return false; }
  }
  if (window.matchMedia('(display-mode: standalone)').matches || navigator.standalone) return;

  var css = '.sb-install{position:fixed;left:50%;bottom:16px;transform:translate(-50%,140%);z-index:3500;width:min(460px,calc(100vw - 24px));' +
    'background:#fff;border:1px solid #e2e8f0;border-radius:16px;box-shadow:0 20px 50px -15px rgba(0,0,128,.35);padding:14px 16px;display:flex;gap:12px;align-items:center;' +
    'font:500 14px/1.4 "Nunito Sans",system-ui,sans-serif;color:#334155;transition:transform .35s ease}.sb-install.show{transform:translate(-50%,0)}' +
    '.sb-install img{width:44px;height:44px;border-radius:12px}.sb-install b{display:block;color:#0f172a}' +
    '.sb-install .act{margin-left:auto;display:flex;gap:6px;align-items:center}.sb-install button{font:600 13px "Nunito Sans",system-ui,sans-serif;border-radius:10px;cursor:pointer;min-height:36px;padding:0 12px}' +
    '.sb-install .go{background:#000080;color:#fff;border:0}.sb-install .no{background:none;border:0;color:#64748b}';
  function show(text, withInstall) {
    if (dismissedRecently() || document.querySelector('.sb-install')) return;
    var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    var el = document.createElement('div'); el.className = 'sb-install'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Install app');
    el.innerHTML = '<img src="/static/assets/img/SirBrams_Logo.png" alt=""><div><b>Install SirBrams Campus</b>' + text + '</div><div class="act">' +
      (withInstall ? '<button class="go" type="button">Install</button>' : '') + '<button class="no" type="button" aria-label="Dismiss">Not now</button></div>';
    document.body.appendChild(el); requestAnimationFrame(function () { el.classList.add('show'); });
    function close() { el.classList.remove('show'); try { localStorage.setItem(KEY, String(Date.now())); } catch (e) {} setTimeout(function () { el.remove(); }, 400); }
    el.querySelector('.no').addEventListener('click', close);
    var go = el.querySelector('.go');
    if (go) go.addEventListener('click', function () { if (!deferred) return close(); deferred.prompt(); deferred.userChoice.finally(function () { deferred = null; close(); }); });
  }
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; setTimeout(function () { show('Learn faster from your home screen.', true); }, 4000); });
  var ua = navigator.userAgent, ios = /iphone|ipad|ipod/i.test(ua) && !window.MSStream;
  if (ios) setTimeout(function () { show('Tap Share, then “Add to Home Screen”.', false); }, 6000);
})();

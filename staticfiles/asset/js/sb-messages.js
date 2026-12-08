/* SirBrams messaging page. Live updates via WebSocket (receive only) with polling fallback.
   Sending always goes through the HTTP API, which also fans out to websocket listeners. */
(function () {
  "use strict";
  var root = document.getElementById("sbm");
  var meEl = document.getElementById("sbm-me");
  if (!root || !meEl) return;
  var me = JSON.parse(meEl.textContent);

  var $ = function (id) { return document.getElementById(id); };
  var el = {
    list: $("sbmList"), search: $("sbmSearch"), empty: $("sbmEmpty"), chat: $("sbmChat"),
    msgs: $("sbmMsgs"), input: $("sbmInput"), form: $("sbmForm"), send: $("sbmSend"),
    back: $("sbmBack"), name: $("sbmHeadName"), sub: $("sbmHeadSub"), avatar: $("sbmHeadAvatar"),
    live: $("sbmLive"), jump: $("sbmJump"), modal: $("sbmModal"), modalBody: $("sbmModalBody"),
    modalTitle: $("sbmModalTitle")
  };

  var state = { convs: [], active: null, ws: null, wsOpen: false, poll: null, listPoll: null, lastDay: "", lastSender: null, seen: {} };

  /* ---------- helpers ---------- */
  function cookie(name) {
    var m = document.cookie.split("; ").find(function (r) { return r.indexOf(name + "=") === 0; });
    return m ? decodeURIComponent(m.split("=").slice(1).join("=")) : "";
  }
  function api(url, opts) {
    opts = opts || {};
    var headers = { "X-Requested-With": "XMLHttpRequest" };
    if (opts.method && opts.method !== "GET") { headers["Content-Type"] = "application/json"; headers["X-CSRFToken"] = cookie("csrftoken"); }
    return fetch(url, { method: opts.method || "GET", headers: headers, credentials: "same-origin", body: opts.body ? JSON.stringify(opts.body) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { if (!r.ok && !d.error) d.error = "Request failed"; return d; }); });
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function linkify(s) {
    return esc(s).replace(/(https?:\/\/[^\s<]+[^\s<.,;:!?)"'])/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');
  }
  function initials(name) {
    var p = String(name || "?").trim().split(/\s+/);
    return ((p[0] || "?")[0] + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase();
  }
  function tone(name) { var h = 0; for (var i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) | 0; return ["", "sbm-avatar--gold", "sbm-avatar--green"][Math.abs(h) % 3]; }
  var forumSvg = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>';
  function avatarHtml(c, cls) {
    if (c.type === "forum") return '<span class="sbm-avatar sbm-avatar--forum ' + (cls || "") + '" aria-hidden="true">' + forumSvg + "</span>";
    return '<span class="sbm-avatar ' + tone(c.name) + " " + (cls || "") + '" aria-hidden="true">' + esc(initials(c.name)) + "</span>";
  }
  function fmtTime(iso) { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
  function dayKey(d) { return d.getFullYear() + "-" + d.getMonth() + "-" + d.getDate(); }
  function dayLabel(iso) {
    var d = new Date(iso), t = new Date(), y = new Date(); y.setDate(t.getDate() - 1);
    if (dayKey(d) === dayKey(t)) return "Today";
    if (dayKey(d) === dayKey(y)) return "Yesterday";
    return d.toLocaleDateString([], { day: "numeric", month: "short", year: d.getFullYear() === t.getFullYear() ? undefined : "numeric" });
  }
  function listTime(iso) {
    var d = new Date(iso), t = new Date();
    if (dayKey(d) === dayKey(t)) return fmtTime(iso);
    return d.toLocaleDateString([], { day: "numeric", month: "short" });
  }
  var tickSvg = function (read) {
    return '<svg class="sbm-tick' + (read ? " is-read" : "") + '" viewBox="0 0 24 24" aria-label="' + (read ? "Read" : "Sent") + '">' +
      (read ? '<path d="M2 13l4 4L14 8M10 15l2 2L22 8"/>' : '<path d="M5 13l4 4L19 7"/>') + "</svg>";
  };

  /* ---------- conversation list ---------- */
  function renderList() {
    var q = el.search.value.trim().toLowerCase();
    var items = state.convs.filter(function (c) { return !q || c.name.toLowerCase().indexOf(q) > -1; });
    el.list.setAttribute("aria-busy", "false");
    if (!items.length) {
      el.list.innerHTML = '<div class="sbm-none">' + (q ? "No matches." : "No conversations yet.") + "</div>";
      return;
    }
    el.list.innerHTML = items.map(function (c) {
      var snip = c.last_message ? (c.last_is_own ? "You: " : "") + c.last_message : (c.type === "forum" ? "Forum" : "Say hello");
      return '<button type="button" role="listitem" class="sbm-item' + (state.active && state.active.id === c.id ? " is-active" : "") + (c.unread_count ? " has-unread" : "") + '" data-id="' + c.id + '">' +
        avatarHtml(c) +
        '<span class="sbm-item__body"><span class="sbm-item__row"><span class="sbm-item__name">' + esc(c.name) + '</span><span class="sbm-item__time">' + esc(c.last_message ? listTime(c.last_message_time) : "") + "</span></span>" +
        '<span class="sbm-item__row"><span class="sbm-item__snip">' + esc(snip) + "</span>" +
        (c.unread_count ? '<span class="sbm-badge" aria-label="' + c.unread_count + ' unread">' + c.unread_count + "</span>" : "") + "</span></span></button>";
    }).join("");
  }
  function loadList() {
    return api("/api/conversations/").then(function (d) {
      if (d.error) { el.list.innerHTML = '<div class="sbm-none">Could not load conversations.</div>'; return; }
      state.convs = d.conversations || [];
      if (state.active) {
        var cur = state.convs.find(function (c) { return c.id === state.active.id; });
        if (cur) { cur.unread_count = 0; state.active = cur; applyPresence(cur); }
      }
      renderList();
    });
  }
  el.list.addEventListener("click", function (e) {
    var b = e.target.closest(".sbm-item"); if (!b) return;
    openConv(parseInt(b.dataset.id, 10));
  });
  el.search.addEventListener("input", renderList);

  /* ---------- thread ---------- */
  function resetThread() { el.msgs.innerHTML = ""; state.lastDay = ""; state.lastSender = null; state.seen = {}; }
  function nearBottom() { return el.msgs.scrollHeight - el.msgs.scrollTop - el.msgs.clientHeight < 120; }
  function toBottom() { el.msgs.scrollTop = el.msgs.scrollHeight; el.jump.hidden = true; }

  function msgNode(m, forum) {
    var wrap = document.createElement("div");
    var first = state.lastSender !== m.sender_id;
    wrap.className = "sbm-msg" + (m.is_own ? " sbm-msg--own" : "") + (first ? " sbm-msg--first" : "");
    wrap.dataset.id = m.id || "";
    var who = (!m.is_own && forum && first) ? '<span class="sbm-msg__who">' + esc(m.sender_name) + "</span>" : "";
    wrap.innerHTML = who + '<div class="sbm-bubble">' + linkify(m.content) + '</div><div class="sbm-meta"><span>' + esc(fmtTime(m.timestamp)) + "</span>" +
      (m.is_own ? '<span class="sbm-status">' + tickSvg(m.read) + "</span>" : "") + "</div>";
    state.lastSender = m.sender_id;
    return wrap;
  }
  function appendMessage(m) {
    var forum = state.active && state.active.type === "forum";
    var dk = dayKey(new Date(m.timestamp));
    if (dk !== state.lastDay) {
      var d = document.createElement("div"); d.className = "sbm-day"; d.textContent = dayLabel(m.timestamp);
      el.msgs.appendChild(d); state.lastDay = dk; state.lastSender = null;
    }
    var n = msgNode(m, forum);
    el.msgs.appendChild(n);
    if (m.id) state.seen[m.id] = n;
    return n;
  }
  function applyMessages(list, opts) {
    var stick = (opts && opts.initial) || nearBottom(), added = 0, incoming = 0;
    list.forEach(function (m) {
      var ex = state.seen[m.id];
      if (ex) { // update read tick
        var st = ex.querySelector(".sbm-status"); if (st && m.is_own) st.innerHTML = tickSvg(m.read);
        return;
      }
      // replace optimistic bubble of mine with the confirmed one
      if (m.is_own) {
        var pend = el.msgs.querySelector(".sbm-msg.is-pending[data-client]");
        if (pend && pend.dataset.text === m.content) { pend.classList.remove("is-pending"); pend.dataset.id = m.id; delete pend.dataset.client; state.seen[m.id] = pend; var s2 = pend.querySelector(".sbm-status"); if (s2) s2.innerHTML = tickSvg(m.read); return; }
      }
      appendMessage(m); added++; if (!m.is_own) incoming++;
    });
    if (added) { if (stick) toBottom(); else if (incoming) el.jump.hidden = false; }
  }

  function applyPresence(c) {
    if (!el.sub) return;
    if (c.type === "forum") { el.sub.textContent = "Forum - all learners and mentors"; el.sub.style.color = ""; return; }
    var roleLabel = c.other_role === "student" ? "Learner" : "Mentor";
    if (c.is_online) {
      el.sub.innerHTML = '<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#16a34a;margin-right:5px;vertical-align:middle"></span><span style="color:#16a34a;font-weight:600">Online</span>';
    } else if (c.status_text && c.status_text !== "offline") {
      el.sub.textContent = c.status_text;
      el.sub.style.color = "";
    } else {
      el.sub.textContent = roleLabel;
      el.sub.style.color = "";
    }
  }
  function openConv(id) {
    var c = state.convs.find(function (x) { return x.id === id; });
    if (!c) { return loadList().then(function () { var c2 = state.convs.find(function (x) { return x.id === id; }); if (c2) openConv(id); }); }
    closeSocket(); clearInterval(state.poll);
    state.active = c; c.unread_count = 0;
    el.empty.hidden = true; el.chat.hidden = false; root.classList.add("is-thread");
    el.name.textContent = c.name;
    applyPresence(c);
    el.avatar.className = ""; el.avatar.outerHTML = avatarHtml(c).replace("<span ", '<span id="sbmHeadAvatar" ');
    el.avatar = $("sbmHeadAvatar");
    resetThread();
    el.msgs.innerHTML = '<div class="sbm-skel"></div><div class="sbm-skel" style="width:60%;align-self:flex-end"></div><div class="sbm-skel" style="width:70%"></div>';
    renderList();
    api("/api/messages/" + id + "/").then(function (d) {
      if (!state.active || state.active.id !== id) return;
      resetThread();
      if (d.error) { el.msgs.innerHTML = '<div class="sbm-none">' + esc(d.error) + "</div>"; return; }
      if (!d.messages.length) el.msgs.innerHTML = '<div class="sbm-none" id="sbmFirst">No messages yet. Say hello.</div>';
      else applyMessages(d.messages, { initial: true });
      if (typeof d.status_text !== "undefined") { c.is_online = d.is_online; c.status_text = d.status_text; applyPresence(c); }
      if (typeof d.status_text !== "undefined") { c.is_online = d.is_online; c.status_text = d.status_text; applyPresence(c); }
      if (typeof d.status_text !== "undefined") { c.is_online = d.is_online; c.status_text = d.status_text; applyPresence(c); }
      toBottom(); loadList();
    });
    openSocket(id); startPolling(id); if (!state.listPoll) state.listPoll = setInterval(loadList, 15000); if (!state.listPoll) state.listPoll = setInterval(loadList, 15000); if (!state.listPoll) state.listPoll = setInterval(loadList, 15000);
    try { history.replaceState(null, "", "?c=" + id); } catch (e) {}
    if (window.matchMedia("(min-width: 821px)").matches) el.input.focus();
  }

  function pollOnce() {
    if (!state.active || document.hidden) return;
    var id = state.active.id;
    api("/api/messages/" + id + "/").then(function (d) {
      if (d.error || !state.active || state.active.id !== id) return;
      var first = $("sbmFirst"); if (first && d.messages.length) first.remove();
      applyMessages(d.messages);
      if (typeof d.status_text !== "undefined") { state.active.is_online = d.is_online; state.active.status_text = d.status_text; applyPresence(state.active); }
      if (typeof d.status_text !== "undefined") { state.active.is_online = d.is_online; state.active.status_text = d.status_text; applyPresence(state.active); }
      if (typeof d.status_text !== "undefined") { state.active.is_online = d.is_online; state.active.status_text = d.status_text; applyPresence(state.active); }
    });
  }
  function startPolling(id) {
    clearInterval(state.poll);
    state.poll = setInterval(pollOnce, state.wsOpen ? 12000 : 4000);
  }

  /* ---------- websocket (receive) ---------- */
  function closeSocket() { if (state.ws) { try { state.ws.onclose = null; state.ws.close(); } catch (e) {} } state.ws = null; state.wsOpen = false; el.live.hidden = true; }
  function openSocket(id) {
    if (!("WebSocket" in window)) return;
    try {
      var proto = location.protocol === "https:" ? "wss" : "ws";
      var ws = new WebSocket(proto + "://" + location.host + "/ws/chat/" + id + "/" + me.role + "/" + me.id + "/");
      state.ws = ws;
      ws.onopen = function () { state.wsOpen = true; el.live.hidden = false; startPolling(id); };
      ws.onmessage = function (ev) {
        var d; try { d = JSON.parse(ev.data); } catch (e) { return; }
        if (d.error || !state.active || state.active.id !== id) return;
        if (d.id && state.seen[d.id]) return;
        if (!d.is_own) pollOnce(); // fetch authoritative copy + mark as read
        loadList();
      };
      ws.onclose = function () { state.wsOpen = false; el.live.hidden = true; startPolling(id); };
      ws.onerror = function () { try { ws.close(); } catch (e) {} };
    } catch (e) { /* polling covers it */ }
  }

  /* ---------- composer ---------- */
  function autosize() { el.input.style.height = "auto"; el.input.style.height = Math.min(el.input.scrollHeight, 140) + "px"; el.send.disabled = !el.input.value.trim(); }
  el.input.addEventListener("input", autosize);
  el.input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); el.form.requestSubmit(); }
  });
  el.form.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = el.input.value.trim();
    if (!text || !state.active) return;
    sendText(text);
    el.input.value = ""; autosize();
  });
  function sendText(text, node) {
    var id = state.active.id, first = $("sbmFirst"); if (first) first.remove();
    if (!node) {
      node = appendMessage({ id: "", content: text, sender_id: me.id, sender_name: me.name, timestamp: new Date().toISOString(), is_own: true, read: false });
      node.classList.add("is-pending"); node.dataset.client = "1"; node.dataset.text = text;
      toBottom();
    } else { node.classList.remove("is-failed"); node.classList.add("is-pending"); var rb = node.querySelector(".sbm-retry"); if (rb) rb.remove(); }
    api("/api/send_message/" + id + "/", { method: "POST", body: { content: text } }).then(function (d) {
      if (d.error || !d.message) return fail(node, text, d.error);
      node.classList.remove("is-pending"); delete node.dataset.client; node.dataset.id = d.message.id; state.seen[d.message.id] = node;
      loadList();
    }).catch(function () { fail(node, text); });
  }
  function fail(node, text, msg) {
    node.classList.remove("is-pending"); node.classList.add("is-failed"); delete node.dataset.client;
    var meta = node.querySelector(".sbm-meta");
    var b = document.createElement("button"); b.type = "button"; b.className = "sbm-retry"; b.textContent = (msg || "Not sent") + " - retry";
    b.onclick = function () { sendText(text, node); }; meta.appendChild(b);
  }
  el.jump.addEventListener("click", toBottom);
  el.msgs.addEventListener("scroll", function () { if (nearBottom()) el.jump.hidden = true; });
  el.back.addEventListener("click", function () {
    root.classList.remove("is-thread"); state.active = null; closeSocket(); clearInterval(state.poll);
    el.chat.hidden = true; el.empty.hidden = false; renderList();
    try { history.replaceState(null, "", location.pathname); } catch (e) {}
  });

  /* ---------- modal: new chat / forum ---------- */
  var lastFocus = null;
  function openModal(title) { lastFocus = document.activeElement; el.modalTitle.textContent = title; el.modal.hidden = false; }
  function closeModal() { el.modal.hidden = true; if (lastFocus && lastFocus.focus) lastFocus.focus(); }
  $("sbmModalClose").addEventListener("click", closeModal);
  el.modal.addEventListener("click", function (e) { if (e.target === el.modal) closeModal(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !el.modal.hidden) closeModal(); });

  function startWith(personId) {
    var body = me.staff ? { student_id: personId } : { mentor_id: personId };
    api("/api/start_dm/", { method: "POST", body: body }).then(function (d) {
      if (d.error) { el.modalBody.insertAdjacentHTML("beforeend", '<p class="sbm-error">' + esc(d.error) + "</p>"); return; }
      closeModal(); loadList().then(function () { openConv(d.conversation_id); });
    });
  }
  function openPicker() {
    openModal(me.staff ? "Message a learner" : "Message a mentor");
    el.modalBody.innerHTML = '<div class="sbm-search"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><label class="sbm-sr" for="sbmPick">Search people</label><input id="sbmPick" type="search" placeholder="Search by name" autocomplete="off"></div><div id="sbmPeople"><div class="sbm-skel"></div><div class="sbm-skel"></div></div>';
    var people = [], box = $("sbmPeople"), inp = $("sbmPick");
    function draw() {
      var q = inp.value.trim().toLowerCase();
      var rows = people.filter(function (p) { return !q || p.name.toLowerCase().indexOf(q) > -1 || (p.username || "").toLowerCase().indexOf(q) > -1; }).slice(0, 80);
      box.innerHTML = rows.length ? rows.map(function (p) {
        return '<button type="button" class="sbm-item" data-pid="' + p.id + '">' + avatarHtml({ name: p.name, type: "dm" }) +
          '<span class="sbm-item__body"><span class="sbm-item__row"><span class="sbm-item__name">' + esc(p.name) + "</span>" + (p.enrolled ? '<span class="sbm-tag">Your learner</span>' : "") +
          '</span><span class="sbm-item__snip">' + esc(p.email || p.username || "") + "</span></span></button>";
      }).join("") : '<div class="sbm-none">No one found.</div>';
    }
    box.addEventListener("click", function (e) { var b = e.target.closest("[data-pid]"); if (b) startWith(parseInt(b.dataset.pid, 10)); });
    inp.addEventListener("input", draw); inp.focus();
    api(me.staff ? "/api/students/" : "/api/mentors/").then(function (d) {
      if (d.error) { box.innerHTML = '<div class="sbm-none">' + esc(d.error) + "</div>"; return; }
      people = d.students || d.mentors || []; draw();
    });
  }
  function openForum() {
    openModal("Create a forum");
    el.modalBody.innerHTML = '<form class="sbm-field" id="sbmForumForm"><label for="sbmForumName">Forum name</label><input id="sbmForumName" maxlength="120" required placeholder="e.g. Web Development Q&amp;A"><div id="sbmForumErr"></div><button class="sbm-btn" type="submit">Create forum</button></form>';
    $("sbmForumName").focus();
    $("sbmForumForm").addEventListener("submit", function (e) {
      e.preventDefault();
      api("/create_forum/", { method: "POST", body: { name: $("sbmForumName").value.trim() } }).then(function (d) {
        if (d.error) { $("sbmForumErr").innerHTML = '<p class="sbm-error">' + esc(d.error) + "</p>"; return; }
        closeModal(); loadList().then(function () { openConv(d.forum_id); });
      });
    });
  }
  $("sbmNewChat").addEventListener("click", openPicker);
  $("sbmEmptyNew").addEventListener("click", openPicker);
  var nf = $("sbmNewForum"); if (nf) nf.addEventListener("click", openForum);

  /* ---------- boot ---------- */
  loadList().then(function () {
    var want = parseInt(root.dataset.open, 10);
    if (want) openConv(want);
  });
  state.listPoll = setInterval(function () { if (!document.hidden) loadList(); }, 10000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) { loadList(); pollOnce(); } });
})();

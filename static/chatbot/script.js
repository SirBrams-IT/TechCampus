// chatbot/script.js — SirBrams AI chat frontend.
// Endpoints (unchanged): /chatbot/conversations/, /chatbot/messages/, /chatbot/create/, /chatbot/send/, /chatbot/api/clear_chats/

const messagesContainer = document.getElementById('messagesContainer');
const chatSessionsEl = document.getElementById('chatSessions');
const userInput = document.getElementById('userInput');
const fileInput = document.getElementById('fileInput');
const audioBtn = document.getElementById('audioBtn');
const sendBtn = document.getElementById('sendBtn');
const btnNewChat = document.getElementById('btnNewChat');
const clearChatBtn = document.getElementById('clearChatBtn');
const chatSelectList = document.getElementById('chatSelectList');
const selectAllChats = document.getElementById('selectAllChats');
const confirmClearBtn = document.getElementById('confirmClearChatBtn');
const chatLayout = document.getElementById('chatLayout');
const btnHistory = document.getElementById('btnHistory');
const chatScrim = document.getElementById('chatScrim');
const fileChip = document.getElementById('fileChip');
const fileChipName = document.getElementById('fileChipName');
const fileChipClear = document.getElementById('fileChipClear');

const SUGGESTIONS = [
    'Explain this lesson in simple terms',
    'Help me debug my code',
    'Plan my study week',
    'Quiz me on what I learned',
];

let activeUuid = null;
let activeConversationId = null;
let sending = false;

// -------------------- Utilities --------------------
function escapeHtml(s) {
    if (!s) return '';
    return String(s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' })[m]);
}

function getCookie(name) {
    const v = document.cookie.split('; ').find(row => row.startsWith(name + '='));
    return v ? decodeURIComponent(v.split('=').slice(1).join('=')) : null;
}

// Light markdown: fenced code (with copy), inline code, bold, links, bullet/numbered lists, paragraphs.
function formatMessage(text) {
    if (!text) return '';
    const blocks = [];
    let src = String(text).replace(/```([\w+-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
        blocks.push({ lang: lang || 'code', code: code.replace(/\n$/, '') });
        return `\u0000${blocks.length - 1}\u0000`;
    });
    src = escapeHtml(src)
        .replace(/`([^`\n]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
        .replace(/(https?:\/\/[^\s<]+[^\s<.,;:!?)])/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');

    const out = [];
    let list = null; // {tag, items}
    const flush = () => { if (list) { out.push(`<${list.tag}>${list.items.map(i => `<li>${i}</li>`).join('')}</${list.tag}>`); list = null; } };
    src.split('\n').forEach(line => {
        const ul = line.match(/^\s*[-*]\s+(.*)/);
        const ol = line.match(/^\s*\d+[.)]\s+(.*)/);
        if (ul || ol) {
            const tag = ul ? 'ul' : 'ol';
            if (!list || list.tag !== tag) { flush(); list = { tag, items: [] }; }
            list.items.push((ul || ol)[1]);
        } else {
            flush();
            if (line.trim()) out.push(`<p>${line}</p>`);
        }
    });
    flush();
    return out.join('').replace(/\u0000(\d+)\u0000/g, (_, i) => {
        const b = blocks[+i];
        return `</p><div class="code-block"><div class="code-block__bar"><span>${escapeHtml(b.lang)}</span><button type="button" class="code-block__copy">Copy</button></div><pre><code>${escapeHtml(b.code)}</code></pre></div><p>`;
    }).replace(/<p>\s*<\/p>/g, '').replace(/<p>(<div class="code-block">)/g, '$1').replace(/(<\/div>)<\/p>/g, '$1');
}

// copy buttons (event delegation)
messagesContainer.addEventListener('click', e => {
    const btn = e.target.closest('.code-block__copy');
    if (!btn) return;
    const code = btn.closest('.code-block').querySelector('code').innerText;
    const done = () => { btn.textContent = 'Copied'; setTimeout(() => (btn.textContent = 'Copy'), 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(code).then(done, () => {});
    else done();
});

function scrollBottom() { messagesContainer.scrollTop = messagesContainer.scrollHeight; }

function showEmptyState() {
    messagesContainer.innerHTML = `
      <div class="chat-empty">
        <div class="ai-mark" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg></div>
        <h3>How can I help you learn today?</h3>
        <p>Ask a question, paste an error, or pick a starter below.</p>
        <div class="suggestions">${SUGGESTIONS.map(s => `<button type="button" class="suggestion-btn">${escapeHtml(s)}</button>`).join('')}</div>
      </div>`;
    messagesContainer.querySelectorAll('.suggestion-btn').forEach(b => b.addEventListener('click', () => {
        userInput.value = b.textContent; autosize(); sendMessage();
    }));
}

function showPlaceholderMessage(text) {
    if (!text || /select a chat|no chats|loading/i.test(text)) { showEmptyState(); return; }
    messagesContainer.innerHTML = `<div class="message system"><div class="text">${escapeHtml(text)}</div></div>`;
}

function showSidebarPlaceholder() {
    chatSessionsEl.innerHTML = '<div class="session-item session-empty">No chats yet. Click New chat.</div>';
}

function clearEmptyState() {
    const e = messagesContainer.querySelector('.chat-empty'); if (e) e.remove();
}

function showLoadingBubble() {
    clearEmptyState();
    const id = 'loading-' + Date.now();
    const el = document.createElement('div');
    el.id = id;
    el.className = 'message bot-message';
    el.innerHTML = '<div class="text"><span class="typing" aria-label="SirBrams AI is typing"><i></i><i></i><i></i></span></div>';
    messagesContainer.appendChild(el);
    scrollBottom();
    return id;
}

function removeLoadingBubble(id) { const el = document.getElementById(id); if (el) el.remove(); }

function appendMessage(sender, text, fileUrl) {
    clearEmptyState();
    const el = document.createElement('div');
    el.className = 'message ' + (sender === 'user' ? 'user-message' : 'bot-message');
    let inner = `<div class="text">${formatMessage(text)}</div>`;
    if (fileUrl) inner += `<div style="margin-top:6px"><a href="${escapeHtml(fileUrl)}" target="_blank" rel="noopener noreferrer">View attachment</a></div>`;
    el.innerHTML = inner;
    messagesContainer.appendChild(el);
    scrollBottom();
}

function addSystem(text) {
    const el = document.createElement('div');
    el.className = 'message system';
    el.innerHTML = `<div class="text">${escapeHtml(text)}</div>`;
    messagesContainer.appendChild(el);
    scrollBottom();
}

// Toast notification (top-right), disappears after 5s
function showNotification(type = 'info', message = '') {
    let container = document.getElementById('sb-notify-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'sb-notify-container';
        container.setAttribute('aria-live', 'polite');
        container.style.cssText = 'position:fixed;top:18px;right:18px;z-index:10800';
        document.body.appendChild(container);
    }
    const el = document.createElement('div');
    el.className = 'sb-notify';
    const bg = type === 'success' ? '#047857' : type === 'error' ? '#b91c1c' : '#000080';
    el.style.cssText = `min-width:220px;max-width:320px;margin-top:8px;padding:10px 14px;border-radius:12px;box-shadow:0 10px 24px -8px rgba(0,0,0,.35);color:#fff;font-size:14px;font-weight:600;opacity:0;transition:all 220ms ease;background:${bg}`;
    el.textContent = message;
    container.prepend(el);
    requestAnimationFrame(() => { el.style.opacity = '1'; });
    setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 260); }, 5000);
}

// -------------------- Drawer (mobile history) --------------------
function setDrawer(open) {
    chatLayout.classList.toggle('drawer-open', open);
    if (chatScrim) chatScrim.hidden = !open;
    if (btnHistory) btnHistory.setAttribute('aria-expanded', String(open));
}
if (btnHistory) btnHistory.addEventListener('click', () => setDrawer(!chatLayout.classList.contains('drawer-open')));
if (chatScrim) chatScrim.addEventListener('click', () => setDrawer(false));
document.addEventListener('keydown', e => { if (e.key === 'Escape') { setDrawer(false); closeClearModal(); } });

// -------------------- Conversations (sidebar) --------------------
function loadConversations() {
    fetch('/chatbot/conversations/')
        .then(r => { if (!r.ok) throw new Error('Failed to fetch conversations'); return r.json(); })
        .then(data => {
            chatSessionsEl.innerHTML = '';
            const list = data.conversations || [];
            if (!list.length) { showSidebarPlaceholder(); if (!activeUuid) showEmptyState(); return; }

            list.forEach(s => {
                const div = document.createElement('div');
                div.className = 'session-item' + (s.uuid === activeUuid ? ' active' : '');
                div.setAttribute('role', 'listitem');
                div.tabIndex = 0;
                div.dataset.uuid = s.uuid;
                div.dataset.convid = s.id;
                div.innerHTML = `<strong>${escapeHtml(s.title)}</strong><div class="session-snippet">${escapeHtml(s.snippet)}</div>`;
                const open = () => { setActiveSessionInUI(div); openConversation(s.uuid); setDrawer(false); };
                div.addEventListener('click', open);
                div.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
                chatSessionsEl.appendChild(div);
            });

            if (!activeUuid) {
                const first = chatSessionsEl.querySelector('.session-item');
                if (first) { setActiveSessionInUI(first); openConversation(first.dataset.uuid); }
            }
        })
        .catch(err => {
            console.error('Could not load conversations', err);
            chatSessionsEl.innerHTML = '<div class="session-item session-empty">Could not load conversations.</div>';
            addSystem('Unable to load chats');
        });
}

function setActiveSessionInUI(elem) {
    document.querySelectorAll('.session-item.active').forEach(n => n.classList.remove('active'));
    if (elem) elem.classList.add('active');
}

// -------------------- Open a conversation --------------------
function openConversation(uuid) {
    if (!uuid) { showEmptyState(); return; }
    activeUuid = uuid;
    messagesContainer.innerHTML = '<div class="message bot-message"><div class="text"><span class="typing"><i></i><i></i><i></i></span></div></div>';

    fetch(`/chatbot/messages/?uuid=${encodeURIComponent(uuid)}`)
        .then(r => { if (!r.ok) throw new Error('Failed to load messages'); return r.json(); })
        .then(data => {
            messagesContainer.innerHTML = '';
            if (data.error) { addSystem(data.error); return; }
            if (!data.messages || !data.messages.length) showEmptyState();
            else data.messages.forEach(m => appendMessage(m.sender, m.text, m.file));
            if (data.conversation) activeConversationId = data.conversation.id;
            scrollBottom();
        })
        .catch(err => {
            console.error('openConversation error', err);
            messagesContainer.innerHTML = '';
            addSystem('Failed to load conversation');
            showNotification('error', 'Failed to load messages');
        });
}

// -------------------- New conversation --------------------
if (btnNewChat) {
    btnNewChat.addEventListener('click', () => {
        fetch('/chatbot/create/', { method: 'POST', headers: { 'X-CSRFToken': getCookie('csrftoken') } })
            .then(r => { if (!r.ok) throw new Error('Could not create conversation'); return r.json(); })
            .then(data => {
                if (data.session_uuid) {
                    activeUuid = data.session_uuid;
                    showEmptyState();
                    loadConversations();
                    setDrawer(false);
                    userInput.focus();
                } else showNotification('error', 'Could not create conversation');
            })
            .catch(err => { console.error('create conversation error', err); showNotification('error', 'Failed to create chat'); });
    });
}

// -------------------- Composer --------------------
function autosize() {
    userInput.style.height = 'auto';
    userInput.style.height = Math.min(userInput.scrollHeight, 150) + 'px';
}
userInput.addEventListener('input', autosize);
userInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendMessage(); }
});

function refreshFileChip() {
    const f = fileInput.files && fileInput.files[0];
    fileChip.hidden = !f;
    fileChipName.textContent = f ? f.name : '';
}
fileInput.addEventListener('change', refreshFileChip);
if (fileChipClear) fileChipClear.addEventListener('click', () => { fileInput.value = ''; refreshFileChip(); });

function sendMessage() {
    if (sending) return;
    const text = (userInput.value || '').trim();
    const file = (fileInput.files && fileInput.files[0]) || null;
    if (!text && !file) return;
    if (text.length > 4000) { showNotification('error', 'Message is too long (max 4000 characters)'); return; }

    sending = true; sendBtn.disabled = true;
    appendMessage('user', text || (file ? 'Attachment: ' + file.name : ''));

    const form = new FormData();
    if (text) form.append('message', text);
    if (activeUuid) form.append('session_uuid', activeUuid);
    if (file) form.append('file', file);

    userInput.value = ''; autosize(); fileInput.value = ''; refreshFileChip();
    const loadingId = showLoadingBubble();

    fetch('/chatbot/send/', { method: 'POST', headers: { 'X-CSRFToken': getCookie('csrftoken') }, body: form })
        .then(r => r.json())
        .then(data => {
            removeLoadingBubble(loadingId);
            if (data.error) { addSystem(data.error); showNotification('error', data.error); return; }
            if (data.session_uuid) activeUuid = data.session_uuid;
            if (data.conversation_id) activeConversationId = data.conversation_id;
            appendMessage('bot', data.response || '...');
            loadConversations();
        })
        .catch(err => {
            removeLoadingBubble(loadingId);
            console.error('sendMessage error', err);
            addSystem('Network error. Your message was not delivered.');
            showNotification('error', 'Failed to send message');
        })
        .finally(() => { sending = false; sendBtn.disabled = false; userInput.focus(); });
}
if (sendBtn) sendBtn.addEventListener('click', sendMessage);

// -------------------- Voice dictation --------------------
(function setupDictation() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR || !audioBtn) return;
    audioBtn.hidden = false;
    let rec = null;
    audioBtn.addEventListener('click', () => {
        if (rec) { try { rec.stop(); } catch (_) {} return; }
        rec = new SR();
        rec.lang = 'en-US';
        rec.interimResults = false;
        rec.onresult = e => { userInput.value = (userInput.value + ' ' + e.results[0][0].transcript).trim(); autosize(); };
        rec.onend = () => { rec = null; audioBtn.classList.remove('is-listening'); };
        rec.onerror = e => {
            rec = null;
            audioBtn.classList.remove('is-listening');
            const err = (e && e.error) || '';
            if (err === 'not-allowed' || err === 'service-not-allowed') showNotification('error', 'Allow microphone permission in your browser.');
            else if (err === 'audio-capture') showNotification('error', 'No microphone found on this device.');
            else if (err !== 'aborted') showNotification('error', err === 'no-speech' ? 'Could not hear you. Try again.' : 'Mic error: ' + (err || 'unavailable'));
        };
        audioBtn.classList.add('is-listening');
        rec.start();
    });
})();

// -------------------- Clear chats (multi-select) --------------------
const clearModalEl = document.getElementById('clearChatModal');
function closeClearModal() { if (clearModalEl) clearModalEl.classList.remove('is-open'); }
if (clearModalEl) {
    document.body.appendChild(clearModalEl);
    clearModalEl.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeClearModal));
    clearModalEl.addEventListener('click', e => { if (e.target === clearModalEl) closeClearModal(); });
}
if (clearChatBtn) {
    clearChatBtn.addEventListener('click', () => {
        if (!clearModalEl) { showNotification('error', 'Clear dialog unavailable'); return; }
        chatSelectList.innerHTML = '';
        const items = Array.from(document.querySelectorAll('.session-item[data-uuid]'));
        if (!items.length) {
            chatSelectList.innerHTML = '<p class="modal-hint">No conversations available to clear.</p>';
        } else {
            items.forEach(item => {
                const uuid = item.dataset.uuid;
                const titleEl = item.querySelector('strong');
                const title = titleEl ? titleEl.textContent : 'Chat';
                const safeId = uuid.replace(/[^a-zA-Z0-9-]/g, '');
                const div = document.createElement('label');
                div.className = 'sb-check';
                div.innerHTML = `<input class="chat-checkbox" type="checkbox" value="${escapeHtml(uuid)}" id="chat-${safeId}"${uuid === activeUuid ? ' checked' : ''}><span>${escapeHtml(title)}</span>`;
                chatSelectList.appendChild(div);
            });
        }
        if (selectAllChats) selectAllChats.checked = false;
        const only = items.length === 1; if (only) { const c = chatSelectList.querySelector('.chat-checkbox'); if (c) c.checked = true; }
        clearModalEl.classList.add('is-open');
    });
}
if (selectAllChats) {
    selectAllChats.addEventListener('change', () => {
        document.querySelectorAll('.chat-checkbox').forEach(cb => (cb.checked = selectAllChats.checked));
    });
}
if (confirmClearBtn) {
    confirmClearBtn.addEventListener('click', () => {
        const selected = Array.from(document.querySelectorAll('.chat-checkbox:checked')).map(cb => cb.value).filter(Boolean);
        if (!selected.length) { showNotification('error', 'Select at least one chat to clear'); return; }
        fetch('/chatbot/api/clear_chats/', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCookie('csrftoken'), 'Content-Type': 'application/json' },
            body: JSON.stringify({ uuids: selected })
        })
            .then(r => { if (!r.ok) throw new Error('Server error during clear'); return r.json(); })
            .then(data => {
                if (data.success) {
                    selected.forEach(u => { const el = document.querySelector(`.session-item[data-uuid="${u}"]`); if (el) el.remove(); });
                    if (selected.includes(activeUuid)) { activeUuid = null; activeConversationId = null; showEmptyState(); }
                    if (!chatSessionsEl.querySelector('.session-item[data-uuid]')) showSidebarPlaceholder();
                    closeClearModal();
                    showNotification('success', 'Selected chats cleared');
                } else showNotification('error', data.error || 'Failed to clear chats');
            })
            .catch(err => { console.error('clear_chats error', err); showNotification('error', 'Error clearing chats'); });
    });
}

// -------------------- Boot --------------------
(function init() {
    showSidebarPlaceholder();
    showEmptyState();
    loadConversations();
})();

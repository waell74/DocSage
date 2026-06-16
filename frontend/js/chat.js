/**
 * chat.js
 * Handles document selection, question submission, streaming
 * response display, and source citation rendering for index.html.
 */

const messagesEl    = document.getElementById('messages');
const emptyState    = document.getElementById('emptyState');
const questionInput = document.getElementById('questionInput');
const sendBtn       = document.getElementById('sendBtn');
const docSelectList = document.getElementById('docSelectList');

let selectedDocId  = null;   // null = search all documents
let chatHistory    = [];     // [{role, content}, ...]
let isStreaming    = false;

// ── Document selector ─────────────────────────────────────────────

async function loadDocSidebar() {
  try {
    const res  = await fetch('/documents');
    const data = await res.json();
    const ready = data.documents.filter(d => d.status === 'ready');

    // Keep the "All documents" item, append ready docs
    const existing = docSelectList.querySelector('[data-id="all"]');
    docSelectList.innerHTML = '';
    docSelectList.appendChild(existing);

    ready.forEach(doc => {
      const el = document.createElement('div');
      el.className = 'doc-select-item';
      el.dataset.id = doc.document_id;
      el.title = doc.filename;
      el.textContent = '📄 ' + doc.filename;
      docSelectList.appendChild(el);
    });
  } catch { /* sidebar is non-critical, fail silently */ }
}

docSelectList.addEventListener('click', e => {
  const item = e.target.closest('.doc-select-item');
  if (!item) return;
  docSelectList.querySelectorAll('.doc-select-item')
    .forEach(el => el.classList.remove('selected'));
  item.classList.add('selected');
  selectedDocId = item.dataset.id === 'all' ? null : item.dataset.id;

  // Reset chat when switching document scope
  chatHistory = [];
  messagesEl.innerHTML = '';
  messagesEl.appendChild(emptyState);
  emptyState.style.display = 'block';
});

// ── Auto-resize textarea ──────────────────────────────────────────

questionInput.addEventListener('input', () => {
  questionInput.style.height = 'auto';
  questionInput.style.height = Math.min(questionInput.scrollHeight, 140) + 'px';
});

questionInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendQuestion();
  }
});

sendBtn.addEventListener('click', sendQuestion);

// ── Send question ─────────────────────────────────────────────────

async function sendQuestion() {
  const question = questionInput.value.trim();
  if (!question || isStreaming) return;

  isStreaming = true;
  sendBtn.disabled = true;
  questionInput.value = '';
  questionInput.style.height = 'auto';

  // Hide empty state
  emptyState.style.display = 'none';

  // Add user message
  appendMessage('user', question);

  // Add typing indicator
  const typingEl = appendTyping();

  // Fetch sources in parallel (for citation display)
  let sources = [];
  try {
    const srcRes = await fetch('/chat/sources', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        document_id: selectedDocId,
        chat_history: chatHistory,
      }),
    });
    if (srcRes.ok) {
      const srcData = await srcRes.json();
      sources = srcData.sources || [];
    }
  } catch { /* sources are non-critical */ }

  // Stream the LLM response
  let fullResponse = '';
  const assistantBubble = createAssistantBubble(typingEl);

  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        document_id: selectedDocId,
        chat_history: chatHistory,
      }),
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const text = decoder.decode(value, { stream: true });
      const lines = text.split('\n');

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = line.slice(6);

        if (payload === '[DONE]') break;
        if (payload.startsWith('[ERROR]')) {
          assistantBubble.textContent = payload.slice(8);
          assistantBubble.style.color = 'var(--error)';
          break;
        }

        // Unescape newlines we encoded server-side
        const token = payload.replace(/\\n/g, '\n');
        fullResponse += token;
        assistantBubble.textContent = fullResponse;
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    }
  } catch (err) {
    assistantBubble.textContent = 'Connection error: ' + err.message;
    assistantBubble.style.color = 'var(--error)';
  }

  // Append source chips below the answer
  if (sources.length) {
    appendSources(assistantBubble.closest('.message'), sources);
  }

  // Update chat history for follow-up questions
  chatHistory.push({ role: 'user',      content: question });
  chatHistory.push({ role: 'assistant', content: fullResponse });

  // Keep history to last 6 messages to avoid context overflow
  if (chatHistory.length > 6) chatHistory = chatHistory.slice(-6);

  isStreaming = false;
  sendBtn.disabled = false;
  questionInput.focus();
}

// ── DOM helpers ───────────────────────────────────────────────────

function appendMessage(role, content) {
  const msg = document.createElement('div');
  msg.className = `message ${role}`;
  msg.innerHTML = `
    <div class="message-bubble">${esc(content)}</div>
    <div class="message-meta">${role === 'user' ? 'You' : 'Assistant'}</div>
  `;
  messagesEl.appendChild(msg);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return msg;
}

function appendTyping(replaceEl) {
  const typing = document.createElement('div');
  typing.className = 'message assistant';
  typing.innerHTML = `
    <div class="typing-indicator">
      <span></span><span></span><span></span>
    </div>
  `;
  messagesEl.appendChild(typing);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return typing;
}

function createAssistantBubble(typingEl) {
  // Replace the typing indicator with the real answer bubble
  const msg = document.createElement('div');
  msg.className = 'message assistant';
  msg.innerHTML = `
    <div class="message-bubble"></div>
    <div class="message-meta">Assistant</div>
  `;
  typingEl.replaceWith(msg);
  return msg.querySelector('.message-bubble');
}

function appendSources(messageEl, sources) {
  const sourcesEl = document.createElement('div');
  sourcesEl.className = 'sources';

  sources.forEach((src, i) => {
    const chip = document.createElement('div');
    chip.className = 'source-chip';
    chip.textContent = `📄 ${src.filename} — page ${src.page}`;

    const detail = document.createElement('div');
    detail.className = 'source-detail';
    detail.textContent = src.preview;

    chip.addEventListener('click', () => detail.classList.toggle('open'));

    sourcesEl.appendChild(chip);
    sourcesEl.appendChild(detail);
  });

  messageEl.appendChild(sourcesEl);
}

function esc(str) {
  return String(str)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ── Init ──────────────────────────────────────────────────────────
loadDocSidebar();
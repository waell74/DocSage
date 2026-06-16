/**
 * upload.js
 * Handles file selection, drag-and-drop upload, progress display,
 * and document list rendering for upload.html.
 */

const dropZone   = document.getElementById('dropZone');
const fileInput  = document.getElementById('fileInput');
const uploadProgress = document.getElementById('uploadProgress');
const progressBar    = document.getElementById('progressBar');
const uploadStatus   = document.getElementById('uploadStatus');
const uploadFilename = document.getElementById('uploadFilename');
const uploadPct      = document.getElementById('uploadPct');
const docList        = document.getElementById('docList');
const refreshBtn     = document.getElementById('refreshBtn');

// ── File selection ────────────────────────────────────────────────

dropZone.addEventListener('click', () => fileInput.click());

fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) uploadFile(fileInput.files[0]);
});

dropZone.addEventListener('dragover', e => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  if (e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]);
});

// ── Upload ────────────────────────────────────────────────────────

async function uploadFile(file) {
  uploadFilename.textContent = file.name;
  uploadProgress.style.display = 'block';
  setProgress(10, 'Uploading file…');

  const formData = new FormData();
  formData.append('file', file);

  let documentId;
  try {
    const res = await fetch('/upload', { method: 'POST', body: formData });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || `Upload failed (${res.status})`);
    }

    documentId = data.document_id;
    setProgress(40, 'File received. Processing…');
  } catch (err) {
    setProgress(0, `❌ ${err.message}`, true);
    return;
  }

  // Poll status until ready or failed
  await pollStatus(documentId);
}

async function pollStatus(documentId) {
  const maxAttempts = 60;   // 60 × 3s = 3 minutes max
  let attempts = 0;

  const interval = setInterval(async () => {
    attempts++;
    try {
      const res  = await fetch(`/status/${documentId}`);
      const data = await res.json();

      if (data.status === 'ready') {
        clearInterval(interval);
        setProgress(100, `✅ Ready — ${data.chunk_count} chunks created`);
        setTimeout(() => {
          uploadProgress.style.display = 'none';
          fileInput.value = '';
        }, 3000);
        loadDocuments();

      } else if (data.status === 'failed') {
        clearInterval(interval);
        setProgress(0, `❌ Processing failed: ${data.error_message}`, true);

      } else {
        // still processing — animate progress bar between 40–85%
        const pct = Math.min(85, 40 + attempts * 2);
        setProgress(pct, 'Embedding document chunks…');
      }
    } catch {
      clearInterval(interval);
      setProgress(0, '❌ Lost connection while checking status.', true);
    }

    if (attempts >= maxAttempts) {
      clearInterval(interval);
      setProgress(0, '❌ Processing timed out. Check server logs.', true);
    }
  }, 3000);
}

function setProgress(pct, message, isError = false) {
  progressBar.style.width = `${pct}%`;
  uploadPct.textContent   = `${pct}%`;
  uploadStatus.textContent = message;
  uploadStatus.style.color = isError ? 'var(--error)' : 'var(--text-muted)';
  progressBar.style.background = isError ? 'var(--error)' : 'var(--accent)';
}

// ── Document list ─────────────────────────────────────────────────

async function loadDocuments() {
  try {
    const res  = await fetch('/documents');
    const data = await res.json();
    renderDocuments(data.documents);
  } catch {
    docList.innerHTML = '<div class="empty-state">⚠️ Could not load documents.</div>';
  }
}

function renderDocuments(docs) {
  if (!docs.length) {
    docList.innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">📭</div>
        No documents uploaded yet.
      </div>`;
    return;
  }

  docList.innerHTML = docs.map(doc => `
    <div class="doc-item">
      <div class="doc-info">
        <div class="doc-name" title="${esc(doc.filename)}">${esc(doc.filename)}</div>
        <div class="doc-meta">
          ${doc.chunk_count != null ? `${doc.chunk_count} chunks` : ''}
          · Uploaded ${formatDate(doc.uploaded_at)}
          ${doc.error_message ? `· <span style="color:var(--error)">${esc(doc.error_message)}</span>` : ''}
        </div>
      </div>
      <div class="doc-actions">
        <span class="badge badge-${doc.status}">${doc.status}</span>
      </div>
    </div>
  `).join('');
}

// ── Helpers ───────────────────────────────────────────────────────

function esc(str) {
  return String(str)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString();
  } catch { return iso; }
}

refreshBtn.addEventListener('click', loadDocuments);

// Load on page open
loadDocuments();
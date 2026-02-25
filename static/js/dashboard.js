document.addEventListener('DOMContentLoaded', async () => {
  if (!API.requireAuth()) return;
  const user = API.getUser();

  await Promise.all([loadDocs(), loadHistory()]);

  // Stats
  const [dr, hr] = await Promise.all([
    API.request('/api/documents'),
    API.request('/api/chat-history')
  ]);
  if (dr && hr) {
    const dd = await dr.json();
    const hd = await hr.json();
    const chunks = (dd.documents||[]).reduce((s,d) => s + (d.chunk_count||0), 0);
    document.getElementById('stat-docs').textContent = dd.total || 0;
    document.getElementById('stat-chats').textContent = hd.total || 0;
    document.getElementById('stat-chunks').textContent = chunks;
    document.getElementById('stat-role').textContent = (user?.role || 'USER').toUpperCase();
  }

  document.getElementById('upload-input').addEventListener('change', handleUpload);
});

async function loadDocs() {
  const res = await API.request('/api/documents');
  if (!res) return;
  const data = await res.json();
  const tbody = document.getElementById('docs-tbody');
  if (!data.documents.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:2rem;color:var(--text-muted);font-family:var(--font-mono);font-size:0.75rem">No documents yet — upload your first file</td></tr>`;
    return;
  }
  const typeColors = {pdf:'var(--red)',docx:'#4a9eff',xlsx:'var(--green)',xls:'var(--green)',csv:'var(--green)',txt:'var(--cyan)',jpg:'var(--amber)',jpeg:'var(--amber)',png:'var(--amber)',gif:'var(--amber)',webp:'var(--amber)'};
  tbody.innerHTML = data.documents.map(d => `
    <tr>
      <td style="color:var(--text-primary);font-weight:500">${esc(d.filename)}</td>
      <td><span class="badge-type" style="color:${typeColors[d.file_type]||'var(--text-muted)'}">${d.file_type.toUpperCase()}</span></td>
      <td style="font-family:var(--font-mono);font-size:0.8rem">${d.chunk_count}</td>
      <td><span class="badge-status badge-${d.status}">${d.status}</span></td>
      <td style="font-family:var(--font-mono);font-size:0.72rem">${new Date(d.upload_time).toLocaleDateString()}</td>
      <td>
        <button class="btn-ghost danger" onclick="deleteDoc(${d.id})" title="Delete">
          <i class="bi bi-trash" style="font-size:0.8rem"></i>
        </button>
      </td>
    </tr>`).join('');
}

async function deleteDoc(id) {
  if (!confirm('Delete this document?')) return;
  const res = await API.request(`/api/documents/${id}`, { method: 'DELETE' });
  if (res && res.ok) loadDocs();
}

async function loadHistory() {
  const res = await API.request('/api/chat-history?per_page=20');
  if (!res) return;
  const data = await res.json();
  const el = document.getElementById('history-panel');
  if (!data.history.length) {
    el.innerHTML = `<div style="text-align:center;padding:2rem;color:var(--text-muted);font-family:var(--font-mono);font-size:0.75rem">No Q&A history. <a href="/chat" style="color:var(--cyan)">Start chatting →</a></div>`;
    return;
  }
  el.innerHTML = data.history.map(h => `
    <div style="padding:1rem 1.25rem;border-bottom:1px solid var(--border)">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;margin-bottom:0.4rem">
        <div style="font-size:0.82rem;color:var(--cyan);font-weight:500;flex:1">${esc(h.question)}</div>
        <button class="btn-ghost danger" onclick="deleteChat(${h.id})" style="flex-shrink:0">
          <i class="bi bi-x" style="font-size:0.9rem"></i>
        </button>
      </div>
      <div style="font-size:0.78rem;color:var(--text-muted);line-height:1.55">
        ${esc(h.answer.slice(0,120))}${h.answer.length>120?'…':''}
      </div>
      <div style="margin-top:0.4rem;font-family:var(--font-mono);font-size:0.62rem;color:var(--text-muted)">${new Date(h.timestamp).toLocaleString()}</div>
    </div>`).join('');
}

async function deleteChat(id) {
  const res = await API.request(`/api/chat-history/${id}`, { method: 'DELETE' });
  if (res && res.ok) loadHistory();
}

async function handleUpload(e) {
  const files = Array.from(e.target.files);
  const alertEl = document.getElementById('upload-alert-dash');
  showDashAlert('Processing ' + files.length + ' file(s)…', 'info');
  for (const file of files) {
    const fd = new FormData();
    fd.append('file', file);
    const res = await API.request('/api/upload', { method: 'POST', body: fd, headers: {} });
    if (res) {
      const data = await res.json();
      if (!res.ok) { showDashAlert('Error: ' + data.error, 'error'); e.target.value=''; return; }
    }
  }
  showDashAlert('Upload complete!', 'success');
  e.target.value = '';
  setTimeout(() => { document.getElementById('upload-alert-dash').innerHTML = ''; }, 3000);
  loadDocs();
}

function showDashAlert(msg, type) {
  const icons = { error:'bi-exclamation-circle', success:'bi-check-circle', info:'bi-info-circle' };
  document.getElementById('upload-alert-dash').innerHTML =
    `<div class="alert-inline ${type}" style="margin:0.75rem 1.25rem"><i class="bi ${icons[type]}"></i>${msg}</div>`;
}

function esc(str) {
  const d = document.createElement('div');
  d.textContent = str || '';
  return d.innerHTML;
}

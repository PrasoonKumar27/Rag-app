document.addEventListener('DOMContentLoaded', async () => {
  if (!API.requireAuth()) return;
  const user = API.getUser();
  if (user?.role !== 'admin') { alert('Admin access required'); window.location.href = '/chat'; return; }

  // Custom tabs
  document.querySelectorAll('.custom-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.custom-tab').forEach(t => t.classList.remove('active'));
      document.querySelectorAll('.tab-content-panel').forEach(p => p.classList.remove('active'));
      tab.classList.add('active');
      document.getElementById('tab-' + tab.dataset.tab).classList.add('active');
    });
  });

  await Promise.all([loadStats(), loadUsers(), loadAdminDocs(), loadLogs()]);

  document.getElementById('log-level-filter').addEventListener('change', loadLogs);
  document.getElementById('refresh-logs-btn').addEventListener('click', loadLogs);
});

async function loadStats() {
  const res = await API.request('/api/admin/stats');
  if (!res) return;
  const d = await res.json();
  const items = [
    { label:'Total Users', value:d.users, icon:'bi-people', color:'var(--cyan)' },
    { label:'Active Users', value:d.active_users, icon:'bi-person-check', color:'var(--green)' },
    { label:'Documents', value:d.documents, icon:'bi-files', color:'var(--amber)' },
    { label:'Q&A Entries', value:d.chat_entries, icon:'bi-chat-dots', color:'var(--red)' },
  ];
  document.getElementById('admin-stats-row').innerHTML = items.map(s => `
    <div class="col-6 col-md-3">
      <div class="stat-card">
        <div class="stat-icon" style="color:${s.color}"><i class="bi ${s.icon}"></i></div>
        <div class="stat-value">${s.value}</div>
        <div class="stat-label">${s.label}</div>
      </div>
    </div>`).join('');
}

async function loadUsers() {
  const res = await API.request('/api/admin/users');
  if (!res) return;
  const data = await res.json();
  const tbody = document.getElementById('users-tbody');
  if (!data.users.length) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:2rem;color:var(--text-muted);font-family:var(--font-mono);font-size:0.75rem">No users</td></tr>`;
    return;
  }
  tbody.innerHTML = data.users.map(u => `
    <tr>
      <td style="font-family:var(--font-mono);font-size:0.75rem;color:var(--text-muted)">${u.id}</td>
      <td style="font-weight:500">${esc(u.name)}</td>
      <td style="font-family:var(--font-mono);font-size:0.78rem">${esc(u.email)}</td>
      <td><span class="badge-status badge-${u.role}">${u.role}</span></td>
      <td><span class="badge-status ${u.is_active ? 'badge-ready' : 'badge-error'}">${u.is_active ? 'Active' : 'Off'}</span></td>
      <td style="font-family:var(--font-mono);font-size:0.72rem;color:var(--text-muted)">${new Date(u.created_at).toLocaleDateString()}</td>
      <td>
        <div style="display:flex;gap:4px">
          <button class="btn-ghost" onclick="toggleUser(${u.id})" title="${u.is_active ? 'Disable' : 'Enable'}">
            <i class="bi bi-${u.is_active ? 'pause-circle' : 'play-circle'}" style="font-size:0.85rem;color:var(--text-muted)"></i>
          </button>
          <button class="btn-ghost danger" onclick="deleteUser(${u.id})" title="Delete">
            <i class="bi bi-trash" style="font-size:0.8rem"></i>
          </button>
        </div>
      </td>
    </tr>`).join('');
}

async function toggleUser(id) {
  const res = await API.request(`/api/admin/users/${id}/toggle`, { method: 'POST' });
  if (res && res.ok) loadUsers();
}

async function deleteUser(id) {
  if (!confirm('Permanently delete this user and all their data?')) return;
  const res = await API.request(`/api/admin/users/${id}`, { method: 'DELETE' });
  if (res && res.ok) { loadUsers(); loadStats(); }
}

async function loadAdminDocs() {
  const res = await API.request('/api/admin/documents');
  if (!res) return;
  const data = await res.json();
  const tbody = document.getElementById('admin-docs-tbody');
  if (!data.documents.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;padding:2rem;color:var(--text-muted);font-family:var(--font-mono);font-size:0.75rem">No documents</td></tr>`;
    return;
  }
  tbody.innerHTML = data.documents.map(d => `
    <tr>
      <td style="font-family:var(--font-mono);font-size:0.72rem;color:var(--text-muted)">${d.id}</td>
      <td style="font-family:var(--font-mono);font-size:0.72rem">${d.user_id}</td>
      <td style="font-weight:500;max-width:160px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(d.filename)}</td>
      <td><span class="badge-type">${d.file_type.toUpperCase()}</span></td>
      <td style="font-family:var(--font-mono);font-size:0.78rem">${d.chunk_count}</td>
      <td><span class="badge-status badge-${d.status}">${d.status}</span></td>
      <td style="font-family:var(--font-mono);font-size:0.72rem;color:var(--text-muted)">${new Date(d.upload_time).toLocaleDateString()}</td>
      <td>
        <button class="btn-ghost danger" onclick="adminDeleteDoc(${d.id})">
          <i class="bi bi-trash" style="font-size:0.8rem"></i>
        </button>
      </td>
    </tr>`).join('');
}

async function adminDeleteDoc(id) {
  if (!confirm('Delete this document?')) return;
  const res = await API.request(`/api/documents/${id}`, { method: 'DELETE' });
  if (res && res.ok) { loadAdminDocs(); loadStats(); }
}

async function loadLogs() {
  const level = document.getElementById('log-level-filter').value;
  const url = `/api/admin/logs?per_page=100${level ? '&level=' + level : ''}`;
  const res = await API.request(url);
  if (!res) return;
  const data = await res.json();
  const tbody = document.getElementById('logs-tbody');
  if (!data.logs.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:2rem;color:var(--text-muted);font-family:var(--font-mono);font-size:0.75rem">No logs</td></tr>`;
    return;
  }
  const levelColor = { INFO:'var(--cyan)', WARNING:'var(--amber)', ERROR:'var(--red)' };
  tbody.innerHTML = data.logs.map(l => `
    <tr>
      <td style="font-family:var(--font-mono);font-size:0.68rem;color:var(--text-muted);white-space:nowrap">${new Date(l.timestamp).toLocaleString()}</td>
      <td style="font-family:var(--font-mono);font-size:0.68rem;font-weight:600;color:${levelColor[l.level]||'var(--text-muted)'}">${l.level}</td>
      <td style="font-size:0.8rem">${esc(l.action)}</td>
      <td style="font-family:var(--font-mono);font-size:0.72rem;color:var(--text-muted)">${l.user_id || '—'}</td>
      <td style="font-size:0.75rem;color:var(--text-muted);max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc((l.details||'').slice(0,80))}</td>
    </tr>`).join('');
}

function esc(str) {
  const d = document.createElement('div');
  d.textContent = str || '';
  return d.innerHTML;
}

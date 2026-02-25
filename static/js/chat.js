/* ═══════════════════════════════════════════════════════════════
   RAG KB — Chat Controller
   Features: SSE Streaming, Voice Input, Feedback, Share,
             URL/YouTube Ingestion, Document Preview,
             Confidence Score, Cost Tracker, Memory
   ═══════════════════════════════════════════════════════════════ */

const FILE_ICONS = {
  pdf:"bi-file-earmark-pdf", docx:"bi-file-earmark-word",
  xlsx:"bi-file-earmark-excel", xls:"bi-file-earmark-excel",
  csv:"bi-file-earmark-spreadsheet", txt:"bi-file-earmark-text",
  jpg:"bi-file-earmark-image", jpeg:"bi-file-earmark-image",
  png:"bi-file-earmark-image", gif:"bi-file-earmark-image",
  webp:"bi-file-earmark-image", url:"bi-globe2", youtube:"bi-youtube",
};
const FILE_COLORS = {
  pdf:"var(--rose)", docx:"#60A5FA", xlsx:"var(--sage)", xls:"var(--sage)",
  csv:"var(--sage)", txt:"var(--cyan)", jpg:"var(--amber)", jpeg:"var(--amber)",
  png:"var(--amber)", gif:"var(--amber)", webp:"var(--amber)",
  url:"var(--cyan)", youtube:"#FF4444",
};

// Session state
let sessionId  = "session_" + Date.now();
let sessionCost = 0;
let msgCount   = 0;

document.addEventListener("DOMContentLoaded", async () => {
  if (!API.requireAuth()) return;

  const user = API.getUser();
  if (user) {
    document.getElementById("user-name").textContent = user.name;
    document.getElementById("user-role").textContent = user.role;
    if (user.role === "admin") document.getElementById("admin-link-item").style.display = "";
  }

  // Mobile sidebar
  document.getElementById("open-sidebar").addEventListener("click", () =>
    document.getElementById("sidebar").classList.add("open"));
  document.getElementById("close-sidebar").addEventListener("click", () =>
    document.getElementById("sidebar").classList.remove("open"));

  await loadDocuments();

  // Ingest tabs
  document.querySelectorAll(".ingest-tab").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".ingest-tab").forEach(b => b.classList.remove("active"));
      ["pane-file","pane-url","pane-yt"].forEach(id => document.getElementById(id).style.display="none");
      btn.classList.add("active");
      document.getElementById("pane-"+btn.dataset.pane).style.display="";
    });
  });

  // File upload
  document.getElementById("file-input").addEventListener("change", handleFileUpload);

  // URL ingestion
  document.getElementById("url-submit-btn").addEventListener("click", () => ingestURL("url"));
  document.getElementById("url-input").addEventListener("keydown", e => { if(e.key==="Enter") ingestURL("url"); });

  // YouTube ingestion
  document.getElementById("yt-submit-btn").addEventListener("click", () => ingestURL("yt"));
  document.getElementById("yt-input").addEventListener("keydown", e => { if(e.key==="Enter") ingestURL("yt"); });

  // Suggestions
  document.querySelectorAll(".suggestion-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      const input = document.getElementById("question-input");
      input.value = btn.dataset.q;
      input.dispatchEvent(new Event("input"));
      input.focus();
    });
  });

  // Text input
  const qi = document.getElementById("question-input");
  const sb = document.getElementById("send-btn");
  qi.addEventListener("input", () => {
    sb.disabled = !qi.value.trim();
    qi.style.height = "auto";
    qi.style.height = Math.min(qi.scrollHeight, 150) + "px";
  });
  qi.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!sb.disabled) sendMessage(); }
  });
  sb.addEventListener("click", sendMessage);
  document.getElementById("load-history-btn").addEventListener("click", loadHistory);

  // Voice input
  setupVoice();
});

/* ── Documents ──────────────────────────────────────────────────── */
async function loadDocuments() {
  const res = await API.request("/api/documents");
  if (!res) return;
  const data = await res.json();
  window._docs = data.documents || [];
  renderDocList(window._docs);
  renderDocFilter(window._docs);
}

function renderDocList(docs) {
  const list = document.getElementById("doc-list");
  if (!docs.length) {
    list.innerHTML = `<div style="font-size:12px;color:var(--text-3);text-align:center;padding:16px 0;line-height:1.6">
      No documents yet.<br/>Upload files, paste a URL,<br/>or drop a YouTube link.
    </div>`;
    return;
  }
  list.innerHTML = docs.map(d => {
    const icon  = FILE_ICONS[d.file_type]  || "bi-file-earmark";
    const color = FILE_COLORS[d.file_type] || "var(--text-3)";
    const statusColor = {ready:"var(--sage)",processing:"var(--amber)",error:"var(--rose)"}[d.status]||"var(--text-3)";
    const previewable = ["pdf","txt","jpg","jpeg","png","gif","webp"].includes(d.file_type);
    return `<div class="doc-item" data-id="${d.id}">
      <i class="bi ${icon} doc-icon" style="color:${color}"></i>
      <span class="doc-name" title="${d.filename}">${d.filename}</span>
      <span style="font-size:10px;color:${statusColor};font-weight:600;flex-shrink:0">
        ${d.status==="ready"?d.chunk_count:d.status}
      </span>
      ${previewable?`<button class="doc-del" onclick="previewDoc(${d.id},'${escHtml(d.filename)}')" title="Preview" style="opacity:1;color:var(--text-3)"><i class="bi bi-eye"></i></button>`:""}
      <button class="doc-del del-doc-btn" data-id="${d.id}" title="Delete"><i class="bi bi-trash"></i></button>
    </div>`;
  }).join("");
  list.querySelectorAll(".del-doc-btn").forEach(btn =>
    btn.addEventListener("click", e => { e.stopPropagation(); deleteDoc(+btn.dataset.id); }));
}

function renderDocFilter(docs) {
  const sel = document.getElementById("doc-filter");
  sel.innerHTML = `<option value="">All Documents</option>` +
    docs.filter(d=>d.status==="ready").map(d=>`<option value="${d.id}">${d.filename}</option>`).join("");
}

async function deleteDoc(id) {
  if (!confirm("Delete this document?")) return;
  const res = await API.request(`/api/documents/${id}`, {method:"DELETE"});
  if (res?.ok) loadDocuments();
}

function previewDoc(docId, filename) {
  document.getElementById("preview-title").textContent = filename;
  document.getElementById("preview-frame").src = `/api/documents/${docId}/preview?token=${localStorage.getItem("access_token")}`;
  new bootstrap.Modal(document.getElementById("previewModal")).show();
}

/* ── URL / YouTube ingestion ───────────────────────────────────── */
async function ingestURL(type) {
  const input = document.getElementById(type==="url"?"url-input":"yt-input");
  const url   = input.value.trim();
  if (!url) return;

  const prog = document.getElementById("upload-progress");
  prog.style.display = "block";

  const res = await API.request("/api/ingest-url", {
    method:"POST", body:JSON.stringify({url})
  });
  prog.style.display = "none";

  if (res) {
    const data = await res.json();
    if (!res.ok) alert(`Error: ${data.error}`);
    else { input.value=""; await loadDocuments(); }
  }
}

async function handleFileUpload(e) {
  const files = Array.from(e.target.files);
  if (!files.length) return;
  const prog = document.getElementById("upload-progress");
  prog.style.display = "block";
  for (const file of files) {
    const fd = new FormData(); fd.append("file", file);
    const res = await API.request("/api/upload", {method:"POST",body:fd,headers:{}});
    if (res) { const d=await res.json(); if(!res.ok) alert(`Error: ${d.error}`); }
  }
  prog.style.display = "none";
  e.target.value = "";
  await loadDocuments();
}

/* ── Voice Input ─────────────────────────────────────────────────── */
function setupVoice() {
  const voiceBtn = document.getElementById("voice-btn");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition) {
    voiceBtn.style.display = "none";
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  let listening = false;

  recognition.onresult = (e) => {
    const transcript = Array.from(e.results).map(r=>r[0].transcript).join("");
    const input = document.getElementById("question-input");
    input.value = transcript;
    input.dispatchEvent(new Event("input"));
  };
  recognition.onend = () => {
    listening = false;
    voiceBtn.style.color = "";
    voiceBtn.querySelector("i").className = "bi bi-mic";
  };

  voiceBtn.addEventListener("click", () => {
    if (listening) { recognition.stop(); return; }
    listening = true;
    voiceBtn.style.color = "var(--rose)";
    voiceBtn.querySelector("i").className = "bi bi-mic-fill";
    recognition.start();
  });
}

/* ── Chat ────────────────────────────────────────────────────────── */
async function sendMessage() {
  const input   = document.getElementById("question-input");
  const question = input.value.trim();
  if (!question) return;

  const docFilterId = document.getElementById("doc-filter").value || null;
  const useStream   = document.getElementById("stream-toggle").checked;

  const welcome = document.getElementById("welcome-screen");
  if (welcome) welcome.style.display = "none";
  msgCount++;

  appendMsg("user", question);
  input.value = ""; input.style.height="auto";
  document.getElementById("send-btn").disabled = true;
  setStatus("thinking","Thinking…");

  if (useStream) {
    await sendStreaming(question, docFilterId);
  } else {
    await sendNonStreaming(question, docFilterId);
  }
  setStatus("ready","Ready");
}

/* ── Non-streaming ─────────────────────────────────────────────── */
async function sendNonStreaming(question, docFilterId) {
  const typingId = appendTyping();
  try {
    const body = {question, session_id: sessionId};
    if (docFilterId) body.document_id = +docFilterId;
    const res  = await API.request("/api/ask", {method:"POST",body:JSON.stringify(body)});
    removeTyping(typingId);
    if (!res) return;
    const data = await res.json();
    if (!res.ok) appendAI(`❌ ${data.error}`, [], [], null, 0, 0, 0, false);
    else {
      updateCost(data.cost_usd||0);
      appendAI(data.answer, data.source_chunks||[], data.source_documents||[],
               data.mode, data.confidence||0, data.latency_ms||0,
               data.cost_usd||0, data.cached||false, data.id);
    }
  } catch(e) { removeTyping(typingId); appendAI(`❌ ${e.message}`,[],[],null,0,0,0,false); }
}

/* ── Streaming ─────────────────────────────────────────────────── */
async function sendStreaming(question, docFilterId) {
  const body = {question, session_id: sessionId};
  if (docFilterId) body.document_id = +docFilterId;

  const token = localStorage.getItem("access_token");
  const res   = await fetch("/api/ask/stream", {
    method:"POST",
    headers:{"Content-Type":"application/json","Authorization":`Bearer ${token}`},
    body:JSON.stringify(body)
  });

  if (!res.ok) { appendAI("❌ Streaming failed",[],[],null,0,0,0,false); return; }

  const bubbleId = "stream-" + Date.now();
  appendStreamBubble(bubbleId);

  const reader  = res.body.getReader();
  const decoder = new TextDecoder();
  let   buffer  = "";

  while (true) {
    const {done, value} = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, {stream:true});
    const lines = buffer.split("\n");
    buffer = lines.pop();

    for (const line of lines) {
      if (!line.startsWith("data:")) continue;
      try {
        const data = JSON.parse(line.slice(5).trim());
        if (data.token !== undefined) {
          appendTokenToStream(bubbleId, data.token);
        }
        if (data.done) {
          finalizeStream(bubbleId, data);
          updateCost(0); // streaming doesn't track cost yet
        }
      } catch(_) {}
    }
  }
}

function appendStreamBubble(id) {
  const container = document.getElementById("messages");
  const div = document.createElement("div");
  div.className = "msg-row ai"; div.id = id;
  div.innerHTML = `<div class="msg-avatar"><i class="bi bi-cpu-fill"></i></div>
    <div class="msg-content">
      <div class="msg-bubble" id="${id}-text"></div>
      <div class="msg-meta" id="${id}-meta" style="display:none"></div>
    </div>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function appendTokenToStream(id, token) {
  const el = document.getElementById(`${id}-text`);
  if (!el) return;
  el.innerHTML += token.replace(/\n/g,"<br/>");
  document.getElementById("messages").scrollTop = 999999;
}

function finalizeStream(id, data) {
  const el   = document.getElementById(`${id}-text`);
  const meta = document.getElementById(`${id}-meta`);
  if (!el) return;

  // Add mode badge, feedback, sources, share
  const modeBadge = buildModeBadge(data.mode);
  const actionsHtml = buildActions(data.chat_id, data.source_chunks||[], data.source_documents||[]);
  const statsHtml   = buildStats(0, data.latency_ms||0, data.cached||false);

  // Prepend badge
  if (modeBadge) el.innerHTML = modeBadge + el.innerHTML;
  el.innerHTML += actionsHtml;
  if (meta) { meta.innerHTML = statsHtml; meta.style.display="flex"; }
}

/* ── Message helpers ────────────────────────────────────────────── */
function appendMsg(role, text) {
  const container = document.getElementById("messages");
  const div = document.createElement("div");
  div.className = `msg-row ${role}`;
  const avatar = role==="user"
    ? `<div class="msg-avatar"><i class="bi bi-person-fill"></i></div>`
    : `<div class="msg-avatar"><i class="bi bi-cpu-fill"></i></div>`;
  div.innerHTML = `${avatar}<div class="msg-content">
    <div class="msg-bubble">${text.replace(/\n/g,"<br/>")}</div>
    <div class="msg-meta">${new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</div>
  </div>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function appendAI(text, sourceChunks=[], sourceDocs=[], mode=null,
                  confidence=0, latencyMs=0, costUsd=0, cached=false, chatId=null) {
  const container = document.getElementById("messages");
  const div = document.createElement("div");
  div.className = "msg-row ai";

  const modeBadge  = buildModeBadge(mode);
  const confBar    = confidence>0 ? buildConfBar(confidence) : "";
  const actionsHtml= buildActions(chatId, sourceChunks, sourceDocs);
  const statsHtml  = buildStats(costUsd, latencyMs, cached);

  div.innerHTML = `<div class="msg-avatar"><i class="bi bi-cpu-fill"></i></div>
    <div class="msg-content">
      <div class="msg-bubble">${modeBadge}${text.replace(/\n/g,"<br/>")}${confBar}${actionsHtml}</div>
      <div class="msg-meta">${statsHtml}</div>
    </div>`;

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function buildModeBadge(mode) {
  if (!mode) return "";
  if (mode==="general_knowledge")  return `<div><span class="mode-badge general"><i class="bi bi-globe2"></i> General Knowledge</span></div>`;
  if (mode==="document_grounded")  return `<div><span class="mode-badge doc"><i class="bi bi-file-earmark-check"></i> From Your Documents</span></div>`;
  return "";
}

function buildConfBar(confidence) {
  const pct = Math.round(Math.min(confidence * 120, 100)); // scale 0-1 score to visual width
  return `<div class="confidence-bar" title="Relevance confidence: ${(confidence*100).toFixed(1)}%">
    <div class="confidence-fill" style="width:${pct}%"></div>
  </div>`;
}

function buildActions(chatId, sourceChunks, sourceDocs) {
  const srcBtn = sourceChunks?.length
    ? `<button class="action-btn" onclick="openSources(${JSON.stringify(sourceChunks).replace(/"/g,'&quot;')})">
        <i class="bi bi-file-earmark-text"></i> ${sourceChunks.length} source${sourceChunks.length>1?"s":""}
       </button>` : "";
  const shareBtn = chatId
    ? `<button class="action-btn" onclick="shareChat(${chatId}, this)"><i class="bi bi-share"></i> Share</button>` : "";
  const upBtn   = chatId ? `<button class="feedback-btn" id="up-${chatId}" onclick="submitFeedback(${chatId},'up')"><i class="bi bi-hand-thumbs-up"></i></button>` : "";
  const downBtn = chatId ? `<button class="feedback-btn" id="dn-${chatId}" onclick="submitFeedback(${chatId},'down')"><i class="bi bi-hand-thumbs-down"></i></button>` : "";
  return `<div class="msg-actions">${srcBtn}${shareBtn}${upBtn}${downBtn}</div>`;
}

function buildStats(costUsd, latencyMs, cached) {
  const time = new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
  const lat  = latencyMs ? `<span class="stat-chip"><i class="bi bi-lightning"></i> ${latencyMs}ms</span>` : "";
  const cost = costUsd   ? `<span class="stat-chip"><i class="bi bi-coin"></i> $${costUsd.toFixed(5)}</span>` : "";
  const hit  = cached    ? `<span class="stat-chip cached-chip"><i class="bi bi-lightning-charge-fill"></i> cached</span>` : "";
  return `${time} ${lat}${cost}${hit}`;
}

function appendTyping() {
  const container = document.getElementById("messages");
  const id = "t" + Date.now();
  const div = document.createElement("div");
  div.className = "msg-row ai"; div.id = id;
  div.innerHTML = `<div class="msg-avatar"><i class="bi bi-cpu-fill"></i></div>
    <div class="msg-content"><div class="msg-bubble">
      <div class="typing-bubble"><div class="t-dot"></div><div class="t-dot"></div><div class="t-dot"></div></div>
    </div></div>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  return id;
}

function removeTyping(id) { const el=document.getElementById(id); if(el) el.remove(); }

/* ── Feedback ────────────────────────────────────────────────────── */
async function submitFeedback(chatId, rating) {
  const res = await API.request("/api/feedback", {
    method:"POST", body:JSON.stringify({chat_id:chatId, rating})
  });
  if (res?.ok) {
    document.getElementById(`up-${chatId}`)?.classList.toggle("active-up",   rating==="up");
    document.getElementById(`dn-${chatId}`)?.classList.toggle("active-down", rating==="down");
  }
}

/* ── Share ───────────────────────────────────────────────────────── */
async function shareChat(chatId, btn) {
  const res = await API.request(`/api/chat/${chatId}/share`, {method:"POST"});
  if (!res?.ok) return;
  const data = await res.json();
  const url  = window.location.origin + data.share_url;
  await navigator.clipboard.writeText(url).catch(()=>{});
  const orig = btn.innerHTML;
  btn.innerHTML = `<i class="bi bi-check2"></i> Copied!`;
  setTimeout(()=>btn.innerHTML=orig, 2000);
}

/* ── Sources panel ───────────────────────────────────────────────── */
function openSources(chunks) {
  document.getElementById("sources-content").innerHTML = chunks.map(c => `
    <div class="source-chunk">
      <div class="source-chunk-head">
        <i class="bi bi-file-earmark-text" style="color:var(--cyan)"></i>
        <strong>${c.filename||"Document"}</strong>
        <span class="source-score">score ${c.score?.toFixed(3)||"—"}</span>
      </div>
      <div class="source-chunk-body">${escHtml(c.text)}</div>
    </div>`).join("");
  new bootstrap.Offcanvas(document.getElementById("sourcesOffcanvas")).show();
}

/* ── Status & cost ─────────────────────────────────────────────── */
function setStatus(state, label) {
  document.getElementById("status-dot").className = "status-dot"+(state==="thinking"?" thinking":"");
  document.getElementById("status-text").textContent = label;
}

function updateCost(cost) {
  sessionCost += cost;
  const chip = document.getElementById("cost-chip");
  chip.style.display = sessionCost>0 ? "flex" : "none";
  document.getElementById("session-cost").textContent = `$${sessionCost.toFixed(5)}`;
}

/* ── History ─────────────────────────────────────────────────────── */
async function loadHistory() {
  const res = await API.request("/api/chat-history?per_page=20");
  if (!res) return;
  const data = await res.json();
  const list = document.getElementById("history-list");
  if (!data.history.length) {
    list.innerHTML = `<div style="font-size:12px;color:var(--text-3);text-align:center;padding:12px 0">No history</div>`;
    return;
  }
  list.innerHTML = data.history.map(h =>
    `<div class="history-item" title="${h.question}">
      <i class="bi bi-chat-right-text" style="font-size:10px;margin-right:5px"></i>
      ${h.question.slice(0,42)}${h.question.length>42?"…":""}</div>`).join("");
}

function escHtml(str) { const d=document.createElement("div"); d.textContent=str; return d.innerHTML; }

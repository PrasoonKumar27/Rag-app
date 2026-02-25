# 🧠 RAG Knowledge Base — Complete Documentation

> A production-grade, zero-setup AI-powered Knowledge Base built with Flask, FAISS, LangChain, and Gemini. Upload any document, ask questions, and get grounded AI answers with source citations.

---

## ⚡ Quick Start

```bash
# 1. Install all dependencies
pip install -r requirements.txt

# 2. Configure your environment
cp .env.example .env
# Edit .env — your GEMINI_API_KEY is already set

# 3. Launch
python app.py
```

Open **http://localhost:5000**

Default admin login: `admin@ragkb.local` / `admin1234`

---

## 📁 Project Structure

```
rag_app/
│
├── app.py                        # Flask app factory + entry point
├── config.py                     # All configuration (env-based)
├── extensions.py                 # Flask extensions (db, jwt, bcrypt)
├── models.py                     # All SQLAlchemy database models
├── requirements.txt              # Python dependencies
├── .env                          # Environment variables (API keys, settings)
│
├── blueprints/                   # Flask route modules (Blueprint pattern)
│   ├── auth.py                   # Register, login, logout, token refresh
│   ├── documents.py              # File upload, URL/YouTube ingestion, delete, preview
│   ├── rag_routes.py             # Ask, stream, feedback, share, export, analytics
│   ├── admin.py                  # Admin-only user and system management
│   └── ui.py                     # HTML page rendering routes
│
├── rag/                          # Core AI/RAG engine
│   ├── pipeline.py               # Master pipeline: extract→chunk→embed→retrieve→rerank→generate
│   ├── embeddings.py             # Embedding provider abstraction (local/Gemini/OpenAI)
│   └── vector_store.py           # Hybrid FAISS + BM25 index management
│
├── templates/                    # Jinja2 HTML templates
│   ├── base.html                 # Shared layout (fonts, CSS, JS imports)
│   ├── login.html                # Login page
│   ├── register.html             # Registration page
│   ├── chat.html                 # Main chat interface
│   ├── dashboard.html            # User document + history dashboard
│   ├── admin.html                # Admin panel
│   ├── analytics.html            # Observability dashboard
│   └── shared.html               # Public shared answer page
│
├── static/
│   ├── css/style.css             # Full design system (1000+ lines)
│   └── js/
│       ├── api.js                # JWT-aware fetch utility + auto-refresh
│       ├── chat.js               # Chat controller (streaming, voice, feedback, share)
│       ├── dashboard.js          # Dashboard controller
│       └── admin.js              # Admin panel controller
│
├── uploads/                      # Uploaded files (auto-created)
├── vector_store/                 # FAISS indices + BM25 indices (auto-created)
├── logs/                         # App logs (auto-created)
└── rag_app.db                    # SQLite database (auto-created)
```

---

## 🏗️ Tech Stack — Every Tool Explained

### Backend Framework

| Tool | Version | Purpose |
|------|---------|---------|
| **Flask** | 3.0.3 | Lightweight Python web framework. Handles HTTP routing, request/response lifecycle, template rendering via Jinja2 |
| **Flask-SQLAlchemy** | 3.1.1 | ORM (Object-Relational Mapper) that maps Python classes to SQLite tables. Handles all DB queries |
| **Flask-JWT-Extended** | 4.6.0 | JSON Web Token authentication. Issues access tokens (1hr) and refresh tokens (30 days), validates them on protected routes |
| **Flask-Bcrypt** | 1.0.1 | Password hashing using bcrypt algorithm. Stores only hashed passwords, never plaintext |
| **python-dotenv** | 1.0.1 | Loads environment variables from `.env` file into `os.environ` at startup |
| **Werkzeug** | 3.0.3 | WSGI utility library used by Flask. Provides `secure_filename()` for safe file naming |

### Database

| Tool | Purpose |
|------|---------|
| **SQLite** | Zero-setup file-based SQL database. Stores users, documents, chat history, feedback, cache, usage logs. No server needed |
| **SQLAlchemy** | SQL toolkit powering Flask-SQLAlchemy. Handles connection pooling, migrations via `db.create_all()` |

### AI / LLM Layer

| Tool | Version | Purpose |
|------|---------|---------|
| **Google Gemini API** | `google-generativeai 0.7.2` | Primary LLM for answer generation. Uses `gemini-2.0-flash` model. Also used for vision-based image text extraction |
| **OpenAI API** | `openai 1.40.0` | Optional alternative LLM (GPT-4o-mini). Switchable via `LLM_PROVIDER=openai` in `.env` |
| **sentence-transformers** | 3.0.1 | Runs local CPU-based embedding model (`all-MiniLM-L6-v2`) to convert text chunks into 384-dimensional vectors. No API key needed |

### RAG Pipeline

| Tool | Version | Purpose |
|------|---------|---------|
| **LangChain** | 0.2.16 | Provides `RecursiveCharacterTextSplitter` — intelligently splits text at paragraph/sentence boundaries with configurable overlap |
| **langchain-text-splitters** | 0.2.4 | LangChain's dedicated text splitting subpackage |
| **FAISS (faiss-cpu)** | 1.8.0 | Facebook AI Similarity Search. Stores embedding vectors and performs lightning-fast cosine similarity search. Each document gets its own `.index` file |
| **rank-bm25** | 0.2.2 | BM25 (Best Match 25) keyword search algorithm. Complements FAISS with term-frequency-based matching. Combined as hybrid search |
| **tiktoken** | 0.7.0 | OpenAI's tokenizer. Used for accurate token counting and context window management |

### Re-Ranking

| Tool | Purpose |
|------|---------|
| **sentence-transformers CrossEncoder** | `cross-encoder/ms-marco-MiniLM-L-6-v2` model. After retrieval, re-scores each (question, chunk) pair for much higher precision. Automatically downloaded on first use |

### Document Ingestion

| Tool | Version | Purpose |
|------|---------|---------|
| **pdfplumber** | 0.11.2 | Primary PDF text extractor. Handles tables, columns, multi-page PDFs accurately |
| **PyPDF2** | 3.0.1 | Fallback PDF extractor when pdfplumber fails |
| **python-docx** | 1.1.2 | Extracts text from Word `.docx` files including tables and formatted paragraphs |
| **openpyxl** | 3.1.5 | Excel file reader used by pandas for `.xlsx` parsing |
| **pandas** | 2.2.2 | Parses Excel (`.xlsx`, `.xls`) and CSV files into structured text for indexing |
| **Pillow** | 10.4.0 | Python image library. Opens JPG/PNG/GIF/WEBP files for OCR processing |
| **pytesseract** | 0.3.13 | Python wrapper for Tesseract OCR engine. Extracts text from images locally |
| **beautifulsoup4** | 4.12.3 | HTML parser for web URL scraping. Strips navigation/scripts and extracts main content |
| **requests** | 2.32.3 | HTTP library for fetching web pages and YouTube transcripts |
| **youtube-transcript-api** | 0.6.2 | Fetches timestamped transcripts from YouTube videos without any API key |

### Export & Reporting

| Tool | Version | Purpose |
|------|---------|---------|
| **reportlab** | 4.2.2 | Generates formatted PDF exports of chat history with Q&A, timestamps, cost data |

### Frontend

| Tool | Purpose |
|------|---------|
| **Jinja2** | Flask's built-in templating engine. Renders HTML server-side with Python variables |
| **Bootstrap 5.3** | CSS framework via CDN. Used for modals, offcanvas, dropdowns, responsive grid |
| **Bootstrap Icons** | Icon library via CDN. 1,800+ icons used throughout the UI |
| **Google Fonts (Syne + DM Sans)** | Syne: display/heading font (geometric, bold). DM Sans: body font (clean, readable) |
| **Web Speech API** | Browser-native voice recognition. No library needed. Used for voice input feature |
| **Server-Sent Events (SSE)** | Browser-native streaming protocol. Used for real-time token-by-token response streaming |

---

## 🗄️ Database Models — All 7 Tables

### 1. `User`
Stores registered accounts.
```
id            → Primary key
name          → Full name
email         → Unique login email
password_hash → Bcrypt hashed password (never stored plaintext)
role          → "admin" or "user"
is_active     → Account enabled/disabled toggle
created_at    → Registration timestamp
```

### 2. `Document`
Tracks every uploaded/ingested document.
```
id                → Primary key
user_id           → Owner (foreign key → User)
filename          → Stored filename (UUID-based, safe)
original_filename → Display name shown in UI
file_type         → pdf, txt, docx, xlsx, xls, csv, jpg, png, gif, webp, url, youtube
upload_time       → Ingestion timestamp
chunk_count       → Number of text chunks created
vector_index_path → Path to FAISS .index file
file_size         → Bytes (0 for URL/YouTube)
status            → "processing" | "ready" | "error"
source_url        → Original URL (for web/YouTube ingestion)
```

### 3. `ChatHistory`
Every question and answer, with full metadata.
```
id                 → Primary key
user_id            → Who asked (foreign key → User)
session_id         → Groups messages into conversations for memory
question           → The user's question text
answer             → The AI's generated answer
source_chunks      → JSON array of chunks used (text, score, filename)
source_documents   → JSON array of document names used
mode               → "document_grounded" | "general_knowledge" | "no_documents"
confidence         → Float 0-1, average retrieval similarity score
input_tokens       → Tokens sent to LLM
output_tokens      → Tokens generated by LLM
latency_ms         → Total response time in milliseconds
cost_usd           → Estimated USD cost of the LLM call
cached             → Whether answer came from semantic cache
share_token        → UUID token for public share URL (null if not shared)
timestamp          → When the question was asked
document_filter_id → Optional single-document filter used
```

### 4. `Feedback`
Thumbs up/down ratings on answers.
```
id         → Primary key
chat_id    → Which answer was rated (foreign key → ChatHistory)
user_id    → Who rated it (foreign key → User)
rating     → "up" or "down"
comment    → Optional text comment
created_at → When feedback was submitted
```

### 5. `SemanticCache`
Caches answers to avoid redundant LLM calls.
```
id            → Primary key
question      → The cached question text
answer        → The cached answer
embedding     → JSON float array of question embedding vector
source_chunks → JSON array of source chunks
mode          → Answer mode
confidence    → Confidence score
doc_ids_key   → Sorted document ID set (cache is per-user document set)
hits          → How many times this cache entry was reused
created_at    → When first cached
```

### 6. `LLMUsage`
Full audit log of every LLM API call.
```
id            → Primary key
user_id       → Who triggered the call
provider      → "gemini" | "openai" | "local"
model         → Exact model name (e.g. "gemini-2.0-flash")
input_tokens  → Prompt tokens consumed
output_tokens → Completion tokens generated
cost_usd      → Calculated USD cost
latency_ms    → API response time
cached        → Whether served from cache
endpoint      → "ask" | "ask_stream" | "ingest"
timestamp     → When the call was made
```

### 7. `SystemLog`
Admin audit trail of all system actions.
```
id        → Primary key
level     → "INFO" | "WARNING" | "ERROR"
action    → Action name (e.g. "UPLOAD", "USER_LOGIN", "DELETE_DOC")
user_id   → Who performed the action
details   → Additional context string
timestamp → When it happened
```

### 8. `TokenBlocklist`
Tracks invalidated JWT tokens (logout).
```
id         → Primary key
jti        → JWT ID (unique token identifier)
created_at → When token was revoked
```

---

## 🔌 Complete API Reference

### Authentication
```
POST   /api/register          Create new user account
POST   /api/login             Login → returns access_token + refresh_token
POST   /api/refresh           Exchange refresh token for new access token
POST   /api/logout            Revoke current token (adds to blocklist)
GET    /api/me                Get current user profile
```

### Documents
```
POST   /api/upload            Upload PDF/TXT/DOCX/XLSX/CSV/image file
POST   /api/ingest-url        Ingest a web URL or YouTube link
GET    /api/documents         List user's documents (paginated)
DELETE /api/documents/<id>    Delete document + FAISS index + file
GET    /api/documents/<id>/preview   Stream file for browser preview
```

### RAG / Chat
```
POST   /api/ask               Ask a question (non-streaming, full response)
POST   /api/ask/stream        Ask a question (SSE streaming, token-by-token)
GET    /api/chat-history      Get Q&A history (paginated, filterable)
DELETE /api/chat-history/<id> Delete a single history entry
GET    /api/chat-history/export-pdf   Download all history as formatted PDF
POST   /api/feedback          Submit thumbs up/down on an answer
POST   /api/chat/<id>/share   Generate public share link for an answer
GET    /share/<token>         View a publicly shared answer (no login required)
GET    /api/analytics         Get usage stats, cost, cache metrics, feedback
```

### Admin (Admin role required)
```
GET    /api/admin/users                List all users (paginated)
DELETE /api/admin/users/<id>           Permanently delete user + all data
POST   /api/admin/users/<id>/toggle    Enable/disable user account
POST   /api/admin/users/<id>/role      Change user role (admin/user)
GET    /api/admin/documents            List all documents across all users
GET    /api/admin/logs                 System audit logs (filterable by level)
GET    /api/admin/stats                System-wide counts and statistics
```

### Pages (HTML)
```
GET    /                  Redirects to /chat
GET    /login             Login page
GET    /register          Registration page
GET    /chat              Main chat interface
GET    /dashboard         User dashboard
GET    /analytics         Observability dashboard
GET    /admin             Admin panel
GET    /share/<token>     Shared answer page (public)
```

---

## 🧠 RAG Pipeline — Step by Step

### Ingestion (when you upload a file)
```
1. File received → UUID-safe filename → saved to /uploads/
2. Text extracted based on file type:
   - PDF       → pdfplumber → PyPDF2 fallback
   - DOCX      → python-docx (paragraphs + tables)
   - XLSX/XLS  → pandas (all sheets, all rows)
   - CSV       → pandas
   - TXT       → direct read
   - Images    → pytesseract OCR → Gemini Vision fallback
   - URL       → requests + BeautifulSoup scrape
   - YouTube   → youtube-transcript-api (timestamped)
3. Text cleaned (remove non-printable chars, normalize whitespace)
4. LangChain RecursiveCharacterTextSplitter:
   - chunk_size: 800 chars (configurable)
   - overlap: 150 chars (configurable)
   - Splits at: paragraphs → sentences → words
5. sentence-transformers encodes all chunks → 384-dim float32 vectors
6. FAISS IndexFlatIP built and saved to /vector_store/doc_<id>.index
7. BM25 index built and saved to /vector_store/doc_<id>_bm25.pkl
8. Chunk metadata saved to /vector_store/doc_<id>_meta.json
9. Document.status updated to "ready", chunk_count saved to DB
```

### Query (when you ask a question)
```
1. Check SemanticCache:
   - Embed question → compare cosine similarity to cached embeddings
   - If similarity ≥ 0.93 → return cached answer instantly (⚡ cached)

2. Embed question with sentence-transformers (same model as ingestion)

3. Hybrid search across all user's document indices:
   - FAISS: top-K dense vector similarity scores (normalized 0-1)
   - BM25:  keyword matching scores (normalized 0-1)
   - Combined: score = 0.7 × dense + 0.3 × BM25 (HYBRID_ALPHA)
   - Fetches 2× TOP_K chunks for re-ranking input

4. Cross-encoder re-ranking:
   - cross-encoder/ms-marco-MiniLM-L-6-v2 scores each (question, chunk) pair
   - Re-sorts by semantic relevance
   - Keeps final TOP_K chunks

5. Similarity threshold filter:
   - Chunks scoring below SIMILARITY_THRESHOLD (0.25) considered "not found"
   - If no good chunks + ALLOW_GENERAL_KNOWLEDGE=true → switches to general knowledge mode

6. Context window management:
   - Truncates to MAX_CONTEXT_TOKENS (3000) budget
   - Approx: 1 token ≈ 4 characters

7. Conversation memory:
   - Last 6 turns from same session_id fetched from ChatHistory
   - Prepended to prompt as conversation history

8. Prompt assembled:
   - System instruction (strict or hybrid mode)
   - Conversation history (if any)
   - Context chunks with chunk number + doc ID
   - User question

9. LLM call (Gemini / OpenAI):
   - Streaming: yields tokens via SSE → browser renders in real-time
   - Non-streaming: waits for full response

10. Response saved to ChatHistory with:
    - Token counts, cost, latency, confidence, mode, source chunks

11. Store in SemanticCache for future similar questions
```

---

## ⚙️ Environment Variables Reference

```env
# Core Security
SECRET_KEY                Flask session secret (change in production)
JWT_SECRET_KEY            JWT signing secret (change in production)

# LLM Provider: "gemini" | "openai" | "local"
LLM_PROVIDER=gemini

# Embedding Provider: "local" | "gemini" | "openai"
EMBEDDING_PROVIDER=local

# API Keys
GEMINI_API_KEY            Google Gemini API key
OPENAI_API_KEY            OpenAI API key (optional)

# Model Selection
GEMINI_MODEL=gemini-2.0-flash
OPENAI_MODEL=gpt-4o-mini
LOCAL_EMBEDDING_MODEL=all-MiniLM-L6-v2

# RAG Tuning
TOP_K_CHUNKS=5            How many chunks to retrieve
CHUNK_SIZE=800            Characters per chunk
CHUNK_OVERLAP=150         Overlap between chunks
MAX_CONTEXT_TOKENS=3000   Max tokens in LLM context
SIMILARITY_THRESHOLD=0.25 Min score to count as "found in docs"
HYBRID_ALPHA=0.7          Vector vs BM25 weight (1.0=pure vector)
USE_RERANKER=true         Enable cross-encoder re-ranking

# Behaviour
ALLOW_GENERAL_KNOWLEDGE=true   Fall back to Gemini's general knowledge
MAX_UPLOAD_MB=20               Max file upload size

# Admin
ADMIN_EMAIL=admin@ragkb.local
ADMIN_PASSWORD=admin1234
```

---

## 🔐 Security Architecture

| Mechanism | Implementation |
|-----------|---------------|
| **Password storage** | bcrypt hash with salt — passwords never stored plaintext |
| **Authentication** | JWT access tokens (1hr expiry) + refresh tokens (30 days) |
| **Token revocation** | Logout adds JWT ID to `TokenBlocklist` table — checked on every request |
| **Token storage** | Stored in `localStorage` + HTTP-only cookies (dual mode) |
| **File safety** | UUID-based filenames prevent path traversal; `secure_filename()` sanitizes originals |
| **File type validation** | Extension whitelist enforced server-side, not just client-side |
| **Upload size limit** | `MAX_CONTENT_LENGTH` enforced by Flask (default 20MB) |
| **Role-based access** | `@admin_required` decorator checks JWT `role` claim on all admin routes |
| **Input validation** | All API inputs validated before processing |
| **Secret management** | All secrets in `.env`, never hardcoded |

---

## 🎨 Frontend Architecture

### Design System
- **Fonts:** Syne (headings/display) + DM Sans (body) from Google Fonts
- **Colors:** CSS custom property design tokens (`--cyan`, `--amber`, `--rose`, `--sage`, etc.)
- **Theme:** Refined dark intelligence — obsidian backgrounds, electric cyan accents
- **Animations:** Spring-physics message entrance, floating welcome orb, pulse indicators

### Chat Page Features
| Feature | Technology |
|---------|-----------|
| Token-by-token streaming | `EventSource` / `fetch` + `ReadableStream` + SSE |
| Voice input | `window.SpeechRecognition` Web API (no library) |
| Document preview | Bootstrap Modal + `<iframe>` pointing to `/api/documents/<id>/preview` |
| Source chunks panel | Bootstrap Offcanvas |
| Share answer | `navigator.clipboard.writeText()` + share token API |
| Feedback buttons | Inline API call, visual state toggle |
| Confidence bar | CSS gradient bar, width driven by retrieval score |
| Mode badges | "From Documents" (green) vs "General Knowledge" (amber) |
| Session cost tracker | Accumulates per-query `cost_usd` in session state |
| Conversation memory | `session_id` generated per page load, sent with every message |

### API Client (`api.js`)
- JWT token automatically injected into every request header
- Automatic token refresh on 401 responses
- Redirects to login on auth failure
- Handles `FormData` uploads without mangling Content-Type

---

## 💰 Cost Estimation Model

Token pricing per 1M tokens (USD):

| Model | Input | Output |
|-------|-------|--------|
| gemini-2.0-flash | $0.075 | $0.30 |
| gpt-4o-mini | $0.15 | $0.60 |
| gpt-4o | $5.00 | $15.00 |

Cost per query = `(input_tokens × input_price + output_tokens × output_price) / 1,000,000`

With semantic caching, repeated/similar questions cost **$0.00**.

---

## 📈 Analytics Dashboard (`/analytics`)

Tracks in real-time:
- **Total queries** — lifetime query count
- **Total cost** — cumulative USD spent on LLM calls
- **Total tokens** — input + output tokens consumed
- **Avg latency** — mean response time across all queries
- **Cache hit rate** — % of queries served from semantic cache
- **Cache entries** — number of unique questions cached
- **Total cache hits** — how many times cache saved an LLM call
- **Thumbs up / Thumbs down** — user satisfaction on last 30 answers
- **LLM call log** — per-call breakdown of model, tokens, cost, latency

---

## 🚀 Deployment Notes

### Local Development
```bash
python app.py   # Runs with Flask dev server on port 5000
```

### Production (Gunicorn)
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 "app:create_app()"
```

### Environment for Production
```env
FLASK_ENV=production
SECRET_KEY=<strong-random-key>
JWT_SECRET_KEY=<strong-random-key>
JWT_COOKIE_SECURE=true   # Requires HTTPS
```

### What Scales and What Doesn't
| Component | Current | Production Upgrade |
|-----------|---------|-------------------|
| Database | SQLite | PostgreSQL |
| Vector store | Per-file FAISS | Pinecone / Qdrant |
| Background jobs | Synchronous | Celery + Redis |
| File storage | Local disk | S3 / GCS |
| Embeddings | CPU sentence-transformers | GPU or API |

---

## 🔧 Extending the Project

### Add a New File Type
1. Add extension to `ALLOWED_EXTENSIONS` in `config.py`
2. Write `_extract_newtype(filepath)` function in `rag/pipeline.py`
3. Add to the `extractors` dict in `extract_text_from_file()`

### Switch LLM Provider
Change in `.env`:
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

### Switch Embedding Model
```env
EMBEDDING_PROVIDER=gemini   # Uses Google's text-embedding-004
# or
EMBEDDING_PROVIDER=local    # Uses sentence-transformers (CPU, free)
```

### Tune Retrieval Quality
```env
HYBRID_ALPHA=0.5      # More keyword matching
SIMILARITY_THRESHOLD=0.15   # More permissive (returns more results)
TOP_K_CHUNKS=8        # More context (uses more tokens)
USE_RERANKER=true     # Better precision (slightly slower)
```

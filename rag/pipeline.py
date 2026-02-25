"""
Full RAG pipeline with:
- Multi-format text extraction
- Hybrid BM25 + FAISS retrieval
- Cross-encoder re-ranking
- Semantic caching
- Conversation memory
- Streaming SSE support
- Token cost tracking
"""
import os, re, json, time, logging
logger = logging.getLogger(__name__)

# ── Pricing table (per 1M tokens, USD) ────────────────────────────
PRICING = {
    "gemini-2.0-flash":    {"input": 0.075,  "output": 0.30},
    "gemini-1.5-flash":    {"input": 0.075,  "output": 0.30},
    "gpt-4o-mini":         {"input": 0.15,   "output": 0.60},
    "gpt-4o":              {"input": 5.00,   "output": 15.00},
    "text-embedding-3-small": {"input": 0.02, "output": 0},
}

def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    p = PRICING.get(model, {"input": 0.1, "output": 0.3})
    return (input_tokens * p["input"] + output_tokens * p["output"]) / 1_000_000


# ── TEXT EXTRACTION ────────────────────────────────────────────────

def extract_text_from_file(filepath: str, file_type: str) -> str:
    ext = file_type.lower().lstrip(".")
    extractors = {
        "txt": _txt, "pdf": _pdf, "docx": _docx,
        "xlsx": _excel, "xls": _excel, "csv": _csv,
        "jpg": _image, "jpeg": _image, "png": _image,
        "gif": _image, "webp": _image,
    }
    if ext not in extractors:
        raise ValueError(f"Unsupported: {ext}")
    text = extractors[ext](filepath)
    if not text or not text.strip():
        raise ValueError(f"No text extracted from {ext.upper()} file.")
    return clean_text(text)


def extract_text_from_url(url: str) -> str:
    import requests
    from bs4 import BeautifulSoup
    headers = {"User-Agent": "Mozilla/5.0 (RAG-KB/1.0)"}
    r = requests.get(url, headers=headers, timeout=15)
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "html.parser")
    for tag in soup(["script","style","nav","footer","header","aside","ads"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    return clean_text(text)


def extract_text_from_youtube(url: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi
    import re
    vid_match = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", url)
    if not vid_match:
        raise ValueError("Could not extract YouTube video ID from URL")
    video_id = vid_match.group(1)
    transcript = YouTubeTranscriptApi.get_transcript(video_id)
    lines = [f"[{int(e['start']//60):02d}:{int(e['start']%60):02d}] {e['text']}" for e in transcript]
    return clean_text("\n".join(lines))


def _txt(fp):
    with open(fp,"r",encoding="utf-8",errors="ignore") as f: return f.read()

def _pdf(fp):
    text=""
    try:
        import pdfplumber
        with pdfplumber.open(fp) as pdf:
            for page in pdf.pages:
                t=page.extract_text()
                if t: text+=t+"\n"
        if text.strip(): return text
    except Exception: pass
    try:
        import PyPDF2
        with open(fp,"rb") as f:
            for page in PyPDF2.PdfReader(f).pages:
                t=page.extract_text()
                if t: text+=t+"\n"
    except Exception as e: raise RuntimeError(f"PDF failed: {e}")
    return text

def _docx(fp):
    from docx import Document
    doc=Document(fp)
    parts=[p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            r=" | ".join(c.text.strip() for c in row.cells if c.text.strip())
            if r: parts.append(r)
    return "\n".join(parts)

def _excel(fp):
    import pandas as pd
    xl=pd.ExcelFile(fp); parts=[]
    for s in xl.sheet_names:
        df=xl.parse(s).fillna("")
        parts.append(f"=== {s} ===")
        parts.append(" | ".join(str(c) for c in df.columns))
        for _,row in df.iterrows():
            r=" | ".join(str(v) for v in row.values if str(v).strip())
            if r: parts.append(r)
    return "\n".join(parts)

def _csv(fp):
    import pandas as pd
    df=pd.read_csv(fp,encoding="utf-8",errors="ignore").fillna("")
    parts=[" | ".join(str(c) for c in df.columns)]
    for _,row in df.iterrows():
        r=" | ".join(str(v) for v in row.values if str(v).strip())
        if r: parts.append(r)
    return "\n".join(parts)

def _image(fp):
    try:
        import pytesseract
        from PIL import Image
        img=Image.open(fp)
        if img.mode not in ("RGB","L"): img=img.convert("RGB")
        text=pytesseract.image_to_string(img)
        if text and len(text.strip())>30: return f"[OCR]\n{text}"
    except Exception: pass
    try:
        import google.generativeai as genai
        from PIL import Image
        api_key=os.getenv("GEMINI_API_KEY","")
        if api_key:
            genai.configure(api_key=api_key)
            model=genai.GenerativeModel("gemini-2.0-flash")
            img=Image.open(fp)
            r=model.generate_content(["Describe all text, data and content in this image in detail.", img])
            return f"[Gemini Vision]\n{r.text}"
    except Exception as e: logger.warning(f"Vision: {e}")
    raise RuntimeError("Image extraction failed. Install Tesseract or set GEMINI_API_KEY.")


def clean_text(text: str) -> str:
    text=re.sub(r"[^\x09\x0A\x0D\x20-\x7E\u00A0-\uFFFF]"," ",text)
    text=re.sub(r"[ \t]+"," ",text)
    text=re.sub(r"\n{3,}","\n\n",text)
    return text.strip()


# ── CHUNKING ───────────────────────────────────────────────────────

def chunk_text(text: str, chunk_size=800, chunk_overlap=150) -> list:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n","\n",". ","! ","? "," ",""],
    ).split_text(text)


# ── INGESTION ──────────────────────────────────────────────────────

def ingest_document(filepath: str, file_type: str, doc_id: int, app_config: dict) -> int:
    from rag.embeddings import embed_texts
    from rag.vector_store import build_index
    cleaned = extract_text_from_file(filepath, file_type)
    chunks  = chunk_text(cleaned, app_config.get("CHUNK_SIZE",800), app_config.get("CHUNK_OVERLAP",150))
    if not chunks: raise ValueError("No chunks produced.")
    embeddings = embed_texts(chunks)
    metadata   = [{"text":c,"chunk_index":i,"doc_id":doc_id} for i,c in enumerate(chunks)]
    build_index(doc_id, embeddings, metadata)
    return len(chunks)


def ingest_from_url(url: str, doc_id: int, app_config: dict) -> int:
    from rag.embeddings import embed_texts
    from rag.vector_store import build_index
    text   = extract_text_from_url(url)
    chunks = chunk_text(text, app_config.get("CHUNK_SIZE",800), app_config.get("CHUNK_OVERLAP",150))
    if not chunks: raise ValueError("No content found at URL.")
    embeddings = embed_texts(chunks)
    metadata   = [{"text":c,"chunk_index":i,"doc_id":doc_id} for i,c in enumerate(chunks)]
    build_index(doc_id, embeddings, metadata)
    return len(chunks)


def ingest_from_youtube(url: str, doc_id: int, app_config: dict) -> int:
    from rag.embeddings import embed_texts
    from rag.vector_store import build_index
    text   = extract_text_from_youtube(url)
    chunks = chunk_text(text, app_config.get("CHUNK_SIZE",800), app_config.get("CHUNK_OVERLAP",150))
    if not chunks: raise ValueError("No transcript found.")
    embeddings = embed_texts(chunks)
    metadata   = [{"text":c,"chunk_index":i,"doc_id":doc_id} for i,c in enumerate(chunks)]
    build_index(doc_id, embeddings, metadata)
    return len(chunks)


# ── RE-RANKING ─────────────────────────────────────────────────────

_reranker = None
def get_reranker():
    global _reranker
    if _reranker is None:
        try:
            from sentence_transformers import CrossEncoder
            _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
            logger.info("Cross-encoder re-ranker loaded.")
        except Exception as e:
            logger.warning(f"Re-ranker unavailable: {e}")
    return _reranker

def rerank_chunks(question: str, chunks: list, top_k: int = 5) -> list:
    reranker = get_reranker()
    if not reranker or not chunks:
        return chunks[:top_k]
    try:
        pairs  = [(question, c["text"]) for c in chunks]
        scores = reranker.predict(pairs)
        for c, s in zip(chunks, scores):
            c["rerank_score"] = float(s)
        chunks.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)
        return chunks[:top_k]
    except Exception as e:
        logger.warning(f"Re-ranking failed: {e}")
        return chunks[:top_k]


# ── SEMANTIC CACHE ─────────────────────────────────────────────────

CACHE_SIMILARITY_THRESHOLD = 0.93

def check_semantic_cache(question: str, doc_ids: list, app_config: dict):
    """Return cached result if a very similar question was asked before."""
    try:
        from rag.embeddings import embed_query
        from models import SemanticCache
        import numpy as np

        q_emb = embed_query(question)
        doc_key = ",".join(str(d) for d in sorted(doc_ids))

        cached_entries = SemanticCache.query.filter_by(doc_ids_key=doc_key).all()
        for entry in cached_entries:
            c_emb = np.array(json.loads(entry.embedding), dtype=np.float32)
            similarity = float(np.dot(q_emb, c_emb) / (np.linalg.norm(q_emb) * np.linalg.norm(c_emb) + 1e-9))
            if similarity >= CACHE_SIMILARITY_THRESHOLD:
                entry.hits += 1
                from extensions import db
                db.session.commit()
                return {
                    "answer": entry.answer,
                    "source_chunks": json.loads(entry.source_chunks) if entry.source_chunks else [],
                    "source_documents": [],
                    "mode": entry.mode,
                    "confidence": entry.confidence,
                    "cached": True,
                    "cache_similarity": similarity,
                }
    except Exception as e:
        logger.warning(f"Cache check failed: {e}")
    return None


def store_semantic_cache(question: str, result: dict, doc_ids: list, app_config: dict):
    try:
        from rag.embeddings import embed_query
        from models import SemanticCache
        from extensions import db
        q_emb   = embed_query(question)
        doc_key = ",".join(str(d) for d in sorted(doc_ids))
        entry   = SemanticCache(
            question     = question,
            answer       = result["answer"],
            embedding    = json.dumps(q_emb.tolist()),
            source_chunks= json.dumps(result.get("source_chunks",[])),
            mode         = result.get("mode","document_grounded"),
            confidence   = result.get("confidence",0.0),
            doc_ids_key  = doc_key,
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as e:
        logger.warning(f"Cache store failed: {e}")


# ── CONTEXT MANAGEMENT ─────────────────────────────────────────────

def truncate_context(chunks: list, max_tokens=3000) -> list:
    selected, total = [], 0
    limit = max_tokens * 4
    for c in chunks:
        l = len(c.get("text",""))
        if total+l > limit: break
        selected.append(c); total+=l
    return selected


# ── PROMPT BUILDING ────────────────────────────────────────────────

def build_prompt(question: str, context_chunks: list,
                 conversation_history: list = None,
                 allow_general: bool = True) -> str:
    ctx = "\n\n".join(
        f"[Chunk {i+1} | Doc {c['doc_id']}]\n{c['text']}"
        for i,c in enumerate(context_chunks)
    )

    history_block = ""
    if conversation_history:
        turns = []
        for turn in conversation_history[-6:]:  # last 3 exchanges
            turns.append(f"User: {turn['question']}")
            turns.append(f"Assistant: {turn['answer'][:300]}…" if len(turn['answer'])>300 else f"Assistant: {turn['answer']}")
        history_block = "\nCONVERSATION HISTORY:\n" + "\n".join(turns) + "\n"

    instruction = (
        "Answer using the CONTEXT as primary source. If context has relevant info, use it. "
        "If not, use general knowledge and prefix with '[General Knowledge] '. "
        "Be concise, accurate, and cite context when used."
        if allow_general else
        "Answer ONLY from CONTEXT. If not found say: 'I could not find relevant information in the provided documents.'"
    )

    return f"""You are a helpful AI assistant for a document knowledge base.
{history_block}
CONTEXT:
{ctx}

INSTRUCTIONS: {instruction}

QUESTION: {question}

ANSWER:"""


# ── LLM GENERATION (with token counting) ──────────────────────────

def generate_answer(prompt: str, config: dict) -> dict:
    """Returns {text, input_tokens, output_tokens, latency_ms}"""
    provider = config.get("LLM_PROVIDER","gemini")
    t0 = time.time()

    if provider == "gemini":
        result = _call_gemini(prompt, config)
    elif provider == "openai":
        result = _call_openai(prompt, config)
    else:
        result = _call_local(prompt, config)

    result["latency_ms"] = int((time.time()-t0)*1000)
    model = config.get("GEMINI_MODEL" if provider=="gemini" else "OPENAI_MODEL", "gemini-2.0-flash")
    result["cost_usd"] = estimate_cost(model, result.get("input_tokens",0), result.get("output_tokens",0))
    return result


def _call_gemini(prompt, config):
    import google.generativeai as genai
    genai.configure(api_key=config["GEMINI_API_KEY"])
    model = genai.GenerativeModel(config.get("GEMINI_MODEL","gemini-2.0-flash"))
    r = model.generate_content(prompt,
        generation_config={"temperature":0.3,"top_p":0.95,"max_output_tokens":1024})
    text = r.text.strip()
    # Estimate tokens (Gemini may not always return usage)
    try:
        it = r.usage_metadata.prompt_token_count
        ot = r.usage_metadata.candidates_token_count
    except Exception:
        it = len(prompt)//4; ot = len(text)//4
    return {"text":text,"input_tokens":it,"output_tokens":ot}


def _call_openai(prompt, config):
    from openai import OpenAI
    client=OpenAI(api_key=config["OPENAI_API_KEY"])
    r=client.chat.completions.create(
        model=config.get("OPENAI_MODEL","gpt-4o-mini"),
        messages=[{"role":"user","content":prompt}],
        temperature=0.3, max_tokens=1024)
    return {"text":r.choices[0].message.content.strip(),
            "input_tokens":r.usage.prompt_tokens,
            "output_tokens":r.usage.completion_tokens}


def _call_local(prompt, config):
    try:
        from transformers import pipeline
        pipe=pipeline("text2text-generation",model="google/flan-t5-base",max_new_tokens=512)
        t=pipe(prompt)[0]["generated_text"].strip()
        return {"text":t,"input_tokens":len(prompt)//4,"output_tokens":len(t)//4}
    except Exception as e:
        return {"text":f"[Local LLM error: {e}]","input_tokens":0,"output_tokens":0}


# ── STREAMING GENERATION ───────────────────────────────────────────

def generate_answer_stream(prompt: str, config: dict):
    """Generator that yields text tokens for SSE streaming."""
    provider = config.get("LLM_PROVIDER","gemini")
    if provider == "gemini":
        yield from _stream_gemini(prompt, config)
    elif provider == "openai":
        yield from _stream_openai(prompt, config)
    else:
        # Local: yield full answer at once
        result = _call_local(prompt, config)
        yield result["text"]


def _stream_gemini(prompt, config):
    import google.generativeai as genai
    genai.configure(api_key=config["GEMINI_API_KEY"])
    model = genai.GenerativeModel(config.get("GEMINI_MODEL","gemini-2.0-flash"))
    response = model.generate_content(prompt,
        generation_config={"temperature":0.3,"top_p":0.95,"max_output_tokens":1024},
        stream=True)
    for chunk in response:
        try:
            if chunk.text:
                yield chunk.text
        except Exception as e:
            logger.error(f"Gemini streaming error: {e}")


def _stream_openai(prompt, config):
    from openai import OpenAI
    client=OpenAI(api_key=config["OPENAI_API_KEY"])
    stream=client.chat.completions.create(
        model=config.get("OPENAI_MODEL","gpt-4o-mini"),
        messages=[{"role":"user","content":prompt}],
        temperature=0.3, max_tokens=1024, stream=True)
    for chunk in stream:
        delta=chunk.choices[0].delta.content
        if delta: yield delta


# ── FULL RAG QUERY ─────────────────────────────────────────────────

def rag_query(question: str, doc_ids: list, app_config: dict,
              conversation_history: list = None,
              use_reranker: bool = True,
              use_cache: bool = True) -> dict:
    """
    Full pipeline returning:
    {answer, source_chunks, source_documents, mode, confidence,
     input_tokens, output_tokens, latency_ms, cost_usd, cached}
    """
    from rag.embeddings import embed_query
    from rag.vector_store import search_index
    allow_general = app_config.get("ALLOW_GENERAL_KNOWLEDGE", True)
    threshold     = app_config.get("SIMILARITY_THRESHOLD", 0.25)
    t0 = time.time()

    # 1. Semantic cache check
    if use_cache:
        cached = check_semantic_cache(question, doc_ids, app_config)
        if cached:
            cached["latency_ms"] = int((time.time()-t0)*1000)
            cached["input_tokens"] = 0; cached["output_tokens"] = 0; cached["cost_usd"] = 0.0
            return cached

    # 2. No documents
    if not doc_ids:
        if allow_general:
            prompt = (f"You are a helpful AI. No documents uploaded. Answer from general knowledge, "
                      f"prefix with '[General Knowledge] '.\nQUESTION: {question}\nANSWER:")
            result = generate_answer(prompt, app_config)
            return {**result, "answer":result["text"],"source_chunks":[],"source_documents":[],
                    "mode":"general_knowledge","confidence":0.0,"cached":False}
        return {"answer":"No documents uploaded.","source_chunks":[],"source_documents":[],
                "mode":"no_documents","confidence":0.0,"cached":False,
                "input_tokens":0,"output_tokens":0,"latency_ms":0,"cost_usd":0.0}

    # 3. Hybrid retrieval
    q_emb      = embed_query(question)
    raw_chunks = search_index(doc_ids, q_emb, query_text=question,
                               top_k=app_config.get("TOP_K_CHUNKS",5)*2)  # fetch 2x for reranking

    good_chunks = [c for c in raw_chunks if c.get("score",0) >= threshold]

    if not good_chunks and allow_general:
        prompt = (f"User's documents don't contain info on this. Answer from general knowledge, "
                  f"prefix '[General Knowledge] This is not from your documents — '.\n"
                  f"QUESTION: {question}\nANSWER:")
        result = generate_answer(prompt, app_config)
        return {**result,"answer":result["text"],"source_chunks":[],"source_documents":[],
                "mode":"general_knowledge","confidence":0.0,"cached":False}

    # 4. Re-rank
    working = good_chunks if good_chunks else raw_chunks
    if use_reranker:
        working = rerank_chunks(question, working, top_k=app_config.get("TOP_K_CHUNKS",5))
    else:
        working = working[:app_config.get("TOP_K_CHUNKS",5)]

    context_chunks = truncate_context(working, app_config.get("MAX_CONTEXT_TOKENS",3000))

    # 5. Confidence score (avg of top chunk scores)
    scores = [c.get("score",0) for c in context_chunks]
    confidence = float(sum(scores)/len(scores)) if scores else 0.0

    # 6. Prompt + generate
    prompt = build_prompt(question, context_chunks, conversation_history, allow_general)
    gen    = generate_answer(prompt, app_config)

    result = {
        "answer":           gen["text"],
        "source_chunks":    [{"text":c["text"],"chunk_index":c["chunk_index"],
                               "doc_id":c["doc_id"],"score":round(c.get("score",0),4),
                               "rerank_score":round(c.get("rerank_score",0),4)}
                              for c in context_chunks],
        "source_documents": list({c["doc_id"] for c in context_chunks}),
        "mode":             "document_grounded",
        "confidence":       round(confidence,4),
        "input_tokens":     gen.get("input_tokens",0),
        "output_tokens":    gen.get("output_tokens",0),
        "latency_ms":       gen.get("latency_ms",0),
        "cost_usd":         gen.get("cost_usd",0.0),
        "cached":           False,
    }

    # 7. Store in cache
    if use_cache:
        store_semantic_cache(question, result, doc_ids, app_config)

    return result

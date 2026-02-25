import json, uuid, time
from flask import Blueprint, request, jsonify, current_app, Response, stream_with_context, render_template
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request
from extensions import db
from models import Document, ChatHistory, Feedback, LLMUsage, SemanticCache

rag_bp = Blueprint("rag", __name__)


def _get_docs_for_user(user_id, doc_filter_id=None):
    q = Document.query.filter_by(user_id=user_id, status="ready")
    if doc_filter_id:
        q = q.filter_by(id=int(doc_filter_id))
    docs = q.all()
    return docs, {d.id: d.original_filename for d in docs}


def _record_usage(user_id, result, endpoint, config):
    try:
        provider = config.get("LLM_PROVIDER","gemini")
        model    = config.get("GEMINI_MODEL" if provider=="gemini" else "OPENAI_MODEL","gemini-2.0-flash")
        usage = LLMUsage(user_id=user_id, provider=provider, model=model,
                         input_tokens=result.get("input_tokens",0),
                         output_tokens=result.get("output_tokens",0),
                         cost_usd=result.get("cost_usd",0.0),
                         latency_ms=result.get("latency_ms",0),
                         cached=result.get("cached",False), endpoint=endpoint)
        db.session.add(usage); db.session.commit()
    except Exception: pass


# ── /api/ask  (non-streaming) ─────────────────────────────────────
@rag_bp.route("/api/ask", methods=["POST"])
@jwt_required()
def ask():
    from rag.pipeline import rag_query
    user_id = int(get_jwt_identity())
    data    = request.get_json(silent=True) or {}
    question    = (data.get("question") or "").strip()
    session_id  = data.get("session_id")
    doc_filter  = data.get("document_id")

    if not question:
        return jsonify({"error":"Question is required"}), 400

    docs, doc_map = _get_docs_for_user(user_id, doc_filter)
    doc_ids = [d.id for d in docs]

    # Conversation memory: fetch last 6 turns in session
    history = []
    if session_id:
        prev = (ChatHistory.query.filter_by(user_id=user_id, session_id=session_id)
                .order_by(ChatHistory.timestamp.desc()).limit(6).all())
        history = [{"question":h.question,"answer":h.answer} for h in reversed(prev)]

    try:
        result = rag_query(question, doc_ids, current_app.config, conversation_history=history)
    except Exception as e:
        current_app.logger.error(f"RAG error: {e}")
        return jsonify({"error":str(e)}), 500

    for chunk in result["source_chunks"]:
        chunk["filename"] = doc_map.get(chunk["doc_id"],"Unknown")
    source_names = [doc_map.get(d,"Unknown") for d in result["source_documents"]]

    chat = ChatHistory(
        user_id=user_id, session_id=session_id, question=question,
        answer=result["answer"],
        source_chunks=json.dumps(result["source_chunks"]),
        source_documents=json.dumps(source_names),
        mode=result.get("mode","document_grounded"),
        confidence=result.get("confidence",0.0),
        input_tokens=result.get("input_tokens",0),
        output_tokens=result.get("output_tokens",0),
        latency_ms=result.get("latency_ms",0),
        cost_usd=result.get("cost_usd",0.0),
        cached=result.get("cached",False),
        document_filter_id=int(doc_filter) if doc_filter else None,
    )
    db.session.add(chat); db.session.commit()
    _record_usage(user_id, result, "ask", current_app.config)

    return jsonify({
        "id": chat.id, "question": question, "answer": result["answer"],
        "source_chunks": result["source_chunks"], "source_documents": source_names,
        "mode": result.get("mode"), "confidence": result.get("confidence",0.0),
        "input_tokens": result.get("input_tokens",0),
        "output_tokens": result.get("output_tokens",0),
        "latency_ms": result.get("latency_ms",0),
        "cost_usd": result.get("cost_usd",0.0),
        "cached": result.get("cached",False),
        "session_id": session_id,
    })


# ── /api/ask/stream  (SSE streaming) ──────────────────────────────
@rag_bp.route("/api/ask/stream", methods=["POST"])
@jwt_required()
def ask_stream():
    from rag.pipeline import (rag_query, rerank_chunks,
                               build_prompt, generate_answer_stream,
                               check_semantic_cache, truncate_context,
                               store_semantic_cache)
    from rag.embeddings import embed_query as eq
    from rag.vector_store import search_index

    user_id   = int(get_jwt_identity())
    data      = request.get_json(silent=True) or {}
    question  = (data.get("question") or "").strip()
    session_id= data.get("session_id")
    doc_filter= data.get("document_id")

    if not question:
        return jsonify({"error":"Question required"}), 400

    docs, doc_map = _get_docs_for_user(user_id, doc_filter)
    doc_ids = [d.id for d in docs]
    config  = current_app.config

    history = []
    if session_id:
        prev = (ChatHistory.query.filter_by(user_id=user_id, session_id=session_id)
                .order_by(ChatHistory.timestamp.desc()).limit(6).all())
        history = [{"question":h.question,"answer":h.answer} for h in reversed(prev)]

    allow_general= config.get("ALLOW_GENERAL_KNOWLEDGE",True)
    threshold    = config.get("SIMILARITY_THRESHOLD",0.25)

    # Check cache first — if hit, stream the cached answer character-by-character
    cached = check_semantic_cache(question, doc_ids, config)

    def sse_stream():
        nonlocal cached
        full_answer = ""
        source_chunks = []
        source_names  = []
        mode = "document_grounded"
        confidence = 0.0
        t0 = time.time()

        if cached:
            # Yield cached answer with slight delay for UX
            for char in cached["answer"]:
                full_answer += char
                yield f"data: {json.dumps({'token':char,'cached':True})}\n\n"
            source_chunks = cached.get("source_chunks",[])
            mode = cached.get("mode","document_grounded")
            confidence = cached.get("confidence",0.0)
        else:
            # Build context
            if not doc_ids:
                prompt = (f"No docs. Answer from general knowledge with '[General Knowledge] ' prefix.\n"
                          f"QUESTION: {question}\nANSWER:")
                mode = "general_knowledge"
            else:
                q_emb = eq(question)
                raw   = search_index(doc_ids, q_emb, query_text=question,
                                      top_k=config.get("TOP_K_CHUNKS",5)*2)
                good  = [c for c in raw if c.get("score",0)>=threshold]
                if not good and allow_general:
                    prompt = (f"Documents don't have this. General knowledge with "
                              f"'[General Knowledge] ' prefix.\nQUESTION: {question}\nANSWER:")
                    mode = "general_knowledge"
                else:
                    working = rerank_chunks(question, good if good else raw,
                                             top_k=config.get("TOP_K_CHUNKS",5))
                    ctx_chunks = truncate_context(working, config.get("MAX_CONTEXT_TOKENS",3000))
                    scores = [c.get("score",0) for c in ctx_chunks]
                    confidence = float(sum(scores)/len(scores)) if scores else 0.0
                    source_chunks = [{"text":c["text"],"chunk_index":c["chunk_index"],
                                      "doc_id":c["doc_id"],"score":round(c.get("score",0),4),
                                      "filename":doc_map.get(c["doc_id"],"Unknown")}
                                      for c in ctx_chunks]
                    source_names = list({doc_map.get(c["doc_id"],"Unknown") for c in ctx_chunks})
                    from rag.pipeline import build_prompt as bp
                    prompt = bp(question, ctx_chunks, history, allow_general)

            for token in generate_answer_stream(prompt, config):
                full_answer += token
                yield f"data: {json.dumps({'token':token})}\n\n"

            # Cache the result
            store_semantic_cache(question, {
                "answer":full_answer,"source_chunks":source_chunks,
                "mode":mode,"confidence":confidence}, doc_ids, config)

        latency_ms = int((time.time()-t0)*1000)

        # Save to DB
        try:
            chat = ChatHistory(
                user_id=user_id, session_id=session_id, question=question,
                answer=full_answer, source_chunks=json.dumps(source_chunks),
                source_documents=json.dumps(source_names),
                mode=mode, confidence=confidence,
                latency_ms=latency_ms, cached=bool(cached),
                document_filter_id=int(doc_filter) if doc_filter else None,
            )
            db.session.add(chat); db.session.commit()
            _record_usage(user_id, {"input_tokens":0,"output_tokens":0,
                                     "cost_usd":0,"latency_ms":latency_ms,
                                     "cached":bool(cached)}, "ask_stream", config)
            # Send final metadata event
            yield f"data: {json.dumps({'done':True,'chat_id':chat.id,'source_chunks':source_chunks,'source_documents':source_names,'mode':mode,'confidence':confidence,'latency_ms':latency_ms,'cached':bool(cached)})}\n\n"
        except Exception as e:
            current_app.logger.error(f"Streaming failed: {e}")
            yield f"data: {json.dumps({'done':True,'error':str(e)})}\n\n"

    return Response(stream_with_context(sse_stream()),
                    content_type="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


# ── Feedback ──────────────────────────────────────────────────────
@rag_bp.route("/api/feedback", methods=["POST"])
@jwt_required()
def submit_feedback():
    user_id = int(get_jwt_identity())
    data    = request.get_json(silent=True) or {}
    chat_id = data.get("chat_id")
    rating  = data.get("rating")  # "up" | "down"
    comment = data.get("comment","")
    if not chat_id or rating not in ("up","down"):
        return jsonify({"error":"chat_id and rating (up/down) required"}), 400
    chat = ChatHistory.query.get_or_404(chat_id)
    if chat.user_id != user_id:
        return jsonify({"error":"Unauthorized"}), 403
    existing = Feedback.query.filter_by(chat_id=chat_id, user_id=user_id).first()
    if existing:
        existing.rating=rating; existing.comment=comment
    else:
        db.session.add(Feedback(chat_id=chat_id,user_id=user_id,rating=rating,comment=comment))
    db.session.commit()
    return jsonify({"message":"Feedback saved","rating":rating})


# ── Share chat ────────────────────────────────────────────────────
@rag_bp.route("/api/chat/<int:chat_id>/share", methods=["POST"])
@jwt_required()
def share_chat(chat_id):
    user_id = int(get_jwt_identity())
    chat    = ChatHistory.query.get_or_404(chat_id)
    if chat.user_id != user_id:
        return jsonify({"error":"Unauthorized"}), 403
    if not chat.share_token:
        chat.share_token = uuid.uuid4().hex
        db.session.commit()
    share_url = f"/share/{chat.share_token}"
    return jsonify({"share_url": share_url, "token": chat.share_token})


@rag_bp.route("/share/<token>")
def view_shared(token):
    chat = ChatHistory.query.filter_by(share_token=token).first_or_404()
    return render_template("shared.html", chat=chat.to_dict())


# ── Export PDF ────────────────────────────────────────────────────
@rag_bp.route("/api/chat-history/export-pdf", methods=["GET"])
@jwt_required()
def export_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.enums import TA_LEFT
    import io
    user_id = int(get_jwt_identity())
    history = (ChatHistory.query.filter_by(user_id=user_id)
               .order_by(ChatHistory.timestamp.asc()).limit(50).all())
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    q_style = ParagraphStyle("Q",parent=styles["Normal"],
                              textColor=colors.HexColor("#2563EB"),fontName="Helvetica-Bold",fontSize=11)
    a_style = ParagraphStyle("A",parent=styles["Normal"],fontSize=10,leading=14)
    meta_style = ParagraphStyle("M",parent=styles["Normal"],
                                textColor=colors.grey,fontSize=8)
    story = [Paragraph("<b>RAG Knowledge Base — Chat History Export</b>",styles["Title"]),Spacer(1,0.4*cm)]
    for h in history:
        story += [
            Paragraph(f"Q: {h.question}", q_style), Spacer(1,0.15*cm),
            Paragraph(h.answer.replace("\n","<br/>"), a_style), Spacer(1,0.15*cm),
            Paragraph(f"{h.timestamp.strftime('%Y-%m-%d %H:%M')} · {h.mode} · "
                      f"{h.latency_ms}ms · ${h.cost_usd:.5f}", meta_style),
            HRFlowable(width="100%",color=colors.lightgrey), Spacer(1,0.3*cm)
        ]
    doc.build(story)
    buf.seek(0)
    from flask import send_file
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name="chat_history.pdf")


# ── Chat history ──────────────────────────────────────────────────
@rag_bp.route("/api/chat-history", methods=["GET"])
@jwt_required()
def chat_history():
    user_id  = int(get_jwt_identity())
    page     = request.args.get("page",1,type=int)
    per_page = request.args.get("per_page",20,type=int)
    doc_filter = request.args.get("document_id",type=int)
    q = ChatHistory.query.filter_by(user_id=user_id)
    if doc_filter: q=q.filter_by(document_filter_id=doc_filter)
    pag = q.order_by(ChatHistory.timestamp.desc()).paginate(page=page,per_page=per_page,error_out=False)
    return jsonify({"history":[h.to_dict() for h in pag.items],
                    "total":pag.total,"page":page,"pages":pag.pages})


@rag_bp.route("/api/chat-history/<int:chat_id>", methods=["DELETE"])
@jwt_required()
def delete_chat(chat_id):
    user_id = int(get_jwt_identity())
    chat = ChatHistory.query.get_or_404(chat_id)
    if chat.user_id != user_id:
        return jsonify({"error":"Unauthorized"}), 403
    db.session.delete(chat); db.session.commit()
    return jsonify({"message":"Deleted"})


# ── Analytics (observability) ──────────────────────────────────────
@rag_bp.route("/api/analytics", methods=["GET"])
@jwt_required()
def analytics():
    user_id = int(get_jwt_identity())
    from sqlalchemy import func
    usage = (LLMUsage.query.filter_by(user_id=user_id)
             .order_by(LLMUsage.timestamp.desc()).limit(200).all())
    total_cost = sum(u.cost_usd for u in usage)
    total_tokens = sum(u.input_tokens+u.output_tokens for u in usage)
    avg_latency = int(sum(u.latency_ms for u in usage)/len(usage)) if usage else 0
    cache_hits  = sum(1 for u in usage if u.cached)
    cache_rate  = round(cache_hits/len(usage)*100,1) if usage else 0
    # Cache stats
    cache_entries = SemanticCache.query.all()
    total_cache_hits = sum(c.hits for c in cache_entries)
    # Recent history with feedback stats
    chats = (ChatHistory.query.filter_by(user_id=user_id)
             .order_by(ChatHistory.timestamp.desc()).limit(30).all())
    thumbs_up   = sum(1 for c in chats if c.feedback and c.feedback.rating=="up")
    thumbs_down = sum(1 for c in chats if c.feedback and c.feedback.rating=="down")
    return jsonify({
        "total_queries": len(usage),
        "total_cost_usd": round(total_cost,5),
        "total_tokens": total_tokens,
        "avg_latency_ms": avg_latency,
        "cache_hit_rate_pct": cache_rate,
        "cache_total_hits": total_cache_hits,
        "cache_entries": len(cache_entries),
        "thumbs_up": thumbs_up,
        "thumbs_down": thumbs_down,
        "recent_usage": [u.to_dict() for u in usage[:20]],
    })

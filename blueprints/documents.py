import os, uuid
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from werkzeug.utils import secure_filename
from extensions import db
from models import Document, SystemLog
from rag.pipeline import ingest_document, ingest_from_url, ingest_from_youtube

docs_bp = Blueprint("documents", __name__)

def _log(action, user_id=None, details=None, level="INFO"):
    try:
        db.session.add(SystemLog(level=level,action=action,user_id=user_id,details=details))
        db.session.commit()
    except Exception: pass

def _allowed(filename):
    allowed = current_app.config["ALLOWED_EXTENSIONS"]
    ext = filename.rsplit(".",1)[-1].lower() if "." in filename else ""
    return ext in allowed

def _safe_name(original):
    ext = original.rsplit(".",1)[-1].lower() if "." in original else "bin"
    return f"{uuid.uuid4().hex}.{ext}", ext


@docs_bp.route("/api/upload", methods=["POST"])
@jwt_required()
def upload():
    user_id = int(get_jwt_identity())
    if "file" not in request.files:
        return jsonify({"error":"No file part"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"error":"No file selected"}), 400
    if not _allowed(file.filename):
        return jsonify({"error":"Allowed: PDF, TXT, DOCX, XLSX, XLS, CSV, JPG, PNG, GIF, WEBP"}), 415

    original = secure_filename(file.filename)
    stored, ext = _safe_name(original)
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, stored)
    file.save(filepath)

    doc = Document(user_id=user_id, filename=stored, original_filename=original,
                   file_type=ext, file_size=os.path.getsize(filepath), status="processing")
    db.session.add(doc); db.session.commit()

    try:
        count = ingest_document(filepath, ext, doc.id, current_app.config)
        doc.chunk_count=count; doc.status="ready"
        db.session.commit()
        _log("UPLOAD", user_id, f"doc={doc.id} chunks={count}")
        return jsonify({"message":"Uploaded and indexed","document":doc.to_dict()}), 201
    except Exception as e:
        doc.status="error"; db.session.commit()
        _log("UPLOAD_ERROR", user_id, str(e), level="ERROR")
        return jsonify({"error":str(e),"document":doc.to_dict()}), 500


@docs_bp.route("/api/ingest-url", methods=["POST"])
@jwt_required()
def ingest_url():
    user_id = int(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    url  = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error":"URL required"}), 400

    # Detect YouTube
    is_youtube = "youtube.com" in url or "youtu.be" in url
    file_type  = "youtube" if is_youtube else "url"
    name       = url[:80].replace("https://","").replace("http://","")
    display_name = f"{'[YT] ' if is_youtube else '[URL] '}{name}"

    doc = Document(user_id=user_id, filename=f"url_{uuid.uuid4().hex[:8]}.txt",
                   original_filename=display_name, file_type=file_type,
                   file_size=0, status="processing", source_url=url)
    db.session.add(doc); db.session.commit()

    try:
        if is_youtube:
            count = ingest_from_youtube(url, doc.id, current_app.config)
        else:
            count = ingest_from_url(url, doc.id, current_app.config)
        doc.chunk_count=count; doc.status="ready"
        db.session.commit()
        _log("INGEST_URL", user_id, f"url={url[:60]} chunks={count}")
        return jsonify({"message":"Ingested","document":doc.to_dict()}), 201
    except Exception as e:
        doc.status="error"; db.session.commit()
        _log("INGEST_URL_ERROR", user_id, str(e), level="ERROR")
        return jsonify({"error":str(e),"document":doc.to_dict()}), 500


@docs_bp.route("/api/documents", methods=["GET"])
@jwt_required()
def list_documents():
    user_id = int(get_jwt_identity())
    page    = request.args.get("page",1,type=int)
    per_page= request.args.get("per_page",20,type=int)
    pagination = (Document.query.filter_by(user_id=user_id)
                  .order_by(Document.upload_time.desc())
                  .paginate(page=page,per_page=per_page,error_out=False))
    return jsonify({"documents":[d.to_dict() for d in pagination.items],
                    "total":pagination.total,"page":page,"pages":pagination.pages})


@docs_bp.route("/api/documents/<int:doc_id>", methods=["DELETE"])
@jwt_required()
def delete_document(doc_id):
    user_id = int(get_jwt_identity())
    from flask_jwt_extended import get_jwt
    claims  = get_jwt()
    doc     = Document.query.get_or_404(doc_id)
    if doc.user_id != user_id and claims.get("role") != "admin":
        return jsonify({"error":"Unauthorized"}), 403
    try:
        from rag.vector_store import delete_index
        delete_index(doc.id)
    except Exception: pass
    filepath = os.path.join(current_app.config["UPLOAD_FOLDER"], doc.filename)
    if os.path.exists(filepath): os.remove(filepath)
    db.session.delete(doc); db.session.commit()
    _log("DELETE_DOC", user_id, f"doc={doc_id}")
    return jsonify({"message":"Deleted"})


@docs_bp.route("/api/documents/<int:doc_id>/preview", methods=["GET"])
@jwt_required()
def preview_document(doc_id):
    """Return file for inline browser preview."""
    from flask import send_from_directory
    user_id = int(get_jwt_identity())
    doc     = Document.query.get_or_404(doc_id)
    if doc.user_id != user_id:
        return jsonify({"error":"Unauthorized"}), 403
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    return send_from_directory(upload_dir, doc.filename)

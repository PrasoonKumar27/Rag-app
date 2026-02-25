from functools import wraps
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from extensions import db
from models import User, Document, ChatHistory, SystemLog

admin_bp = Blueprint("admin", __name__)


def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        claims = get_jwt()
        if claims.get("role") != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return fn(*args, **kwargs)
    return wrapper


@admin_bp.route("/api/admin/users", methods=["GET"])
@admin_required
def list_users():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)

    pagination = User.query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "users": [u.to_dict() for u in pagination.items],
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@admin_bp.route("/api/admin/users/<int:user_id>", methods=["DELETE"])
@admin_required
def delete_user(user_id):
    current_id = int(get_jwt_identity())
    if user_id == current_id:
        return jsonify({"error": "Cannot delete your own account"}), 400

    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    return jsonify({"message": f"User {user.email} deleted"})


@admin_bp.route("/api/admin/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    status = "enabled" if user.is_active else "disabled"
    return jsonify({"message": f"User {status}", "is_active": user.is_active})


@admin_bp.route("/api/admin/users/<int:user_id>/role", methods=["POST"])
@admin_required
def set_role(user_id):
    data = request.get_json(silent=True) or {}
    role = data.get("role", "user")
    if role not in ("admin", "user"):
        return jsonify({"error": "Role must be 'admin' or 'user'"}), 400
    user = User.query.get_or_404(user_id)
    user.role = role
    db.session.commit()
    return jsonify({"message": f"Role updated to {role}"})


@admin_bp.route("/api/admin/documents", methods=["GET"])
@admin_required
def list_all_documents():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    user_filter = request.args.get("user_id", type=int)

    query = Document.query
    if user_filter:
        query = query.filter_by(user_id=user_filter)

    pagination = query.order_by(Document.upload_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "documents": [d.to_dict() for d in pagination.items],
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@admin_bp.route("/api/admin/logs", methods=["GET"])
@admin_required
def system_logs():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    level = request.args.get("level")

    query = SystemLog.query
    if level:
        query = query.filter_by(level=level.upper())

    pagination = query.order_by(SystemLog.timestamp.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "logs": [l.to_dict() for l in pagination.items],
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@admin_bp.route("/api/admin/stats", methods=["GET"])
@admin_required
def stats():
    return jsonify({
        "users": User.query.count(),
        "active_users": User.query.filter_by(is_active=True).count(),
        "documents": Document.query.count(),
        "ready_documents": Document.query.filter_by(status="ready").count(),
        "chat_entries": ChatHistory.query.count(),
        "logs": SystemLog.query.count(),
    })

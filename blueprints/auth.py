from datetime import datetime
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, make_response
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity, get_jwt,
    set_access_cookies, set_refresh_cookies,
    unset_jwt_cookies,
)
from extensions import db, bcrypt
from models import User, TokenBlocklist, SystemLog

auth_bp = Blueprint("auth", __name__)


def _log(action, user_id=None, details=None, level="INFO"):
    try:
        log = SystemLog(level=level, action=action, user_id=user_id, details=details)
        db.session.add(log)
        db.session.commit()
    except Exception:
        pass


# ── Page routes ────────────────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@auth_bp.route("/register", methods=["GET"])
def register_page():
    return render_template("register.html")


# ── API routes ─────────────────────────────────────────────────────────────────

@auth_bp.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"error": "name, email and password are required"}), 400

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 409

    pw_hash = bcrypt.generate_password_hash(password).decode("utf-8")
    user = User(name=name, email=email, password_hash=pw_hash, role="user")
    db.session.add(user)
    db.session.commit()

    _log("USER_REGISTERED", user.id, f"New user: {email}")
    return jsonify({"message": "Registration successful", "user": user.to_dict()}), 201


@auth_bp.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.check_password_hash(user.password_hash, password):
        return jsonify({"error": "Invalid email or password"}), 401

    if not user.is_active:
        return jsonify({"error": "Account is disabled"}), 403

    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "name": user.name},
    )
    refresh_token = create_refresh_token(identity=str(user.id))

    resp = make_response(
        jsonify({
            "message": "Login successful",
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": user.to_dict(),
        })
    )
    set_access_cookies(resp, access_token)
    set_refresh_cookies(resp, refresh_token)

    _log("USER_LOGIN", user.id, f"Login: {email}")
    return resp


@auth_bp.route("/api/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    user_id = get_jwt_identity()
    user = User.query.get(int(user_id))
    if not user or not user.is_active:
        return jsonify({"error": "User not found or disabled"}), 401

    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "name": user.name},
    )
    resp = make_response(jsonify({"access_token": access_token}))
    set_access_cookies(resp, access_token)
    return resp


@auth_bp.route("/api/logout", methods=["POST"])
@jwt_required(verify_type=False, optional=True)
def logout():
    try:
        jwt_data = get_jwt()
        if jwt_data:
            jti = jwt_data.get("jti")
            if jti:
                bl = TokenBlocklist(jti=jti)
                db.session.add(bl)
                db.session.commit()
    except Exception:
        pass

    resp = make_response(jsonify({"message": "Logged out"}))
    unset_jwt_cookies(resp)
    return resp


@auth_bp.route("/api/me", methods=["GET"])
@jwt_required()
def me():
    user_id = get_jwt_identity()
    user = User.query.get(int(user_id))
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user.to_dict())

"""
RAG Knowledge Base — Main Application Entry Point
Run: python app.py
"""
import os
import logging
from datetime import datetime

from flask import Flask, jsonify
from dotenv import load_dotenv

load_dotenv()


def create_app(config_name: str = "default") -> Flask:
    app = Flask(__name__)

    # ── Config ────────────────────────────────────────────────────────
    from config import config
    app.config.from_object(config[config_name])

    # Ensure required directories exist
    for dir_key in ("UPLOAD_FOLDER", "VECTOR_STORE_DIR", "LOG_DIR"):
        os.makedirs(app.config[dir_key], exist_ok=True)

    # ── Logging ───────────────────────────────────────────────────────
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(os.path.join(app.config["LOG_DIR"], "app.log")),
        ],
    )

    # ── Extensions ────────────────────────────────────────────────────
    from extensions import db, jwt, bcrypt
    db.init_app(app)
    jwt.init_app(app)
    bcrypt.init_app(app)

    # ── JWT Callbacks ─────────────────────────────────────────────────
    from models import TokenBlocklist

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        jti = jwt_payload["jti"]
        token = TokenBlocklist.query.filter_by(jti=jti).first()
        return token is not None

    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({"error": "Token has expired", "code": "token_expired"}), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        return jsonify({"error": "Invalid token", "code": "invalid_token"}), 401

    @jwt.unauthorized_loader
    def missing_token_callback(error):
        return jsonify({"error": "Authorization required", "code": "authorization_required"}), 401

    # ── Blueprints ────────────────────────────────────────────────────
    from blueprints.auth import auth_bp
    from blueprints.documents import docs_bp
    from blueprints.rag_routes import rag_bp
    from blueprints.admin import admin_bp
    from blueprints.ui import ui_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(docs_bp)
    app.register_blueprint(rag_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ui_bp)

    # ── Database Init ─────────────────────────────────────────────────
    with app.app_context():
        from models import User, Document, ChatHistory, SystemLog, TokenBlocklist
        db.create_all()
        _seed_admin(app)

    # ── Error Handlers ────────────────────────────────────────────────
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(413)
    def file_too_large(e):
        mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return jsonify({"error": f"File too large. Maximum size is {mb}MB"}), 413

    @app.errorhandler(500)
    def internal_error(e):
        app.logger.error(f"Internal server error: {e}")
        return jsonify({"error": "Internal server error"}), 500

    app.logger.info("✅ RAG Knowledge Base initialized successfully")
    return app


def _seed_admin(app: Flask):
    """Create default admin user if not exists."""
    from extensions import db, bcrypt
    from models import User

    admin_email = os.getenv("ADMIN_EMAIL", "admin@ragkb.local")
    admin_password = os.getenv("ADMIN_PASSWORD", "admin1234")

    with app.app_context():
        existing = User.query.filter_by(email=admin_email).first()
        if not existing:
            pw_hash = bcrypt.generate_password_hash(admin_password).decode("utf-8")
            admin = User(
                name="Administrator",
                email=admin_email,
                password_hash=pw_hash,
                role="admin",
            )
            db.session.add(admin)
            db.session.commit()
            app.logger.info(f"🔑 Default admin created: {admin_email} / {admin_password}")
        else:
            app.logger.info(f"👤 Admin already exists: {admin_email}")


if __name__ == "__main__":
    flask_app = create_app(os.getenv("FLASK_ENV", "development"))
    port = int(os.getenv("PORT", 5000))
    flask_app.logger.info(f"🚀 Starting RAG Knowledge Base on http://localhost:{port}")
    flask_app.run(host="0.0.0.0", port=port, debug=True)

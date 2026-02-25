from flask import Blueprint, render_template, redirect, url_for
ui_bp = Blueprint("ui", __name__)

@ui_bp.route("/")
def index(): return redirect(url_for("ui.chat"))
@ui_bp.route("/chat")
def chat(): return render_template("chat.html")
@ui_bp.route("/dashboard")
def dashboard(): return render_template("dashboard.html")
@ui_bp.route("/admin")
def admin_panel(): return render_template("admin.html")
@ui_bp.route("/analytics")
def analytics(): return render_template("analytics.html")

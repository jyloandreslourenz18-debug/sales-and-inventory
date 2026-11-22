from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from services.auth_service import authenticate_admin

auth_bp = Blueprint("auth", __name__)


def _safe_next_url(candidate):
    if candidate and candidate.startswith("/") and not candidate.startswith("//") and "\\" not in candidate:
        return candidate
    return url_for("dashboard.dashboard")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_user_id"):
        return redirect(url_for("dashboard.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        try:
            admin = authenticate_admin(username, password)
        except Exception:
            current_app.logger.exception("Unable to authenticate admin user")
            flash("Sign-in is temporarily unavailable. Please try again.", "danger")
        else:
            if admin is None:
                flash("Username or password is incorrect.", "danger")
            else:
                next_url = _safe_next_url(request.args.get("next"))
                session.clear()
                session["admin_user_id"] = admin["user_id"]
                session["admin_username"] = admin["username"]
                return redirect(next_url)

    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))

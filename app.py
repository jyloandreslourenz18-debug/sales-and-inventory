import hmac
import os
import secrets
import threading
import webbrowser
from pathlib import Path

import click

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.serving import is_running_from_reloader

from config import Config, LOW_STOCK_THRESHOLD
from database import db_cursor
from routes.auth_routes import auth_bp
from routes.dashboard_routes import dashboard_bp
from routes.inventory_routes import inventory_bp
from routes.product_routes import product_bp
from routes.report_routes import report_bp
from routes.sales_routes import sales_bp
from services.auth_service import create_admin


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(product_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(report_bp)

    @app.context_processor
    def inject_csrf_token():
        return {
            "csrf_token": session.setdefault("csrf_token", secrets.token_urlsafe(32)),
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
        }

    @app.before_request
    def require_admin_and_validate_csrf():
        if request.endpoint == "static":
            return None

        if request.method == "POST":
            expected_token = session.get("csrf_token", "")
            submitted_token = request.form.get("csrf_token", "")
            if not expected_token or not hmac.compare_digest(expected_token, submitted_token):
                abort(400, description="The form expired or was invalid. Refresh the page and try again.")

        public_endpoints = {"auth.login", "health_check"}
        if request.endpoint not in public_endpoints and not session.get("admin_user_id"):
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return None

    @app.cli.command("create-admin")
    def create_admin_command():
        """Create an admin account with a securely hashed password."""
        username = click.prompt("Admin username").strip()
        if not username or len(username) > 80:
            raise click.ClickException("Username must contain 1 to 80 characters.")
        password = click.prompt(
            "Admin password", hide_input=True, confirmation_prompt=True
        )
        if len(password) < 10:
            raise click.ClickException("Password must be at least 10 characters.")
        try:
            create_admin(username, password)
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        except Exception as error:
            app.logger.exception("Unable to create admin account")
            raise click.ClickException(
                "Could not create the account. Check the database connection and schema."
            ) from error
        click.echo(f"Admin account '{username}' created.")

    @app.get("/api/health")
    def health_check():
        try:
            with db_cursor() as (_, cursor):
                cursor.execute(
                    """SELECT table_name FROM information_schema.tables
                       WHERE table_schema=DATABASE()"""
                )
                tables = {row["table_name"] for row in cursor.fetchall()}
                required = {"products", "sales", "sale_items", "stock_movements", "users"}
                missing = sorted(required - tables)
                if missing:
                    return jsonify(
                        status="error",
                        message="Database schema is incomplete. Import database/inventory_sales_db.sql.",
                        missing_tables=missing,
                    ), 503
                cursor.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema=DATABASE() AND table_name='products'"""
                )
                product_columns = {row["column_name"] for row in cursor.fetchall()}
                missing_columns = sorted({"brand"} - product_columns)
                if missing_columns:
                    return jsonify(
                        status="error",
                        message="Database schema is incomplete. Import database/inventory_sales_db.sql.",
                        missing_columns=missing_columns,
                    ), 503
                cursor.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema=DATABASE() AND table_name='sales'"""
                )
                sales_columns = {row["column_name"] for row in cursor.fetchall()}
                missing_sales_columns = sorted(
                    {"amount_received", "change_amount"} - sales_columns
                )
                if missing_sales_columns:
                    return jsonify(
                        status="error",
                        message="Database schema is incomplete. Import database/inventory_sales_db.sql.",
                        missing_columns=missing_sales_columns,
                    ), 503
                cursor.execute("SELECT DATABASE() AS database_name")
                database_name = cursor.fetchone()["database_name"]
            return jsonify(status="success", database=database_name)
        except Exception:
            app.logger.exception("Database health check failed")
            return jsonify(status="error", message="Database connection failed."), 503

    @app.errorhandler(404)
    def page_not_found(error):
        app.logger.info("Page not found: %s", error)
        return render_template(
            "error.html", message="The page you requested was not found."
        ), 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.exception("Unhandled application error: %s", error)
        return render_template(
            "error.html",
            message="An unexpected error occurred. Check the application log and database connection.",
        ), 500

    return app


app = create_app()


def open_chrome():
    chrome_locations = (
        Path(os.environ.get("PROGRAMFILES", "C:\\Program Files"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
    )
    chrome_path = next((path for path in chrome_locations if path.is_file()), None)
    if chrome_path is None:
        app.logger.error("Google Chrome was not found; open http://127.0.0.1:5000 manually.")
        return
    webbrowser.BackgroundBrowser(str(chrome_path)).open("http://127.0.0.1:5000")


if __name__ == "__main__":
    if not app.config["DEBUG"] or is_running_from_reloader():
        threading.Timer(1.0, open_chrome).start()
    app.run(debug=app.config["DEBUG"])
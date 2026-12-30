"""Flask application factory and process entry point."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __package__:
    from .core import *
    from .response_crypto import response_key
    from .routes.admin import bp as admin_bp
    from .routes.announcements import bp as announcements_bp
    from .routes.issue_reports import bp as issue_reports_bp, record_unexpected_diagnostic
    from .routes.auth import bp as auth_bp
    from .routes.evaluator import bp as evaluator_bp
else:
    from core import *
    from response_crypto import response_key
    from routes.admin import bp as admin_bp
    from routes.announcements import bp as announcements_bp
    from routes.issue_reports import bp as issue_reports_bp, record_unexpected_diagnostic
    from routes.auth import bp as auth_bp
    from routes.evaluator import bp as evaluator_bp


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        GOOGLE_CLIENT_ID=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        SUBMISSION_DATA_KEY=os.getenv("SUBMISSION_DATA_KEY"),
        FRONTEND_ORIGINS=[
            item.strip()
            for item in os.getenv(
                "FRONTEND_ORIGINS",
                "http://localhost:3000,http://127.0.0.1:3000,https://gsu.capsu.edu.ph",
            ).split(",")
            if item.strip()
        ],
        COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
        MAX_CONTENT_LENGTH=64 * 1024,
        WEB_PUSH_PUBLIC_KEY=os.getenv("WEB_PUSH_PUBLIC_KEY", ""),
        WEB_PUSH_PRIVATE_KEY=os.getenv("WEB_PUSH_PRIVATE_KEY", ""),
        WEB_PUSH_SUBJECT=os.getenv("WEB_PUSH_SUBJECT", ""),
        ISSUE_REPORT_DB=os.getenv("ISSUE_REPORT_DB") or str(Path(__file__).resolve().parent / "instance" / "issue-reports.sqlite3"),
        DB_FACTORY=_connect,
        TESTING=False,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError(
            "Set SECRET_KEY in backend/.env, or backend/.env.production with APP_ENV=production, "
            "before starting the API."
        )
    if app.testing and (not test_config or "SUBMISSION_DATA_KEY" not in test_config):
        app.config["RESPONSE_KEY_BYTES"] = bytes(32)
    else:
        configured_key = app.config["SUBMISSION_DATA_KEY"]
        if not configured_key:
            raise RuntimeError("Set SUBMISSION_DATA_KEY in the backend environment before starting the API.")
        if configured_key == app.config["SECRET_KEY"]:
            raise RuntimeError("Use a separate key for SUBMISSION_DATA_KEY.")
        app.config["RESPONSE_KEY_BYTES"] = response_key(configured_key)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=app.config["COOKIE_SECURE"],
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    for logger_name in ("werkzeug", "gunicorn.access"):
        logger = logging.getLogger(logger_name)
        if not any(isinstance(item, SuppressSubmissionAccessLog) for item in logger.filters):
            logger.addFilter(SuppressSubmissionAccessLog())

    @app.before_request
    def enforce_origin() -> None:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("Origin")
            google_redirect = (
                request.path == "/api/auth/google/redirect"
                and origin == "https://accounts.google.com"
            )
            if origin and origin not in app.config["FRONTEND_ORIGINS"] and not google_redirect:
                raise ApiError("Origin is not allowed.", 403)

    @app.after_request
    def cors_headers(response):
        origin = request.headers.get("Origin")
        if origin in app.config["FRONTEND_ORIGINS"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response.headers.add("Vary", "Origin")
        if response.status_code < 400 and request.method == "GET" and request.path == "/api/announcements":
            response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
        elif (
            response.status_code < 400
            and request.method == "GET"
            and request.path.startswith("/api/announcements/files/")
        ):
            response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=300"
        else:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        return jsonify(error=error.message), error.status

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return jsonify(error=error.description), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        record_unexpected_diagnostic(request.path, request.method, error)
        if request.path == "/api/evaluator/submit":
            app.logger.error(
                "Evaluation submission failed: exception=%s database_errno=%s sqlstate=%s",
                type(error).__name__,
                getattr(error, "errno", None),
                getattr(error, "sqlstate", None),
            )
            return jsonify(error="Submission could not be completed. Please try again."), 503
        if request.path != "/api/admin/submissions/review":
            app.logger.error("Unhandled API error")
        return jsonify(error="The request could not be completed."), 500

    @app.route("/api/<path:_path>", methods=["OPTIONS"])
    def options(_path: str):
        return "", 204

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")








































    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(announcements_bp)
    app.register_blueprint(issue_reports_bp)
    app.register_blueprint(evaluator_bp)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG") == "1")

"""Builds the Flask application and connects its layers.

routes (web pages)  ->  service (library rules)  ->  repositories (stored data)
"""

from datetime import date

from flask import Flask, render_template
from flask_wtf import CSRFProtect
from werkzeug.exceptions import HTTPException

from app.config import load_config
from app.errors import NotFoundError, StorageUnavailableError
from app.repositories import build_repositories
from app.routes import pages
from app.sample_data import add_sample_data
from app.service import LibraryService


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(load_config())
    app.config.update(overrides or {})
    CSRFProtect(app)

    repos = build_repositories(app.config)
    service = LibraryService(
        repos,
        loan_days=app.config["LOAN_DAYS"],
        max_active_loans=app.config["MAX_ACTIVE_LOANS"],
    )
    app.extensions["library"] = service
    app.register_blueprint(pages)

    if app.config["REPOSITORY_BACKEND"] == "memory":
        # Memory starts empty every time, so give it something to show.
        add_sample_data(repos, service.loan_days)

    @app.cli.command("seed")
    def seed():
        """Add sample books, members and loans to an empty library."""
        if add_sample_data(repos, service.loan_days):
            print("Sample data added.")
        else:
            print("Skipped: the library already has records.")

    @app.context_processor
    def shared_values():
        return {"today": date.today(), "storage_name": service.storage_name}

    @app.template_filter("day")
    def format_day(value: date) -> str:
        return f"{value:%b} {value.day}, {value.year}"

    @app.errorhandler(NotFoundError)
    def not_found(error):
        return render_template("error.html", title="Not found", message=str(error)), 404

    @app.errorhandler(StorageUnavailableError)
    def storage_unavailable(error):
        message = "The library records cannot be reached. Check that the database is running."
        return render_template("error.html", title="Database offline", message=message), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        return (
            render_template("error.html", title=error.name, message=error.description),
            error.code,
        )

    return app

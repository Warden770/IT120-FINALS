"""Entry point used by Gunicorn and the `flask` command."""

from app import create_app

app = create_app()

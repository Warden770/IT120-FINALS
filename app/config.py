"""Settings come from environment variables, so no secrets live in the code."""

import os
import secrets


def load_config() -> dict:
    return {
        # Docker Compose always supplies SECRET_KEY. The random fallback is only
        # for quick runs; open forms stop working when the app restarts.
        "SECRET_KEY": os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        # Which repository implementation to use: "postgres" or "memory".
        "REPOSITORY_BACKEND": os.environ.get("REPOSITORY_BACKEND", "postgres"),
        "DB_HOST": os.environ.get("DB_HOST", "localhost"),
        "DB_PORT": os.environ.get("DB_PORT", "5432"),
        "DB_NAME": os.environ.get("DB_NAME", "library"),
        "DB_USER": os.environ.get("DB_USER", "library"),
        "DB_PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "LOAN_DAYS": int(os.environ.get("LOAN_DAYS", "7")),
        "MAX_ACTIVE_LOANS": int(os.environ.get("MAX_ACTIVE_LOANS", "3")),
    }

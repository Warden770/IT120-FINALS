"""REPOSITORY PATTERN, part 3: choosing the implementation.

REPOSITORY_BACKEND decides which one the application receives. The service,
routes and pages do not change when the storage does.
"""

from app.repositories.base import Repositories
from app.repositories.memory import build_memory_repositories
from app.repositories.postgres import build_postgres_repositories


def build_repositories(config: dict) -> Repositories:
    backend = config["REPOSITORY_BACKEND"]
    if backend == "postgres":
        return build_postgres_repositories(config)
    if backend == "memory":
        return build_memory_repositories()
    raise ValueError(f'REPOSITORY_BACKEND must be "postgres" or "memory", not "{backend}".')

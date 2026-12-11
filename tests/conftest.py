"""Every test that uses `repos` runs twice: in memory and on PostgreSQL.

That is the point of the Repository Pattern: both implementations must behave
the same way, so the same tests must pass on both.
"""

import os

import pytest

from app.repositories import build_repositories
from app.service import LibraryService

TEST_DB_HOST = os.environ.get("TEST_DB_HOST")


@pytest.fixture(scope="session")
def postgres_repos():
    if not TEST_DB_HOST:
        pytest.skip("TEST_DB_HOST is not set; use compose.test.yaml to test PostgreSQL")
    return build_repositories(
        {
            "REPOSITORY_BACKEND": "postgres",
            "DB_HOST": TEST_DB_HOST,
            "DB_PORT": "5432",
            "DB_NAME": "library",
            "DB_USER": "library",
            "DB_PASSWORD": "",
        }
    )


@pytest.fixture(params=["memory", "postgres"])
def repos(request):
    if request.param == "memory":
        return build_repositories({"REPOSITORY_BACKEND": "memory"})
    repos = request.getfixturevalue("postgres_repos")
    with repos.transaction() as connection:
        connection.execute("TRUNCATE loans, books, members RESTART IDENTITY")
    return repos


@pytest.fixture
def library(repos):
    return LibraryService(repos, loan_days=7, max_active_loans=2)

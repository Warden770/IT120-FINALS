"""The web pages, run on the in-memory repositories."""

import pytest

from app import create_app
from app.errors import StorageUnavailableError


@pytest.fixture
def app():
    return create_app(
        {"REPOSITORY_BACKEND": "memory", "WTF_CSRF_ENABLED": False, "SECRET_KEY": "test"}
    )


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.mark.parametrize(
    "path",
    ["/", "/books", "/books/new", "/members", "/members/new", "/loans?status=all", "/loans/new"],
)
def test_pages_open(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", ["/books/999/edit", "/books/0/edit", "/loans?status=x", "/nope"])
def test_missing_pages_show_404(client, path):
    assert client.get(path).status_code == 404


def test_adding_a_book_shows_it_safely_in_the_list(client):
    form = {"title": "<b>Bold</b>", "author": "A", "isbn": "9", "total_copies": "1"}
    page = client.post("/books/new", data=form, follow_redirects=True)
    assert "Book saved." in page.text
    assert "&lt;b&gt;Bold&lt;/b&gt;" in page.text


def test_invalid_book_keeps_what_was_typed(client):
    form = {"title": "My Book", "author": "", "isbn": "9", "total_copies": "1"}
    page = client.post("/books/new", data=form)
    assert page.status_code == 400
    assert "Author is required." in page.text
    assert 'value="My Book"' in page.text


def test_lending_and_returning(client, app):
    library = app.extensions["library"]
    book = library.list_books("Clean Code")[0]
    member = library.list_members("Angela")[0]
    page = client.post(
        "/loans/new", data={"book_id": book.id, "member_id": member.id}, follow_redirects=True
    )
    assert "Angela Villanueva borrowed “Clean Code”." in page.text

    loan = next(loan for loan in library.list_loans("active") if loan.book_id == book.id)
    page = client.post(f"/loans/{loan.id}/return", follow_redirects=True)
    assert "Book returned." in page.text


@pytest.mark.parametrize(
    "back, target",
    [
        ("dashboard", "/"),
        ("overdue", "/loans?status=overdue"),
        ("https://example.com", "/loans"),
    ],
)
def test_returning_goes_back_to_the_same_list(client, back, target):
    assert client.post("/loans/1/return", data={"back": back}).location == target


def test_lending_without_a_choice_explains_the_problem(client):
    page = client.post("/loans/new", data={})
    assert page.status_code == 400
    assert "Choose a book and a member." in page.text


def test_forms_without_a_security_token_are_refused():
    app = create_app({"REPOSITORY_BACKEND": "memory", "SECRET_KEY": "test"})
    assert app.test_client().post("/books/1/delete").status_code == 400


def test_storage_failure_is_reported(client, app, monkeypatch):
    def fail(*args):
        raise StorageUnavailableError

    assert client.get("/health").json == {"status": "ok", "storage": "In-memory"}
    books = app.extensions["library"]._repos.books
    monkeypatch.setattr(books, "get", fail)
    monkeypatch.setattr(books, "list", fail)
    assert client.get("/health").status_code == 503
    assert client.get("/books").status_code == 503


def test_unknown_backend_is_refused():
    with pytest.raises(ValueError, match="REPOSITORY_BACKEND"):
        create_app({"REPOSITORY_BACKEND": "mysql"})

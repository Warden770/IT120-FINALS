"""REPOSITORY PATTERN, part 2a: the PostgreSQL implementation.

This is the only Python file in the application that contains SQL.
"""

import atexit
from contextlib import contextmanager
from contextvars import ContextVar

from psycopg import OperationalError
from psycopg.conninfo import make_conninfo
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.errors import DuplicateError, InUseError, StorageUnavailableError
from app.models import Book, Loan, Member
from app.repositories.base import (
    BookRepository,
    LoanRepository,
    MemberRepository,
    Repositories,
)


class Database:
    """Hands out pooled connections and keeps one transaction per unit of work."""

    def __init__(self, conninfo: str):
        self._pool = ConnectionPool(
            conninfo,
            min_size=1,
            max_size=5,
            timeout=5,
            kwargs={"row_factory": dict_row},
            check=ConnectionPool.check_connection,
            open=True,
        )
        atexit.register(self._pool.close)
        self._current = ContextVar("connection", default=None)

    @contextmanager
    def transaction(self):
        """Commit when the block ends, roll back if it raises. Nested use joins in."""
        connection = self._current.get()
        if connection is not None:
            yield connection
            return
        try:
            with self._pool.connection() as connection:
                token = self._current.set(connection)
                try:
                    yield connection
                finally:
                    self._current.reset(token)
        except OperationalError as error:
            raise StorageUnavailableError("The database cannot be reached.") from error

    def query(self, sql: str, params=()) -> list[dict]:
        with self.transaction() as connection:
            return connection.execute(sql, params).fetchall()

    def execute(self, sql: str, params=()) -> int:
        """Run a statement and return how many rows it affected."""
        with self.transaction() as connection:
            return connection.execute(sql, params).rowcount


class PostgresBookRepository(BookRepository):
    _SELECT = """
        SELECT b.id, b.title, b.author, b.isbn, b.category, b.total_copies,
               (SELECT count(*) FROM loans l
                 WHERE l.book_id = b.id AND l.returned_on IS NULL) AS borrowed
          FROM books b
    """

    def __init__(self, db: Database):
        self._db = db

    def list(self, search=""):
        rows = self._db.query(
            self._SELECT
            + """
            WHERE strpos(lower(concat_ws(' ', b.title, b.author, b.isbn, b.category)),
                         lower(%s)) > 0
            ORDER BY lower(b.title), b.id
            """,
            (search,),
        )
        return [Book(**row) for row in rows]

    def get(self, book_id):
        rows = self._db.query(self._SELECT + " WHERE b.id = %s", (book_id,))
        return Book(**rows[0]) if rows else None

    def lock(self, book_id):
        self._db.execute("SELECT 1 FROM books WHERE id = %s FOR UPDATE", (book_id,))

    def add(self, book):
        try:
            rows = self._db.query(
                """
                INSERT INTO books (title, author, isbn, category, total_copies)
                VALUES (%s, %s, %s, %s, %s) RETURNING id
                """,
                (book.title, book.author, book.isbn, book.category, book.total_copies),
            )
        except UniqueViolation as error:
            raise DuplicateError from error
        return rows[0]["id"]

    def update(self, book):
        try:
            self._db.execute(
                """
                UPDATE books
                   SET title = %s, author = %s, isbn = %s, category = %s, total_copies = %s
                 WHERE id = %s
                """,
                (book.title, book.author, book.isbn, book.category, book.total_copies, book.id),
            )
        except UniqueViolation as error:
            raise DuplicateError from error

    def delete(self, book_id):
        try:
            self._db.execute("DELETE FROM books WHERE id = %s", (book_id,))
        except ForeignKeyViolation as error:
            raise InUseError from error


class PostgresMemberRepository(MemberRepository):
    _SELECT = """
        SELECT m.id, m.student_no, m.name, m.email,
               (SELECT count(*) FROM loans l
                 WHERE l.member_id = m.id AND l.returned_on IS NULL) AS borrowed
          FROM members m
    """

    def __init__(self, db: Database):
        self._db = db

    def list(self, search=""):
        rows = self._db.query(
            self._SELECT
            + """
            WHERE strpos(lower(concat_ws(' ', m.name, m.student_no, m.email)), lower(%s)) > 0
            ORDER BY lower(m.name), m.id
            """,
            (search,),
        )
        return [Member(**row) for row in rows]

    def get(self, member_id):
        rows = self._db.query(self._SELECT + " WHERE m.id = %s", (member_id,))
        return Member(**rows[0]) if rows else None

    def lock(self, member_id):
        self._db.execute("SELECT 1 FROM members WHERE id = %s FOR UPDATE", (member_id,))

    def add(self, member):
        try:
            rows = self._db.query(
                "INSERT INTO members (student_no, name, email) VALUES (%s, %s, %s) RETURNING id",
                (member.student_no, member.name, member.email),
            )
        except UniqueViolation as error:
            raise DuplicateError from error
        return rows[0]["id"]

    def update(self, member):
        try:
            self._db.execute(
                "UPDATE members SET student_no = %s, name = %s, email = %s WHERE id = %s",
                (member.student_no, member.name, member.email, member.id),
            )
        except UniqueViolation as error:
            raise DuplicateError from error

    def delete(self, member_id):
        try:
            self._db.execute("DELETE FROM members WHERE id = %s", (member_id,))
        except ForeignKeyViolation as error:
            raise InUseError from error


class PostgresLoanRepository(LoanRepository):
    # Fixed text chosen by key, never user input, so it is safe to place in SQL.
    _CONDITIONS = {
        "all": "TRUE",
        "active": "l.returned_on IS NULL",
        "overdue": "l.returned_on IS NULL AND l.due_on < %(today)s",
        "returned": "l.returned_on IS NOT NULL",
    }

    def __init__(self, db: Database):
        self._db = db

    def list(self, status, today):
        # Open loans first (soonest due on top), then the latest returns.
        rows = self._db.query(
            f"""
            SELECT l.id, l.book_id, l.member_id, l.borrowed_on, l.due_on, l.returned_on,
                   b.title AS book_title, m.name AS member_name
              FROM loans l
              JOIN books b ON b.id = l.book_id
              JOIN members m ON m.id = l.member_id
             WHERE {self._CONDITIONS[status]}
             ORDER BY l.returned_on DESC NULLS FIRST, l.due_on, l.id
            """,
            {"today": today},
        )
        return [Loan(**row) for row in rows]

    def add(self, loan):
        try:
            rows = self._db.query(
                """
                INSERT INTO loans (book_id, member_id, borrowed_on, due_on, returned_on)
                VALUES (%s, %s, %s, %s, %s) RETURNING id
                """,
                (loan.book_id, loan.member_id, loan.borrowed_on, loan.due_on, loan.returned_on),
            )
        except UniqueViolation as error:
            raise DuplicateError from error
        return rows[0]["id"]

    def mark_returned(self, loan_id, returned_on):
        changed = self._db.execute(
            "UPDATE loans SET returned_on = %s WHERE id = %s AND returned_on IS NULL",
            (returned_on, loan_id),
        )
        return changed == 1


def build_postgres_repositories(config: dict) -> Repositories:
    db = Database(
        make_conninfo(
            host=config["DB_HOST"],
            port=config["DB_PORT"],
            dbname=config["DB_NAME"],
            user=config["DB_USER"],
            password=config["DB_PASSWORD"],
        )
    )
    return Repositories(
        name="PostgreSQL",
        books=PostgresBookRepository(db),
        members=PostgresMemberRepository(db),
        loans=PostgresLoanRepository(db),
        transaction=db.transaction,
    )

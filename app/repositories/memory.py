"""REPOSITORY PATTERN, part 2b: the in-memory implementation.

Keeps records in Python dictionaries. Useful for tests and for running the app
without a database. Everything is lost when the app stops.
"""

from dataclasses import replace
from datetime import date
from itertools import count
from threading import RLock

from app.errors import DuplicateError, InUseError
from app.repositories.base import (
    BookRepository,
    LoanRepository,
    MemberRepository,
    Repositories,
)


class MemoryStore:
    """The "tables" shared by the in-memory repositories.

    The lock lets one unit of work run at a time. Unlike PostgreSQL it cannot
    undo earlier steps, so the service checks every rule before it writes.
    """

    def __init__(self):
        self.books = {}
        self.members = {}
        self.loans = {}
        self.ids = count(1)
        self.lock = RLock()

    def open_loans(self, **match) -> int:
        """Count unreturned loans whose fields equal the given values."""
        return sum(
            loan.returned_on is None
            and all(getattr(loan, field) == value for field, value in match.items())
            for loan in self.loans.values()
        )


class MemoryBookRepository(BookRepository):
    def __init__(self, store: MemoryStore):
        self._store = store

    def _with_borrowed(self, book):
        return replace(book, borrowed=self._store.open_loans(book_id=book.id))

    def _check_unique(self, book):
        if any(b.isbn == book.isbn and b.id != book.id for b in self._store.books.values()):
            raise DuplicateError

    def list(self, search=""):
        with self._store.lock:
            found = [
                self._with_borrowed(b)
                for b in self._store.books.values()
                if search.lower() in f"{b.title} {b.author} {b.isbn} {b.category}".lower()
            ]
        return sorted(found, key=lambda b: (b.title.lower(), b.id))

    def get(self, book_id):
        with self._store.lock:
            book = self._store.books.get(book_id)
            return self._with_borrowed(book) if book else None

    def lock(self, book_id):
        pass  # the surrounding transaction already holds the store's lock

    def add(self, book):
        with self._store.lock:
            self._check_unique(book)
            new_id = next(self._store.ids)
            self._store.books[new_id] = replace(book, id=new_id)
            return new_id

    def update(self, book):
        with self._store.lock:
            self._check_unique(book)
            if book.id in self._store.books:
                self._store.books[book.id] = replace(book)

    def delete(self, book_id):
        with self._store.lock:
            if any(loan.book_id == book_id for loan in self._store.loans.values()):
                raise InUseError
            self._store.books.pop(book_id, None)


class MemoryMemberRepository(MemberRepository):
    def __init__(self, store: MemoryStore):
        self._store = store

    def _with_borrowed(self, member):
        return replace(member, borrowed=self._store.open_loans(member_id=member.id))

    def _check_unique(self, member):
        if any(
            m.student_no == member.student_no and m.id != member.id
            for m in self._store.members.values()
        ):
            raise DuplicateError

    def list(self, search=""):
        with self._store.lock:
            found = [
                self._with_borrowed(m)
                for m in self._store.members.values()
                if search.lower() in f"{m.name} {m.student_no} {m.email}".lower()
            ]
        return sorted(found, key=lambda m: (m.name.lower(), m.id))

    def get(self, member_id):
        with self._store.lock:
            member = self._store.members.get(member_id)
            return self._with_borrowed(member) if member else None

    def lock(self, member_id):
        pass  # the surrounding transaction already holds the store's lock

    def add(self, member):
        with self._store.lock:
            self._check_unique(member)
            new_id = next(self._store.ids)
            self._store.members[new_id] = replace(member, id=new_id)
            return new_id

    def update(self, member):
        with self._store.lock:
            self._check_unique(member)
            if member.id in self._store.members:
                self._store.members[member.id] = replace(member)

    def delete(self, member_id):
        with self._store.lock:
            if any(loan.member_id == member_id for loan in self._store.loans.values()):
                raise InUseError
            self._store.members.pop(member_id, None)


class MemoryLoanRepository(LoanRepository):
    def __init__(self, store: MemoryStore):
        self._store = store

    def list(self, status, today):
        matches = {
            "all": lambda loan: True,
            "active": lambda loan: loan.returned_on is None,
            "overdue": lambda loan: loan.returned_on is None and loan.due_on < today,
            "returned": lambda loan: loan.returned_on is not None,
        }[status]
        with self._store.lock:
            found = [
                replace(
                    loan,
                    book_title=self._store.books[loan.book_id].title,
                    member_name=self._store.members[loan.member_id].name,
                )
                for loan in self._store.loans.values()
                if matches(loan)
            ]

        # Open loans first (soonest due on top), then the latest returns.
        def order(loan):
            closed = loan.returned_on or date.max
            return (-closed.toordinal(), loan.due_on, loan.id)

        return sorted(found, key=order)

    def add(self, loan):
        with self._store.lock:
            if loan.returned_on is None and self._store.open_loans(
                book_id=loan.book_id, member_id=loan.member_id
            ):
                raise DuplicateError
            new_id = next(self._store.ids)
            self._store.loans[new_id] = replace(loan, id=new_id)
            return new_id

    def mark_returned(self, loan_id, returned_on):
        with self._store.lock:
            loan = self._store.loans.get(loan_id)
            if loan is None or loan.returned_on is not None:
                return False
            self._store.loans[loan_id] = replace(loan, returned_on=returned_on)
            return True


def build_memory_repositories() -> Repositories:
    store = MemoryStore()
    return Repositories(
        name="In-memory",
        books=MemoryBookRepository(store),
        members=MemoryMemberRepository(store),
        loans=MemoryLoanRepository(store),
        transaction=lambda: store.lock,
    )

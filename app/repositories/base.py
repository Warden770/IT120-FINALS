"""REPOSITORY PATTERN, part 1: the interfaces.

These classes say WHAT the application can do with stored data, not HOW it is
stored. The service layer depends only on this file, so it runs unchanged on
any implementation (see postgres.py and memory.py).
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date

from app.models import Book, Loan, Member


class BookRepository(ABC):
    @abstractmethod
    def list(self, search: str = "") -> list[Book]:
        """Books ordered by title, optionally matching title, author, ISBN or category."""

    @abstractmethod
    def get(self, book_id: int) -> Book | None:
        """One book, or None if it does not exist."""

    @abstractmethod
    def lock(self, book_id: int) -> None:
        """Make other transactions wait before changing this book's loans or copies."""

    @abstractmethod
    def add(self, book: Book) -> int:
        """Save a new book and return its id. Raises DuplicateError if the ISBN is used."""

    @abstractmethod
    def update(self, book: Book) -> None:
        """Save changes to a book. Raises DuplicateError if the ISBN is used."""

    @abstractmethod
    def delete(self, book_id: int) -> None:
        """Delete a book. Raises InUseError if it appears in any loan."""


class MemberRepository(ABC):
    @abstractmethod
    def list(self, search: str = "") -> list[Member]:
        """Members ordered by name, optionally matching name, student number or email."""

    @abstractmethod
    def get(self, member_id: int) -> Member | None:
        """One member, or None if they do not exist."""

    @abstractmethod
    def lock(self, member_id: int) -> None:
        """Make other transactions wait before changing this member's loans."""

    @abstractmethod
    def add(self, member: Member) -> int:
        """Save a new member and return the id. Raises DuplicateError if the number is used."""

    @abstractmethod
    def update(self, member: Member) -> None:
        """Save changes to a member. Raises DuplicateError if the number is used."""

    @abstractmethod
    def delete(self, member_id: int) -> None:
        """Delete a member. Raises InUseError if they appear in any loan."""


class LoanRepository(ABC):
    @abstractmethod
    def list(self, status: str, today: date) -> list[Loan]:
        """Loans with status "all", "active", "overdue" or "returned"."""

    @abstractmethod
    def add(self, loan: Loan) -> int:
        """Save a new loan and return its id.

        Raises DuplicateError if the member already holds this book.
        """

    @abstractmethod
    def mark_returned(self, loan_id: int, returned_on: date) -> bool:
        """Close a loan. Returns False if it does not exist or is already closed."""


@dataclass
class Repositories:
    """The set of repositories the service works with."""

    name: str
    books: BookRepository
    members: MemberRepository
    loans: LoanRepository
    # Use as `with repos.transaction():` to group several steps into one.
    transaction: Callable[[], AbstractContextManager]

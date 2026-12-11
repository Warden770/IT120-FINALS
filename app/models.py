"""Plain data objects. They know nothing about Flask or the database."""

from dataclasses import dataclass
from datetime import date


@dataclass
class Book:
    title: str
    author: str
    isbn: str
    category: str = ""
    total_copies: int = 1
    id: int | None = None
    borrowed: int = 0  # copies out on loan; worked out by the repository

    @property
    def available(self) -> int:
        return self.total_copies - self.borrowed


@dataclass
class Member:
    student_no: str
    name: str
    email: str = ""
    id: int | None = None
    borrowed: int = 0  # books this member has not returned yet


@dataclass
class Loan:
    book_id: int
    member_id: int
    borrowed_on: date
    due_on: date
    returned_on: date | None = None
    id: int | None = None
    book_title: str = ""  # filled in by the repository for display
    member_name: str = ""

    def days_overdue(self, today: date) -> int:
        if self.returned_on is not None:
            return 0
        return max(0, (today - self.due_on).days)

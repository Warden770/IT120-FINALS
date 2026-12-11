"""Sample records for trying out the system."""

from datetime import date, timedelta

from app.models import Book, Loan, Member
from app.repositories.base import Repositories

BOOKS = [
    Book("Noli Me Tángere", "José Rizal", "978-0-14-303969-3", "Filipino literature", 4),
    Book("El Filibusterismo", "José Rizal", "978-0-14-310639-5", "Filipino literature", 3),
    Book("Design Patterns", "Erich Gamma et al.", "978-0-201-63361-0", "Computing", 2),
    Book("Clean Code", "Robert C. Martin", "978-0-13-235088-4", "Computing", 2),
    Book("Docker Deep Dive", "Nigel Poulton", "978-1-521-82280-7", "Computing", 1),
    Book("The Pragmatic Programmer", "David Thomas, Andrew Hunt", "978-0-13-595705-9", "Computing", 2),
]
# Invented people. Addresses at example.com never reach a real inbox.
MEMBERS = [
    Member("2023-00412", "Maria Santos", "maria.santos@example.com"),
    Member("2023-00587", "Carlo Reyes", "carlo.reyes@example.com"),
    Member("2024-00135", "Angela Villanueva", "angela.villanueva@example.com"),
]
# (book index, member index, borrowed this many days ago, returned this many days ago)
LOANS = [
    (4, 0, 12, None),  # overdue, and the only copy
    (2, 1, 5, None),
    (0, 2, 1, None),
    (3, 0, 20, 15),  # already returned
]


def add_sample_data(repos: Repositories, loan_days: int) -> bool:
    """Add the sample records if the library is empty. Returns False if it is not."""
    with repos.transaction():
        if repos.books.list() or repos.members.list():
            return False
        book_ids = [repos.books.add(book) for book in BOOKS]
        member_ids = [repos.members.add(member) for member in MEMBERS]
        today = date.today()
        for book, member, borrowed_ago, returned_ago in LOANS:
            borrowed_on = today - timedelta(days=borrowed_ago)
            returned_on = None if returned_ago is None else today - timedelta(days=returned_ago)
            repos.loans.add(
                Loan(
                    book_id=book_ids[book],
                    member_id=member_ids[member],
                    borrowed_on=borrowed_on,
                    due_on=borrowed_on + timedelta(days=loan_days),
                    returned_on=returned_on,
                )
            )
        return True

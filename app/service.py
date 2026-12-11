"""The library's rules. Uses the repository interfaces only: no SQL, no Flask."""

from datetime import date, timedelta

from app.errors import DuplicateError, InUseError, LibraryError, NotFoundError
from app.models import Book, Loan, Member
from app.repositories.base import Repositories

MAX_COPIES = 9999
MAX_TEXT = 200


def _text(value: str, label: str, required: bool = True) -> str:
    value = " ".join(value.replace("\x00", "").split())
    if required and not value:
        raise LibraryError(f"{label} is required.")
    if len(value) > MAX_TEXT:
        raise LibraryError(f"{label} must be {MAX_TEXT} characters or fewer.")
    return value


class LibraryService:
    def __init__(self, repos: Repositories, loan_days: int, max_active_loans: int):
        self._repos = repos
        self.loan_days = loan_days
        self.max_active_loans = max_active_loans

    @property
    def storage_name(self) -> str:
        return self._repos.name

    def check_storage(self) -> None:
        """Raise StorageUnavailableError if records cannot be read right now."""
        self._repos.books.get(0)

    # Books ---------------------------------------------------------------

    def list_books(self, search: str = "") -> list[Book]:
        return self._repos.books.list(search.replace("\x00", "").strip())

    def get_book(self, book_id: int) -> Book:
        book = self._repos.books.get(book_id)
        if book is None:
            raise NotFoundError("That book does not exist.")
        return book

    def save_book(
        self,
        title: str,
        author: str,
        isbn: str,
        category: str,
        total_copies: str,
        book_id: int | None = None,
    ) -> None:
        """Add a book, or update it when book_id is given."""
        try:
            copies = int(total_copies)
        except ValueError:
            raise LibraryError("Copies must be a whole number.") from None
        if not 1 <= copies <= MAX_COPIES:
            raise LibraryError(f"Copies must be between 1 and {MAX_COPIES}.")
        book = Book(
            id=book_id,
            title=_text(title, "Title"),
            author=_text(author, "Author"),
            isbn=_text(isbn, "ISBN"),
            category=_text(category, "Category", required=False),
            total_copies=copies,
        )
        try:
            with self._repos.transaction():
                if book_id is None:
                    self._repos.books.add(book)
                    return
                self._repos.books.lock(book_id)
                borrowed = self.get_book(book_id).borrowed
                if copies < borrowed:
                    raise LibraryError(
                        f"Copies cannot be fewer than the {borrowed} currently on loan."
                    )
                self._repos.books.update(book)
        except DuplicateError:
            raise LibraryError("Another book already uses that ISBN.") from None

    def delete_book(self, book_id: int) -> Book:
        book = self.get_book(book_id)
        try:
            self._repos.books.delete(book_id)
        except InUseError:
            raise LibraryError(
                f"“{book.title}” has a borrowing history, so it cannot be deleted."
            ) from None
        return book

    # Members -------------------------------------------------------------

    def list_members(self, search: str = "") -> list[Member]:
        return self._repos.members.list(search.replace("\x00", "").strip())

    def get_member(self, member_id: int) -> Member:
        member = self._repos.members.get(member_id)
        if member is None:
            raise NotFoundError("That member does not exist.")
        return member

    def save_member(
        self, student_no: str, name: str, email: str, member_id: int | None = None
    ) -> None:
        """Add a member, or update them when member_id is given."""
        member = Member(
            id=member_id,
            student_no=_text(student_no, "Student number"),
            name=_text(name, "Name"),
            email=_text(email, "Email", required=False),
        )
        if member.email and "@" not in member.email:
            raise LibraryError("Enter a valid email address, or leave it blank.")
        try:
            if member_id is None:
                self._repos.members.add(member)
            else:
                self.get_member(member_id)
                self._repos.members.update(member)
        except DuplicateError:
            raise LibraryError("Another member already uses that student number.") from None

    def delete_member(self, member_id: int) -> Member:
        member = self.get_member(member_id)
        try:
            self._repos.members.delete(member_id)
        except InUseError:
            raise LibraryError(
                f"{member.name} has a borrowing history, so they cannot be deleted."
            ) from None
        return member

    # Loans ---------------------------------------------------------------

    def list_loans(self, status: str = "all") -> list[Loan]:
        return self._repos.loans.list(status, date.today())

    def borrow(self, book_id: int, member_id: int) -> Loan:
        """Lend one copy of a book.

        The locks stop two people from borrowing the last copy at the same time.
        """
        with self._repos.transaction():
            self._repos.members.lock(member_id)
            self._repos.books.lock(book_id)
            member = self.get_member(member_id)
            book = self.get_book(book_id)

            if book.available < 1:
                raise LibraryError(f"No copies of “{book.title}” are available right now.")
            if member.borrowed >= self.max_active_loans:
                raise LibraryError(
                    f"{member.name} has reached the limit of "
                    f"{self.max_active_loans} borrowed books."
                )
            today = date.today()
            loan = Loan(
                book_id=book_id,
                member_id=member_id,
                borrowed_on=today,
                due_on=today + timedelta(days=self.loan_days),
                book_title=book.title,
                member_name=member.name,
            )
            try:
                loan.id = self._repos.loans.add(loan)
            except DuplicateError:
                raise LibraryError(
                    f"{member.name} already has a copy of “{book.title}”."
                ) from None
            return loan

    def return_loan(self, loan_id: int) -> None:
        if not self._repos.loans.mark_returned(loan_id, date.today()):
            raise LibraryError("That loan was already returned or does not exist.")

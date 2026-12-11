"""Library rules, checked on both repository implementations."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from app.errors import LibraryError, NotFoundError
from app.models import Loan
from app.sample_data import add_sample_data


def add_book(library, isbn="111", title="Clean Code", copies=1):
    library.save_book(title, "An Author", isbn, "Computing", str(copies))
    return library.list_books(isbn)[0].id


def add_member(library, number="S-1", name="Ana"):
    library.save_member(number, name, "")
    return library.list_members(number)[0].id


def test_book_can_be_added_changed_and_deleted(library):
    book_id = add_book(library)
    library.save_book("New Title", "Someone", "222", "", "5", book_id=book_id)
    book = library.get_book(book_id)
    assert (book.title, book.isbn, book.total_copies, book.available) == ("New Title", "222", 5, 5)

    library.delete_book(book_id)
    assert library.list_books() == []
    with pytest.raises(NotFoundError):
        library.get_book(book_id)


def test_member_can_be_added_changed_and_deleted(library):
    member_id = add_member(library)
    library.save_member("S-9", "Ben", "ben@example.com", member_id=member_id)
    member = library.get_member(member_id)
    assert (member.student_no, member.name, member.email) == ("S-9", "Ben", "ben@example.com")

    library.delete_member(member_id)
    assert library.list_members() == []


def test_lists_are_sorted_and_search_is_literal(library):
    add_book(library, "1", "banana")
    add_book(library, "2", "Apple 100%")
    assert [b.title for b in library.list_books()] == ["Apple 100%", "banana"]
    assert [b.title for b in library.list_books("APPLE")] == ["Apple 100%"]
    assert [b.title for b in library.list_books("%")] == ["Apple 100%"]


@pytest.mark.parametrize(
    "fields, message",
    [
        (("", "A", "1", "", "1"), "Title is required"),
        (("T", "A", "1", "", "0"), "between"),
        (("T", "A", "1", "", "two"), "whole number"),
        (("T" * 201, "A", "1", "", "1"), "200 characters"),
    ],
)
def test_invalid_books_are_refused(library, fields, message):
    with pytest.raises(LibraryError, match=message):
        library.save_book(*fields)
    assert library.list_books() == []


def test_isbn_and_student_number_must_be_unique(library):
    add_book(library, "1")
    other_book = add_book(library, "2")
    add_member(library, "S-1")
    with pytest.raises(LibraryError, match="ISBN"):
        library.save_book("Copy", "A", "1", "", "1")
    with pytest.raises(LibraryError, match="ISBN"):
        library.save_book("Copy", "A", "1", "", "1", book_id=other_book)
    with pytest.raises(LibraryError, match="student number"):
        library.save_member("S-1", "Other", "")


def test_borrow_then_return(library):
    book_id, member_id = add_book(library, copies=2), add_member(library)
    loan = library.borrow(book_id, member_id)
    assert loan.due_on == date.today() + timedelta(days=7)
    assert library.get_book(book_id).available == 1
    assert library.get_member(member_id).borrowed == 1

    library.return_loan(loan.id)
    assert library.get_book(book_id).available == 2
    assert library.list_loans("active") == []
    assert library.list_loans("returned")[0].returned_on == date.today()
    with pytest.raises(LibraryError, match="already returned"):
        library.return_loan(loan.id)


def test_borrowing_rules(library):
    popular = add_book(library, "1", copies=1)
    ana, ben = add_member(library, "S-1", "Ana"), add_member(library, "S-2", "Ben")
    library.borrow(popular, ana)
    with pytest.raises(LibraryError, match="No copies"):
        library.borrow(popular, ben)

    many = add_book(library, "2", copies=5)
    library.borrow(many, ben)
    with pytest.raises(LibraryError, match="already has a copy"):
        library.borrow(many, ben)

    library.borrow(many, ana)
    with pytest.raises(LibraryError, match="limit of 2"):
        library.borrow(add_book(library, "3"), ana)
    with pytest.raises(NotFoundError):
        library.borrow(999, ben)


def test_records_with_loans_are_protected(library):
    book_id, member_id = add_book(library, copies=2), add_member(library)
    second = add_member(library, "S-2", "Ben")
    first_loan = library.borrow(book_id, member_id)
    library.borrow(book_id, second)
    with pytest.raises(LibraryError, match="currently on loan"):
        library.save_book("T", "A", "111", "", "1", book_id=book_id)

    library.return_loan(first_loan.id)
    with pytest.raises(LibraryError, match="borrowing history"):
        library.delete_book(book_id)
    with pytest.raises(LibraryError, match="borrowing history"):
        library.delete_member(member_id)


def test_loan_filters_and_order(library, repos):
    today = date.today()
    members = [add_member(library, f"S-{n}", f"Member {n}") for n in range(4)]
    book_id = add_book(library, copies=9)
    for member_id, due, returned in [
        (members[0], today + timedelta(days=3), None),
        (members[1], today - timedelta(days=1), None),
        (members[2], today, today - timedelta(days=5)),
        (members[3], today, today - timedelta(days=2)),
    ]:
        repos.loans.add(Loan(book_id, member_id, today - timedelta(days=9), due, returned))

    def names(status):
        return [loan.member_name for loan in library.list_loans(status)]

    assert names("all") == ["Member 1", "Member 0", "Member 3", "Member 2"]
    assert names("active") == ["Member 1", "Member 0"]
    assert names("overdue") == ["Member 1"]
    assert names("returned") == ["Member 3", "Member 2"]
    assert library.list_loans("overdue")[0].days_overdue(today) == 1


def test_last_copy_goes_to_only_one_of_many_borrowers(library):
    book_id = add_book(library, copies=1)
    members = [add_member(library, f"S-{n}", f"Member {n}") for n in range(8)]

    def try_to_borrow(member_id):
        try:
            library.borrow(book_id, member_id)
            return True
        except LibraryError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(try_to_borrow, members))
    assert results.count(True) == 1
    assert library.get_book(book_id).available == 0


def test_sample_data_is_added_only_once(library, repos):
    assert add_sample_data(repos, loan_days=7) is True
    assert add_sample_data(repos, loan_days=7) is False
    assert len(library.list_books()) == 6
    assert len(library.list_loans("overdue")) == 1

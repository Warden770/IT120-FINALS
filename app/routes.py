"""Web pages. Each route reads the request, calls the service and shows a page."""

from datetime import date

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from werkzeug.local import LocalProxy

from app.errors import LibraryError, NotFoundError, StorageUnavailableError
from app.service import LibraryService

pages = Blueprint("pages", __name__)
library: LibraryService = LocalProxy(lambda: current_app.extensions["library"])

LOAN_FILTERS = {
    "active": "On loan",
    "overdue": "Overdue",
    "returned": "Returned",
    "all": "All",
}


@pages.get("/")
def dashboard():
    books = library.list_books()
    open_loans = library.list_loans("active")
    today = date.today()
    return render_template(
        "dashboard.html",
        title_count=len(books),
        available_count=sum(book.available for book in books),
        overdue_count=sum(loan.due_on < today for loan in open_loans),
        open_loans=open_loans,
    )


@pages.get("/health")
def health():
    """Used by the Docker health check."""
    try:
        library.check_storage()
    except StorageUnavailableError:
        return {"status": "unavailable", "storage": library.storage_name}, 503
    return {"status": "ok", "storage": library.storage_name}


# Books -------------------------------------------------------------------


@pages.get("/books")
def books():
    search = request.args.get("q", "")
    return render_template("books.html", books=library.list_books(search), search=search)


@pages.route("/books/new", methods=["GET", "POST"])
@pages.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
def book_form(book_id=None):
    values = {} if book_id is None else library.get_book(book_id)
    if request.method == "GET":
        return render_template("book_form.html", values=values, book_id=book_id)

    values = request.form
    try:
        library.save_book(
            values.get("title", ""),
            values.get("author", ""),
            values.get("isbn", ""),
            values.get("category", ""),
            values.get("total_copies", ""),
            book_id=book_id,
        )
    except NotFoundError:
        raise
    except LibraryError as error:
        flash(str(error), "error")
        return render_template("book_form.html", values=values, book_id=book_id), 400
    flash("Book saved.", "success")
    return redirect(url_for("pages.books"))


@pages.post("/books/<int:book_id>/delete")
def delete_book(book_id):
    try:
        book = library.delete_book(book_id)
        flash(f"“{book.title}” was deleted.", "success")
    except LibraryError as error:
        flash(str(error), "error")
    return redirect(url_for("pages.books"))


# Members -----------------------------------------------------------------


@pages.get("/members")
def members():
    search = request.args.get("q", "")
    return render_template("members.html", members=library.list_members(search), search=search)


@pages.route("/members/new", methods=["GET", "POST"])
@pages.route("/members/<int:member_id>/edit", methods=["GET", "POST"])
def member_form(member_id=None):
    values = {} if member_id is None else library.get_member(member_id)
    if request.method == "GET":
        return render_template("member_form.html", values=values, member_id=member_id)

    values = request.form
    try:
        library.save_member(
            values.get("student_no", ""),
            values.get("name", ""),
            values.get("email", ""),
            member_id=member_id,
        )
    except NotFoundError:
        raise
    except LibraryError as error:
        flash(str(error), "error")
        return render_template("member_form.html", values=values, member_id=member_id), 400
    flash("Member saved.", "success")
    return redirect(url_for("pages.members"))


@pages.post("/members/<int:member_id>/delete")
def delete_member(member_id):
    try:
        member = library.delete_member(member_id)
        flash(f"{member.name} was deleted.", "success")
    except LibraryError as error:
        flash(str(error), "error")
    return redirect(url_for("pages.members"))


# Loans -------------------------------------------------------------------


@pages.get("/loans")
def loans():
    status = request.args.get("status", "active")
    if status not in LOAN_FILTERS:
        abort(404)
    return render_template(
        "loans.html", loans=library.list_loans(status), status=status, filters=LOAN_FILTERS
    )


@pages.route("/loans/new", methods=["GET", "POST"])
def loan_form():
    book_id = request.values.get("book_id", type=int)
    member_id = request.values.get("member_id", type=int)
    code = 200
    if request.method == "POST":
        try:
            if book_id is None or member_id is None:
                raise LibraryError("Choose a book and a member.")
            loan = library.borrow(book_id, member_id)
            flash(
                f"{loan.member_name} borrowed “{loan.book_title}”. "
                f"Due {loan.due_on:%b} {loan.due_on.day}, {loan.due_on.year}.",
                "success",
            )
            return redirect(url_for("pages.loans"))
        except LibraryError as error:
            flash(str(error), "error")
            code = 400
    page = render_template(
        "loan_form.html",
        books=library.list_books(),
        members=library.list_members(),
        book_id=book_id,
        member_id=member_id,
        loan_days=library.loan_days,
        max_active_loans=library.max_active_loans,
    )
    return page, code


@pages.post("/loans/<int:loan_id>/return")
def return_loan(loan_id):
    try:
        library.return_loan(loan_id)
        flash("Book returned.", "success")
    except LibraryError as error:
        flash(str(error), "error")
    # Go back to the list the button was on.
    back = request.form.get("back")
    if back == "dashboard":
        return redirect(url_for("pages.dashboard"))
    return redirect(url_for("pages.loans", status=back if back in LOAN_FILTERS else None))

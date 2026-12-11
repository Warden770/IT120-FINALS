-- Runs once, when the PostgreSQL container starts with an empty data volume.

CREATE TABLE books (
    id           SERIAL PRIMARY KEY,
    title        TEXT NOT NULL,
    author       TEXT NOT NULL,
    isbn         TEXT NOT NULL UNIQUE,
    category     TEXT NOT NULL DEFAULT '',
    total_copies INTEGER NOT NULL CHECK (total_copies >= 1)
);

CREATE TABLE members (
    id         SERIAL PRIMARY KEY,
    student_no TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL DEFAULT ''
);

-- Books and members that appear in a loan cannot be deleted (ON DELETE RESTRICT),
-- so the borrowing history always stays complete.
CREATE TABLE loans (
    id          SERIAL PRIMARY KEY,
    book_id     INTEGER NOT NULL REFERENCES books (id) ON DELETE RESTRICT,
    member_id   INTEGER NOT NULL REFERENCES members (id) ON DELETE RESTRICT,
    borrowed_on DATE NOT NULL,
    due_on      DATE NOT NULL,
    returned_on DATE
);

-- A member can hold only one copy of the same book at a time.
CREATE UNIQUE INDEX one_open_loan_per_book_and_member
    ON loans (book_id, member_id) WHERE returned_on IS NULL;
CREATE INDEX loans_member_id ON loans (member_id);

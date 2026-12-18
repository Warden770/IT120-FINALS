# Library Desk

This is library management system that runs in Docker. It allows the staff to keep records of books and manage members, lend books, manage returns, and allows them to view which books they lend to their members.

IT 120 – Integrative Programming and Technologies 2, Final Project

**Built with:** Python 3.13, Flask, PostgreSQL 17, Gunicorn, Docker Compose  
**Design pattern:** Repository  
**Full documentation:** [docs/Library-Desk-Documentation.pdf](docs/Library-Desk-Documentation.pdf)

## Run the system

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with the Compose plugin), and it must be running. Nothing else has to be installed.

1. Open a terminal in this folder and create your settings file, `.env`. This command fills it with random secrets and will not replace a file you already have.

   Windows PowerShell:

   ```powershell
   "SECRET_KEY=$((New-Guid).Guid)$((New-Guid).Guid)", "POSTGRES_PASSWORD=$((New-Guid).Guid)" | Out-File .env -Encoding ascii -NoClobber
   ```

   macOS or Linux:

   ```sh
   test -e .env || printf 'SECRET_KEY=%s\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 24)" > .env
   ```

2. Build the image and start both containers.

   ```powershell
   docker compose up --build -d
   ```

3. Add sample records (optional).

   ```powershell
   docker compose exec web flask seed
   ```

4. Open <http://localhost:8080>.

To stop the system, run `docker compose down`. Your records are kept for next time.

### Optional settings

To change one of these, add a line such as `WEB_PORT=9000` to `.env`, then run `docker compose up -d`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `WEB_PORT` | `8080` | Port to open in the browser |
| `REPOSITORY_BACKEND` | `postgres` | Where records are kept: `postgres` or `memory` |
| `LOAN_DAYS` | `7` | Days until a book is due |
| `MAX_ACTIVE_LOANS` | `3` | Books a member can have at a time |

Keep `.env` private and do not change `POSTGRES_PASSWORD` after the first start, because PostgreSQL saves it when it creates the database.

## What it does

**Main Features**

| Page | What staff can do |
|---|---|
| **Dashboard** | Shows the number of titles, how many copies are available, how many copies are on loan and shows overdue books that are not returned yet by the member, with a list of books that needs to be returned by its borrower. |
| **Books** | Allows the staff to add, edit and delete books, search (based on the title, author, ISBN or category), and shows how many book copies are available. |
| **Members** | Allows the staff to add, edit and delete members, search (base on the member’s name, number or email), and shows how many books they have borrowed out. |
| **Loans** | Shows what books the members borrowed out and allows staff to update its status if the book loaned out is returned. The list is filtered by On loan, Overdue shows overdue books, Returned shows returned books or All for all list. |

Library rules:

- A book can be lent only while a copy is available.
- A member can have up to 3 books at a time, and only one copy of the same book.
- Books are due after 7 days.
- A book or member with a borrowing history cannot be deleted.

## How the containers connect

```mermaid
flowchart LR
    B[Web browser] -- "localhost:8080" --> W
    subgraph Docker Compose network
        W["library-web<br>Flask + Gunicorn<br>port 8000"] -- "db:5432" --> D["library-db<br>PostgreSQL"]
    end
    D --- V[("db_data volume")]
```

- **Port mapping:** port 8080 on the computer leads to port 8000 in the web container.
- **Network:** the web container finds the database by its service name, `db`. The database has no port open to the computer.
- **Volume:** PostgreSQL saves its files in the `db_data` volume, so records survive when the containers are removed.
- **Environment variables:** settings and secrets come from `.env`, which Git and the Docker image both leave out.

## The Repository Pattern

The Repository Pattern puts all data access behind an interface. The library rules ask a repository for records and never know how those records are stored.

```mermaid
classDiagram
    direction LR
    class LibraryService {
        borrow()
        return_loan()
        save_book()
    }
    class BookRepository {
        <<interface>>
        list()
        get()
        lock()
        add()
        update()
        delete()
    }
    class PostgresBookRepository
    class MemoryBookRepository
    LibraryService --> BookRepository : uses
    BookRepository <|.. PostgresBookRepository
    BookRepository <|.. MemoryBookRepository
```

Members and loans follow the same structure.

| Part | File |
| --- | --- |
| Interfaces | [app/repositories/base.py](app/repositories/base.py) |
| PostgreSQL version (the only Python file with SQL) | [app/repositories/postgres.py](app/repositories/postgres.py) |
| In-memory version | [app/repositories/memory.py](app/repositories/memory.py) |
| Choosing a version | [app/repositories/\_\_init\_\_.py](app/repositories/__init__.py) |
| Library rules that use the interfaces | [app/service.py](app/service.py) |

### See it work

Run the same image with the in-memory version. It needs no database:

```powershell
docker run -d --name library-memory -p 8081:8000 -e REPOSITORY_BACKEND=memory library-system
```

Open <http://localhost:8081>. Every feature works the same, but the bottom of the page now says **Records stored in: In-memory**. No code changed. These records disappear when the container restarts.

Remove it when you are done:

```powershell
docker rm -f library-memory
```

## Docker commands

| Purpose | Command |
| --- | --- |
| Build the image | `docker build -t library-system .` |
| List images | `docker images` |
| Create and start all services | `docker compose up --build -d` |
| Show services | `docker compose ps` |
| Show running containers | `docker ps` |
| Show all containers | `docker ps -a` |
| View logs | `docker logs library-web` |
| Inspect a container | `docker inspect library-web` |
| Stop a container | `docker stop library-web` |
| Start a container | `docker start library-web` |
| Remove a stopped container | `docker rm library-web` |
| List volumes | `docker volume ls` |
| Stop and remove all services, keep the records | `docker compose down` |
| **Delete everything, including the records** | `docker compose down -v` |

### Check that records persist

1. Add a book in the browser.
2. Run `docker compose down`. Both containers are removed.
3. Run `docker compose up -d` and open the site again. The book is still there.

### Look inside the database

```powershell
docker exec library-db psql -U library -d library -c "SELECT * FROM books;"
```

## Run the tests

```powershell
docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from tests
```

The library rules are tested on both the in-memory and the PostgreSQL repositories. The tests use a separate temporary database, so your records are safe. Clean up with:

```powershell
docker compose -f compose.test.yaml down
```

## If something goes wrong

| Problem | What to do |
| --- | --- |
| `failed to connect to the docker API` | Start Docker Desktop and wait until it is running. |
| `Create the .env file first` | Do step 1 above. |
| `port is already allocated` | Set another `WEB_PORT` in `.env`, then run `docker compose up -d`. |
| "Database offline" after changing `POSTGRES_PASSWORD` | The old password is saved in the volume. Change it back, or run `docker compose down -v` to start over **without your records**. |

## Project structure

```text
app/
  routes.py          Web pages
  service.py         Library rules
  models.py          Book, Member and Loan
  repositories/      Repository Pattern
  templates/         HTML
  static/            CSS
db/init/             SQL that creates the tables
docs/                PDF documentation, screenshots and command output
tests/               Automated tests
Dockerfile           How the web image is built
compose.yaml         The web and database services
compose.test.yaml    The test setup
```

## Screenshots

The screenshots below show the main pages and common tasks in Library Desk.

### Dashboard

![Library Desk dashboard](docs/images/dashboard.png)

### Books and members

| Books | Members |
| --- | --- |
| ![Books page](docs/images/books.png) | ![Members page](docs/images/members.png) |

### Loans

| Loan list | Lend a book |
| --- | --- |
| ![Loans page](docs/images/loans.png) | ![Lend a book form](docs/images/add%20new%20loan.png) |

### Add records

| Add a book | Add a member |
| --- | --- |
| ![Add book form](docs/images/add%20books.png) | ![Add member form](docs/images/add%20member.png) |

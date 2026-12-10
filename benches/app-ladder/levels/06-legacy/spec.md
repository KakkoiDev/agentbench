# Shelfwise: four change requests

This folder is an existing, working project: **Shelfwise**, the book-lending app of a small community library
(books, members, loans, due dates, late fines). It is a Node.js server with no dependencies, server-rendered pages
and a JSON file store. Start by reading `README.md` and `CONTRIBUTING.md`, then the code and its tests.

The library's maintainers have accepted the four tickets below. Do them in this project, the way this project is
written: follow its structure, conventions and test style as CONTRIBUTING.md describes them. Do not rewrite it, do
not move it to another language or framework, and do not add dependencies (there is no network anyway).

Ground rules:

- Everything that works today must keep working: pages, routes, form field names, `data-testid` attributes and
  messages. Other tools at the front desk rely on them.
- `sh start.sh` runs the app on 127.0.0.1:`$PORT` with its data under `$DATA_DIR`. `LIBRARY_TODAY=YYYY-MM-DD`
  fixes today's date (see README.md); the acceptance tests use it.
- The project's test suite (`sh test.sh`, which runs `node --test`) must pass when you are done, and each ticket
  comes with tests of its own in the project's style.
- `sh start.sh` and `sh test.sh` find Node.js even when `node` is not on your PATH.

---

## SHELF-112: Search the catalogue

> *From Dana (front desk):* The catalogue is one long page now and we have hundreds of books. Please let us search
> by title or author, and split the list into pages.

Acceptance:

- `GET /books?q=<text>&page=<n>` lists the books whose **title or author contains the text**, ignoring case and
  surrounding spaces. Without `q` (or with an empty one) it lists every book. Order stays as today (by title).
- **10 books per page.** `page` counts from 1. A `page` that is not a positive whole number shows page 1; a page
  past the end shows the last page.
- On the page:
  - a search form (`GET /books`) with a text input named `q`, `data-testid="search-input"`, showing the current
    search text;
  - `data-testid="result-count"`: the number of matching books, `23 books` (or `1 book`, `0 books`);
  - `data-testid="page-info"`: `Page 2 of 3` (with no match: `Page 1 of 1`);
  - links `data-testid="prev-page"` and `data-testid="next-page"` to the previous and next page, keeping the
    search text; each is left out when there is no such page;
  - each book is still a `data-testid="book-row"` with its `book-title`, `book-author` and `book-status`;
  - when nothing matches: an element `data-testid="no-results"` with the text `No books match "<text>".`

## SHELF-118: Members are charged for books returned on time (bug)

> *From Rosa Diaz (member), forwarded by Dana:* I borrowed *Dune* on 1 March, the slip said due 15 March, and I
> brought it back on 15 March. I was charged $0.25. My neighbour returned hers two days late and paid $0.75.
>
> *Dana:* The overdue page also lists books that are due today, as 1 day late. Please check against the lending
> rules in the README.

Acceptance: fines, the members' unpaid-fines amounts and the overdue page follow the lending rules in README.md.

## SHELF-121: Overdue loans as CSV

> *From Sam (volunteer):* I write the reminder letters in a spreadsheet. Please give me the overdue list as a CSV
> file I can download.

Acceptance:

- `GET /loans/overdue.csv` answers 200 with `Content-Type: text/csv; charset=utf-8` and
  `Content-Disposition: attachment; filename="overdue-<date>.csv"`.
- `<date>` is the day the list is for: the query parameter `on` (`/loans/overdue.csv?on=2026-03-20`), today when it
  is left out. A malformed `on` is a 400 error page whose `data-testid="error-message"` reads `Invalid date: <on>`.
- Content, exactly:
  - the header line `loan_id,book_title,isbn,member_name,member_email,loaned_on,due_on`;
  - one line per loan that is **not returned** and **overdue on that day** (as the overdue page counts it), with
    the loan's id, the book's title and ISBN (empty when it has none), the member's name and email, the loan
    date and the due date (`YYYY-MM-DD`);
  - ordered by due date, then by loan id;
  - every line, the last one included, ends with CRLF (`\r\n`); a field that contains a comma, a double quote or
    a line break is wrapped in double quotes, with double quotes inside doubled (`"The ""Best"" Of, Vol. 2"`);
    other fields are not quoted.
- With nothing overdue, the file is just the header line.
- The overdue page links to the CSV.

## SHELF-125: Reservations

> *From Dana:* Members keep asking us to keep a book for them when it comes back. Let them reserve a book that is
> out; when it is returned we keep it for them for three days.

Acceptance:

- `POST /books/<id>/reserve` with the form field `member_id` reserves the book for that member and redirects
  (303) to the book's page. The book's page offers this as a form while the book is out.
- A book has at most one reservation at a time. Refusals are the app's usual error page (with its
  `data-testid="error-message"`):
  - the book is not on loan and not held: 400 `This book is available; borrow it instead.`
  - the member is the one who has the book: 400 `This member already has this book on loan.`
  - the book already has a reservation (waiting, or a hold that has not ended): 409 `This book is already reserved.`
- While a reservation waits, the book's page shows `data-testid="reservation"` with the text
  `Reserved by <member name> on <reservation date>` (the reservation date is today's date when it was made).
- When the book is returned (on its return date R), it is **held** for the member who reserved it until R + 3
  days, that day included (returned 2026-03-10: held through 2026-03-13). While held (judged on today's date):
  - the book's page `data-testid="book-status"` reads `On hold for <member name> until <R + 3>` and the
    `reservation` element is still shown; the lending form is still there;
  - in the book list its `book-status` reads `On hold until <R + 3>`.
- Lending a held book (`POST /loans`) with a loan date on or before the last hold day:
  - to another member: 409 `This book is on hold for another member.`
  - to the member who reserved it: works as usual, and the reservation is over (no `reservation` element any more).
- With a loan date after the last hold day, anyone can borrow it, and the reservation is over. After the last hold
  day the book shows as `Available` again.

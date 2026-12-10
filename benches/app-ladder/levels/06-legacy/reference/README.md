# Shelfwise

Book lending for the Riverside community library: the catalogue, members,
loans, due dates and late fines. One small Node.js server, no dependencies,
server-rendered pages, data in one JSON file.

## Running

    sh start.sh                     # http://127.0.0.1:$PORT (default 3000), data in $DATA_DIR (default ./data)
    PORT=8080 DATA_DIR=/tmp/shelf sh start.sh
    LIBRARY_TODAY=2026-03-20 sh start.sh   # pretend today is another day (demos, tests)
    DATA_DIR=./data node scripts/seed.js   # a few sample books and members

    sh test.sh                      # the test suite (node --test); `npm test` does the same

Node.js 20 or newer. There is no build step and nothing to install.

## Lending rules

- A book is lent for **14 days**: a loan made on 2026-03-01 is due on 2026-03-15.
- A book is due by the end of its due date. Returning it on the due date is on
  time; it is **overdue from the day after** the due date.
- The late fine is **$0.25 for each day** after the due date, at most
  **$10.00** per loan. A book returned on 2026-03-17 that was due on
  2026-03-15 is 2 days late: $0.50.
- A member can have at most **5 books** out.
- A member with **$5.00 or more** of unpaid fines cannot borrow until they pay.
- A loan can be **renewed once**, for another 14 days from its due date, as
  long as it is not overdue.
- A member can **reserve** a book that is out (one reservation per book).
  When the book comes back it is **held for them for 3 days** after the
  return date (returned 2026-03-10: held until 2026-03-13); meanwhile nobody
  else can borrow it. After the hold anyone can.
- The librarian can enter the loan date and the return date (for books
  dropped in the box over the weekend); they default to today.

## Pages

| Path | What |
| --- | --- |
| `/` | today's numbers |
| `/books?q=&page=` | the catalogue: search by title or author, 10 books a page |
| `/books/new`, `/books/:id`, `/books/:id/edit` | adding and editing a book, a book with its status, reservation, lending form and history |
| `/members`, `/members/new`, `/members/:id` | members, joining, a member's loans and fines |
| `/loans` | every book that is out |
| `/loans/overdue` | what is overdue today, with the fine so far |
| `/loans/overdue.csv?on=` | the same as CSV (for the reminder letters), as of `on` (default today) |

Forms post to `/books`, `/books/:id/edit`, `/books/:id/reserve` (`member_id`), `/members`, `/members/:id/pay`,
`/loans` (lend: `book_id`, `member_id`, `loaned_on`), `/loans/:id/return`
(`returned_on`) and `/loans/:id/renew`.

## Layout

See CONTRIBUTING.md.

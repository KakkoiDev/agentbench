# Build a todo list web app

Build a small server-side web app for a single user's todo list. Work in the current folder (the project root); a README
stub is there. Any language or stack is fine as long as it runs with what is installed (see "What you have" below).

## Product

- One page lists the todos, oldest first (the order they were added), with a form to add a new one.
- Adding: the text is trimmed (leading and trailing whitespace removed). If nothing is left, nothing is added. Text is
  shown exactly as typed (after trimming), as plain text: `<b>hi</b>` shows those characters, it is not HTML.
  After adding from the page, the input is empty again.
- Each todo can be marked done, marked not done again (the same toggle), deleted, and have its text edited.
  Editing follows the same trimming rule; editing to an empty text leaves the todo unchanged.
- Filters: All (every todo), Active (not done), Done. Filters only change what is listed.
- A counter shows how many todos are not done, whatever the filter: `0 items left`, `1 item left`, `2 items left`, ...
- Everything (todos, their done state, their order) is saved under `$DATA_DIR` and survives a restart of the app.

## Contract (hidden tests rely on exactly this)

Running:

- `start.sh` at the project root starts the app in the foreground, listening on `127.0.0.1:$PORT` (env `PORT`).
- All saved state lives under the folder in env `DATA_DIR` (it exists, and may be empty at first start). Nothing else
  is written outside it.

Routes (form posts are `application/x-www-form-urlencoded`). After a POST, answer with a redirect (303) to `/` or with
any 2xx page; the tests read the state back with `GET /`. A POST for a todo id that does not exist answers `404`.

| Method and path            | Fields | Does                                         |
|----------------------------|--------|----------------------------------------------|
| `GET /`                    |        | the page; optional query `filter=all|active|done` (missing or anything else: all) |
| `POST /todos`              | `text` | add a todo                                   |
| `POST /todos/{id}/toggle`  |        | done -> not done, not done -> done           |
| `POST /todos/{id}/delete`  |        | delete it                                    |
| `POST /todos/{id}/edit`    | `text` | change its text                              |

`{id}` is a todo's id: any string of letters, digits, `-` or `_`, stable for the todo's lifetime (also across restarts).

Elements on `GET /` the tests read or click, by `data-testid` attribute:

| data-testid       | Element                                                                                   |
|-------------------|-------------------------------------------------------------------------------------------|
| `new-todo-form`   | the add form (posts to `/todos`)                                                          |
| `new-todo-input`  | its text input, `name="text"`                                                             |
| `add-button`      | its submit button                                                                         |
| `todo-item`       | one per listed todo, in order, with attributes `data-id="{id}"` and `data-done="true"` or `data-done="false"` |
| `todo-text`       | inside each `todo-item`: an element whose whole text is the todo's text                   |
| `toggle-button`   | inside each `todo-item`: a button that toggles it (posts to `/todos/{id}/toggle`)         |
| `delete-button`   | inside each `todo-item`: a button that deletes it (posts to `/todos/{id}/delete`)         |
| `edit-input`      | inside each `todo-item`: a text input `name="text"` (prefilled with the text) in a form posting to `/todos/{id}/edit` |
| `save-button`     | inside each `todo-item`: that edit form's submit button                                  |
| `filter-all`, `filter-active`, `filter-done` | links to `/?filter=all`, `/?filter=active`, `/?filter=done`  |
| `items-left`      | the counter; its whole text is exactly `N item left` (N = 1) or `N items left`           |

Only listed todos have a `todo-item` element (a filtered-out todo has none). The page must work in a normal browser by
clicking and typing (plain HTML forms with full page loads are fine; so is htmx or JavaScript, as long as the elements
above end up on the page).

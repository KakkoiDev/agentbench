# Bookmarks JSON API

Build a JSON REST API service (no user interface) where people keep bookmarks: create, read, update and delete
bookmarks, tag and search them, page through them, with user accounts and bearer tokens, safe concurrent updates,
bulk import and a write rate limit.

You may write it in any language. The work is graded by hidden tests that call the API over HTTP exactly as the
CONTRACT below says: routes, status codes, JSON shapes and headers are all checked.

Build it in milestone order; each milestone is graded on its own.

- **m1** bookmark CRUD with validation and the error body
- **m2** tags, tag filter, search, cursor pagination
- **m3** users and bearer tokens; everyone sees only their own bookmarks
- **m4** ETag / If-Match and bulk import
- **m5** per-token write rate limit

The tests of m1, m2 and m4 first try to create a user and a token (m3) and, when that works, send the token with
every request; when `POST /users` is not there yet they go on without a token. So those milestones are graded the
same before and after you add m3. The m5 tests need m3 (the limit is per token).

## CONTRACT

### Running

- `start.sh` at the project root starts the service in the foreground, listening on `127.0.0.1` at the port in the
  environment variable `PORT`. The tests run `sh start.sh` from the project root.
- Keep all state (users, tokens, bookmarks) in files under the folder in `DATA_DIR` (it exists). Everything must
  survive a restart of the service. The rate-limit counters (m5) may be kept in memory.
- Request and response bodies are JSON (`Content-Type: application/json`), except `204` responses, which have no body.

### Errors

Every error response (4xx) has this body:

```json
{"error": {"code": "validation_error", "message": "free text for humans", "fields": {"url": "free text"}}}
```

- `code` is one of the codes below; `message` is any non-empty text.
- `fields` is present on `validation_error` only: one entry per invalid input field (the key is the field name, the
  value free text). For bulk import the per-item errors are in `items` instead (see m4).

| status | code                  | when                                                     |
|--------|-----------------------|----------------------------------------------------------|
| 400    | `bad_request`         | the body is not valid JSON                               |
| 401    | `unauthorized`        | missing, unknown or revoked token; wrong login (m3)      |
| 404    | `not_found`           | no such bookmark (or not yours, m3)                      |
| 409    | `conflict`            | username already taken (m3)                              |
| 412    | `precondition_failed` | `If-Match` does not match the current ETag (m4)          |
| 422    | `validation_error`    | the body or a query parameter breaks a rule below        |
| 429    | `rate_limited`        | too many writes (m5)                                     |

When several errors apply, the first in this order wins: 401, 429, 404, 412, 400, 422.

### m1: bookmarks

A bookmark is returned as:

```json
{"id": 12, "url": "https://example.com/a", "title": "Example", "tags": [],
 "created_at": "2026-12-07T10:00:00Z", "updated_at": "2026-12-07T10:00:00Z"}
```

- `id`: an integer, assigned 1, 2, 3, ... in creation order across the whole service; never reused.
- `created_at`, `updated_at`: ISO 8601 UTC timestamps (the exact format is yours).
- Input rules (the body of POST and PUT must be a JSON object; any other JSON value is a `validation_error` with
  `fields.body`):
  - `url` (required): a string of at most 2048 characters that starts with `http://` or `https://`, has a non-empty
    host right after that, and contains no whitespace. Otherwise `fields.url`.
  - `title` (optional): a string of at most 200 characters; surrounding spaces are trimmed. Missing, `null` or empty
    (after trimming) means the title is the url. Not a string, or longer than 200: `fields.title`.
  - `tags` (optional): see m2.
  - Other fields in the body are ignored. Every invalid field is reported at once (a body with a bad url and a bad
    title has both in `fields`).

| route                    | success                                         | errors        |
|--------------------------|-------------------------------------------------|---------------|
| `POST /bookmarks`        | `201`, the new bookmark                         | 400, 422      |
| `GET /bookmarks/{id}`    | `200`, the bookmark                             | 404           |
| `PUT /bookmarks/{id}`    | `200`, the bookmark after the change            | 400, 404, 422 |
| `DELETE /bookmarks/{id}` | `204`, no body                                  | 404           |
| `GET /bookmarks`         | `200`, `{"items": [...], "next_cursor": null}`  | 422 (m2)      |

- `PUT` replaces `url`, `title` and `tags` with the body (same rules as POST: a missing title becomes the url, missing
  tags become `[]`) and updates `updated_at`; `id` and `created_at` stay.
- An `{id}` that is not an integer or does not exist is `404 not_found`. A deleted bookmark is gone (`404`).
- `GET /bookmarks` lists bookmarks **newest first** (highest id first). Pagination is m2; until then return all of them
  with `"next_cursor": null`.

### m2: tags, filter, search, pagination

- `tags` (optional, in POST, PUT and import): a list of strings. Each tag is trimmed and lowercased and must then
  match `^[a-z0-9][a-z0-9-]{0,29}$`. At most 10 tags (after dropping duplicates). Duplicates (after lowercasing) are
  dropped. Stored and returned sorted A-Z. Not a list, a bad tag, or more than 10 tags: `fields.tags`.
- `GET /bookmarks` query parameters, all optional and combinable (all conditions must hold):
  - `tag=x`: only bookmarks that have tag `x` (case-insensitive). Repeatable: `?tag=a&tag=b` means both tags.
  - `q=text`: only bookmarks whose title or url contains `text`, case-insensitive (a plain substring, not a pattern).
  - `limit=N`: page size, an integer 1-100, default 20. Anything else: `422` with `fields.limit`.
  - `cursor=C`: continue after the page that returned `"next_cursor": "C"`. The cursor is an opaque string of your
    design; a cursor your service could not have produced: `422` with `fields.cursor`.
- Ordering stays newest first. `next_cursor` is `null` when there is nothing more to return, otherwise a string.
- Pages are stable: following the cursors from the first page returns every matching bookmark exactly once, also when
  bookmarks are created or deleted between page requests (bookmarks created meanwhile do not show up on later pages,
  deleted ones are left out, nothing else is skipped or repeated).

### m3: users and tokens

| route                    | body                                     | success                                  | errors        |
|--------------------------|------------------------------------------|------------------------------------------|---------------|
| `POST /users`            | `{"username": "...", "password": "..."}` | `201`, `{"id": 1, "username": "ann"}`    | 400, 409, 422 |
| `POST /tokens`           | `{"username": "...", "password": "..."}` | `201`, `{"token": "<string>"}`           | 400, 401, 422 |
| `DELETE /tokens/current` | none, sent with the token to revoke      | `204`: that token no longer works        | 401           |

- `username`: a string matching `^[a-z0-9_]{3,30}$` (else `fields.username`); `password`: a string of at least 8
  characters (else `fields.password`). A taken username: `409 conflict`. Never return the password or store it in
  clear text.
- `POST /tokens` with an unknown username or a wrong password: `401 unauthorized`. Each call returns a new token; a
  user may hold several valid tokens at once.
- Every `/bookmarks...` route and `POST /import` require the header `Authorization: Bearer <token>`.
- The token is checked first: no header, a malformed header, an unknown or a revoked token gives `401 unauthorized` on
  all those routes, whatever the id or the body (also for a bookmark that does not exist, also with an invalid body).
- With a valid token, a user sees and changes only their own bookmarks: another user's bookmark is `404 not_found` for
  GET, PUT and DELETE (never 403), and lists, filters, search and pagination include only the user's own bookmarks.
  Ids stay global (user B's first bookmark may have id 7).
- Users and tokens survive a restart (tokens until revoked).

### m4: ETag, If-Match, bulk import

- `GET /bookmarks/{id}`, `POST /bookmarks` and `PUT /bookmarks/{id}` send an `ETag` header: a strong entity tag, a
  quoted string such as `"7-3"`. It stays the same while the bookmark is unchanged and changes on every successful PUT.
- `PUT` and `DELETE` on `/bookmarks/{id}` accept an optional `If-Match` header holding an ETag. When it is present and
  is not exactly the bookmark's current ETag: `412 precondition_failed` and nothing changes. Without `If-Match` the
  request is unconditional.
- `POST /import`: the body is a JSON array of 1 to 500 bookmark inputs (the same objects as for POST /bookmarks).
  - Every item is validated first. If any item is invalid: `422` with
    `{"error": {"code": "validation_error", "message": "...", "items": [{"index": 1, "fields": {"url": "..."}}]}}`:
    one entry per invalid item, ascending by `index` (its 0-based position in the array), each with its `fields` as
    for POST /bookmarks; **nothing** is imported.
  - A body that is not an array, an empty array, or more than 500 items: `422 validation_error` with `fields.body`.
  - All valid: all are created in array order (ids ascending in that order); `201` with
    `{"imported": <count>, "items": [<the created bookmarks, in array order>]}`.

### m5: write rate limit

- Writes are the `POST`, `PUT` and `DELETE` requests on `/bookmarks...` and `POST /import`. Reads (`GET`), `/users`
  and `/tokens` are never limited.
- Each token may make at most `RATE_LIMIT_WRITES` writes in any `RATE_LIMIT_WINDOW` seconds, as a sliding window: a
  write is allowed when fewer than `RATE_LIMIT_WRITES` writes of that token were allowed during the last
  `RATE_LIMIT_WINDOW` seconds. Both are environment variables (integers) read at start; the defaults are `60` writes
  per `60` seconds. The tests start the service with small values (such as 5 writes per 2 seconds).
- Every allowed write counts, whether it then succeeds or fails (a `404` or `422` write counts); a write refused with
  `429` does not count.
- Over the limit: `429 rate_limited`, nothing changes, and a `Retry-After` header with a whole number of seconds, at
  least 1: how long until a write is allowed again, rounded up.
- Limits are per token: another token, even of the same user, has its own budget.

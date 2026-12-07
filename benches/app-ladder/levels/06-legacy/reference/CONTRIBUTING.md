# Contributing to Shelfwise

Shelfwise is deliberately small and has **no dependencies**. Please keep it
that way: Node.js built-ins only (`http`, `fs`, `path`, `url`, `crypto`,
`node:test`). Do not add packages to package.json, a framework, a bundler or a
database. If you think we need one, open an issue first.

## How the code is laid out

```
server.js                 starts the server (PORT, HOST, DATA_DIR)
src/app.js                wiring (store -> repositories -> services -> controllers) and the request handler
src/routes.js             EVERY route, in one place
src/lib/                  the small framework: router, http helpers, html template, JSON store, errors, dates, clock, money, validate
src/repositories/         data access, one per collection: <thing>Repository.js
src/services/             the library's rules: <thing>Service.js
src/controllers/          HTTP in and out: <thing>Controller.js
src/views/                HTML: <thing>Views.js, all pages wrapped in layout()
public/                   static files (style.css), served at /static/
test/                     node:test tests, <module>.test.js, helpers in test/helpers.js
```

A request goes **router -> controller -> service -> repository -> store**, and
nothing skips a layer: controllers never touch repositories, services never
build HTML, views never fetch data.

## Conventions

**Modules.** CommonJS (`require` / `module.exports`), `'use strict'` at the
top. Every layer is built by a factory that takes its dependencies as one
object and returns plain functions: `createLoanService({ loanRepository, clock, ... })`.
No classes except errors, no singletons; src/app.js does the wiring.

**Async.** `async`/`await` everywhere, no callbacks and no `.then` chains in
app code. Repositories and services are async even when they need not be.

**Routes.** Add routes in `src/routes.js` only, with `router.get` /
`router.post`. Specific paths before `:param` paths. URLs are lower-case
nouns: `/books/:id/edit`, `/loans/:id/return`.

**Controllers** get a `ctx` (`params`, `query`, `form`) and *return* a result
from `src/lib/http.js`: `page(html, status)`, `redirect(location)` (303, after
every successful POST) or `text(body, contentType, status, headers)`. They
never write to the response and never catch errors.

**Errors.** Services throw `ValidationError` (400: bad input),
`NotFoundError` (404) or `ConflictError` (409: the rules do not allow it) from
`src/lib/errors.js`. The message is shown to the librarian as is: a full
sentence ending with a period, e.g. `This book is already on loan.` The error
page is rendered by src/app.js; do not render errors yourself.

**Views.** Build HTML with the `html` tagged template from
`src/lib/template.js` (it escapes for you; never concatenate strings of HTML).
Wrap every page in `layout({ title, active, body })`. Elements that tests or
the front desk scripts read carry a `data-testid`; keep existing ones stable.

**Data.** Records are plain objects with camelCase fields; dates are
`'YYYY-MM-DD'` strings named `...On` (`loanedOn`, `dueOn`); money is integer
cents named `...Cents` and formatted only in views with `formatCents`. Form
fields are snake_case (`book_id`, `returned_on`).

**Dates and time.** Never call `new Date()` in services: ask the `clock`
(`clock.today()`), so tests and `LIBRARY_TODAY` can fix the date. Date
arithmetic goes through `src/lib/dates.js`.

**Naming.** Files are camelCase and named after what they hold
(`loanService.js`); functions are verbs (`checkout`, `returnBook`,
`listOverdue`); booleans read as questions (`isOverdue`).

## Tests

Every change comes with tests, in the same style as the existing ones:

- `node:test` and `node:assert/strict`, one top-level `test('...')` per
  behaviour, named as a sentence about the behaviour.
- Service tests use `makeServices(today)` from test/helpers.js (a fresh store
  in a temp folder and a fixed clock); HTTP tests use `startApp(today)`.
- One file per module: `test/<module>.test.js`. Add to the existing file when
  the module exists.

Run `sh test.sh` (or `npm test`) before you send a change; it must pass.

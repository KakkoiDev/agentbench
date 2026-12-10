# Level 5: Kettle & Bean, an online shop

Build a small but complete e-commerce website for a coffee and tea shop: a catalog, a shopping cart, checkout with tax and
shipping, customer accounts, an admin back office and discount codes. It is a long task: work in steps, keep the app
running, and test what you build as you go (the milestones below are a good order).

The project folder already holds `products.json` (the seed catalog: 4 categories, 20 products) and a README stub.

Hidden tests grade the result over HTTP (plain form posts with a cookie jar, no JavaScript) and, for the main path, in a
headless browser. They rely only on the CONTRACT below, so follow it exactly: routes, form field names, `data-testid`
names, status codes, the money format and the messages. Anything the contract leaves open (look, layout, stack, storage)
is yours to choose.

## CONTRACT

### Running

- `start.sh` at the project root starts the app in the foreground, listening on `127.0.0.1:$PORT` (env `PORT`).
- Every piece of state (products, carts, accounts, sessions, orders, discount codes) lives under the folder in env
  `DATA_DIR` (it exists, maybe empty). Nothing is written anywhere else. State survives a restart of the app.
- On start, if the store under `DATA_DIR` has no catalog yet, load categories and products from `products.json` at the
  project root. Never reload it once the store exists (admin edits must survive restarts).
- On every start, make sure an admin account exists with email env `ADMIN_EMAIL` (default `admin@shop.test`) and
  password env `ADMIN_PASSWORD` (default `admin-pass-123`); if that account exists, its password becomes the env one.
- Passwords are stored only as salted hashes (for example `hashlib.scrypt` or `hashlib.pbkdf2_hmac`), never in plain text.
- No CSRF tokens or other hidden fields are required on forms: the tests post only the fields named here.
- Forms are posted as `application/x-www-form-urlencoded`.

### Conventions

- **Money** is integer cents everywhere in the code. It is shown as `$` + dollars with a comma every three digits + `.` +
  two digits: `599` -> `$5.99`, `0` -> `$0.00`, `119800` -> `$1,198.00`. Every money `data-testid` below holds just that
  text (whitespace around it is fine).
- **Success of a form post** is a `303` redirect (to the page named). **Validation errors** answer `400` with the form page
  re-rendered: each failing field shows its message in an element `data-testid="error-<field>"` (for example
  `error-email`); fields without errors have no such element; entered values stay in the inputs (passwords excepted).
  Errors that are not about one field are shown in an element `data-testid="error"`. Error elements exist only when
  there is an error (no empty placeholders).
- Unknown product, order or page: `404`. A logged-in non-admin or a guest on an admin page or admin form: `403`.
- An element the tests read is found by its `data-testid`; when a list item carries an attribute (`data-slug`,
  `data-number`, `data-code`), the attribute is on the same element as the `data-testid`.
- Text the tests compare is compared after trimming and collapsing whitespace. Messages must match exactly.

### Every page (layout)

- A header with a link to the cart, `data-testid="cart-link"`, containing `data-testid="cart-count"`: the total quantity
  of items in the current cart (`0` when empty).
- When logged in: `data-testid="account-email"` with the account's email, and a logout form (POST `/logout`). When a
  guest: a link to `/login`, `data-testid="login-link"`. Admins also get a link to `/admin/products`.

### Catalog (milestone 1)

- `GET /`: every product (out-of-stock ones too), sorted by name (case-insensitive, A to Z). Each product is an element
  `data-testid="product"` with `data-slug="<slug>"`, containing a link to its page `/product/<slug>`, its name in
  `data-testid="product-name"` and its price in `data-testid="product-price"`.
- Category filter `GET /?category=<category slug>`: only that category's products. Category links (one per category,
  `data-testid="category-link"`, linking to `/?category=<slug>`) are on the home page.
- Search `GET /?q=<text>`: products whose name or description contains the text, case-insensitive (surrounding spaces
  ignored). `q` and `category` combine. A search form on the home page: `<input name="q" data-testid="search">`
  submitting with GET to `/`.
- When no product matches: no `product` elements and an element `data-testid="no-results"`.
- `GET /product/<slug>`: `data-testid="product-name"`, `data-testid="product-price"`, `data-testid="product-description"`
  and `data-testid="product-stock"` with exactly `Out of stock` (stock 0), `Only N left` (stock 1 to 5, for example
  `Only 3 left`) or `In stock` (more than 5). An add-to-cart form: POST `/cart/add` with a hidden `slug`, an input
  `quantity` (default 1) and a submit button `data-testid="add-to-cart"` (disabled when out of stock).
- Unknown slug (or a deleted product): `404`.

### Cart (milestone 2)

- Each visitor has their own cart, kept with a cookie (a guest's cart belongs to the browser session; a logged-in
  user's cart belongs to the account, see accounts). Cart lines always use the product's current price.
- `POST /cart/add` with `slug`, `quantity` (optional, default 1): adds to the cart (adding a product already in the cart
  raises its quantity) and redirects to `/cart`. Unknown slug: `404`. Quantity not a whole number or below 1: `400` with
  `error` `Quantity must be a whole number, 1 or more`. If the cart quantity would exceed the product's stock: `400`
  with `error` `Only N left in stock` (N = current stock; for stock 0 that is `Only 0 left in stock`) and the cart is
  unchanged.
- `POST /cart/update` with `slug`, `quantity`: sets the quantity; `0` removes the line. Same quantity and stock errors
  (`400`, cart unchanged); redirects to `/cart`.
- `POST /cart/remove` with `slug`: removes the line; redirects to `/cart`.
- `GET /cart`: one element per line, `data-testid="cart-item"` with `data-slug`, in the order the products were first
  added, containing `data-testid="item-name"`, `data-testid="item-price"` (unit price), `data-testid="item-quantity"`
  (an element whose text is the quantity, or the quantity `<input>` itself: its `value` counts), and
  `data-testid="item-total"` (unit price x quantity). Below: `data-testid="cart-subtotal"` (sum of line totals).
  Each line has an update form (POST `/cart/update`, hidden `slug`, input `quantity`, button `data-testid="update-item"`)
  and a remove form (POST `/cart/remove`, hidden `slug`, button `data-testid="remove-item"`). A link or button to
  `/checkout`: `data-testid="checkout-link"`. An empty cart shows `data-testid="cart-empty"` and no `cart-item`.
- Lines whose product was deleted by the admin disappear from carts.

### Checkout (milestone 3)

Pricing, in this order, all in integer cents:

1. `subtotal` = sum of unit price x quantity.
2. `discount` = the applied discount code's amount (milestone 6), else 0.
3. `shipping` = 0 when `subtotal - discount` >= 5000 ($50.00), else 500.
4. `tax` = 10% of `subtotal - discount`, rounded half up to the cent (`1445` -> `145`, `1444` -> `144`). Shipping is not
   taxed.
5. `total` = `subtotal - discount + shipping + tax`.

- `GET /checkout`: with an empty cart, a `303` redirect to `/cart`. Otherwise a summary, `data-testid` `summary-subtotal`,
  `summary-discount`, `summary-shipping`, `summary-tax`, `summary-total`, and a form POST `/checkout` with inputs
  `name`, `email`, `address` (a textarea is fine) and a submit button `data-testid="place-order"`. When logged in, `email`
  starts filled with the account's email.
- `POST /checkout` with `name`, `email`, `address` (values are trimmed). Validation (`400`, the checkout page with its
  summary):
  - `name` empty: `error-name` `Name is required`
  - `email` not like `something@something.something` (no spaces, exactly one `@`, a dot after it): `error-email`
    `Enter a valid email address`
  - `address` empty: `error-address` `Address is required`
- Empty cart on `POST /checkout`: `303` to `/cart`, no order.
- Stock is checked when the order is placed: if any line's quantity is more than the product's stock now (someone else
  bought it meanwhile), answer `409` with the cart page or the checkout page showing `error`
  `<product name>: only N left in stock` (N = stock now; the first such line in cart order). Nothing changes: no order,
  stock and cart as they were.
- On success: the order is created with status `paid`, each product's stock goes down by its quantity, the cart is
  emptied (and its discount code cleared), and the response is a `303` redirect to `/orders/<number>`.
- Order numbers are `SO-` and 5 digits, the first order of a store being `SO-10001`, then `SO-10002`, ...
- An order keeps its own copy of each line (product slug, name, unit price, quantity) and of its amounts: later product
  edits or deletions do not change it.
- `GET /orders/<number>`: the confirmation and order page: `data-testid` `order-number`, `order-status` (`paid`,
  `shipped` or `cancelled`), `order-subtotal`, `order-discount`, `order-shipping`, `order-tax`, `order-total`, and one
  `data-testid="order-item"` with `data-slug` per line containing `item-name`, `item-quantity`, `item-price`,
  `item-total`. Who may see it: the account that placed it, or (for a guest order) the browser session that placed it,
  and admins. Anybody else: `404`.

### Accounts (milestone 4)

- `GET /signup`, `POST /signup` with `email`, `password`. Email compared case-insensitively and stored lowercased.
  Errors (`400`): `error-email` `Enter a valid email address` (same rule as checkout) or
  `An account with this email already exists`; `error-password` `Password must be at least 8 characters`.
  Success: the new account is logged in, `303` to `/`.
- `GET /login`, `POST /login` with `email`, `password`. Wrong email or password: `400`, `error`
  `Invalid email or password`. Success: `303` to `/`.
- `POST /logout`: `303` to `/`; the browser is a guest again, with a new empty cart.
- Logging in carries the guest cart into the account's cart: each guest line is added to the account's cart (same
  product: quantities add up, capped at the product's stock). The account's cart is kept with the account: logging in
  from another browser shows it.
- Orders placed while logged in belong to the account. `GET /orders`: for a guest, a `303` redirect to `/login`;
  otherwise the account's own orders only, newest first, each `data-testid="order-row"` with `data-number="<number>"`,
  containing a link to `/orders/<number>`, `data-testid="order-status"` and `data-testid="order-total"`. With no orders:
  `data-testid="no-orders"`.

### Admin (milestone 5)

All `/admin` pages and forms need an admin session (the seeded admin logs in through `/login`); others get `403`.

- `GET /admin/products`: every product, `data-testid="admin-product"` with `data-slug`, containing
  `data-testid="admin-stock"` (the stock number). A create form on this page or on `GET /admin/products/new`.
- `POST /admin/products` creates a product from `slug`, `name`, `category`, `price`, `stock`, `description`;
  success: `303` to `/admin/products`. Validation (`400`, the form re-rendered):
  - `slug`: lowercase letters and digits in groups joined by single dashes (`^[a-z0-9]+(-[a-z0-9]+)*$`), else
    `error-slug` `Slug must be lowercase letters, digits and dashes`; already used by a product (deleted ones included):
    `error-slug` `Slug is already taken`
  - `name` empty: `error-name` `Name is required`
  - `category` not one of the category slugs: `error-category` `Choose a category`
  - `price` in dollars, digits with an optional `.` and 1 or 2 digits (`12`, `12.5`, `12.50`), and more than 0, else
    `error-price` `Price must be a positive amount like 12.50`
  - `stock` a whole number, 0 or more, else `error-stock` `Stock must be a whole number, 0 or more`
  - `description` may be empty.
- `GET /admin/products/<slug>/edit`: the edit form, prefilled (price shown in dollars like `12.50`).
  `POST /admin/products/<slug>` saves `name`, `category`, `price`, `stock`, `description` (the slug never changes),
  same validation, `303` to `/admin/products`. Unknown slug: `404`.
- `POST /admin/products/<slug>/stock` with `stock`: sets just the stock (same validation, `400` with `error-stock`);
  `303` to `/admin/products`.
- `POST /admin/products/<slug>/delete`: the product leaves the catalog, its page is `404`, it is gone from carts;
  orders keep their copies. `303` to `/admin/products`.
- `GET /admin/orders`: every order, newest first, `data-testid="admin-order"` with `data-number`, containing
  `data-testid="order-status"`, `data-testid="order-total"` and the buyer's email, with a status form
  (POST `/admin/orders/<number>/status`, field `status`).
- `POST /admin/orders/<number>/status` with `status`: allowed changes are `paid` -> `shipped` and `paid` -> `cancelled`
  (cancelling puts the order's quantities back into stock, for products that still exist). Anything else: `400` with
  `error` `Cannot change status from <old> to <new>`. Unknown order: `404`. Success: `303` to `/admin/orders`.

### Discount codes (milestone 6)

- `GET /admin/discounts`: every code, `data-testid="admin-discount"` with `data-code="<CODE>"`, containing
  `data-testid="discount-uses"` (how many orders used it). A create form on that page.
- `POST /admin/discounts` with `code`, `kind`, `value`, `expires`, `max_uses`; success: `303` to `/admin/discounts`.
  Validation (`400`):
  - `code`: 3 to 20 letters or digits, else `error-code` `Code must be 3 to 20 letters or digits`; codes are stored
    uppercase and compared case-insensitively; an existing code: `error-code` `Code already exists`
  - `kind`: `percent` or `fixed`, else `error-kind` `Choose percent or fixed`
  - `value` for `percent`: a whole number 1 to 100, else `error-value` `Percent must be a whole number from 1 to 100`;
    for `fixed`: dollars like a price (`5`, `4.5`, `4.50`) more than 0, else `error-value`
    `Amount must be a positive amount like 5.00`
  - `expires`: empty (never expires) or a date `YYYY-MM-DD`, else `error-expires` `Use the date format YYYY-MM-DD`.
    The code works through the end of that day (UTC).
  - `max_uses`: empty (unlimited) or a whole number 1 or more, else `error-max_uses`
    `Max uses must be a whole number, 1 or more`
- Amount off the subtotal: `percent`: `subtotal x percent / 100` rounded half up to the cent; `fixed`: the amount, but
  never more than the subtotal. Then shipping, tax and total follow the checkout rules.
- `POST /cart/code` with `code`: applies the code to the current cart and `303` to `/checkout`; an empty `code` removes
  the applied code (`303` to `/checkout`). Checks, in this order, with a `400` page (the checkout page, or the cart page
  if the cart is empty) showing `error-code`:
  1. not logged in: `Log in to use a discount code`
  2. no such code: `Unknown discount code`
  3. past its expiry date: `This code has expired`
  4. its uses reached `max_uses`: `This code has been used up`
  5. this account already has an order with it: `You have already used this code`
- With a code applied, `GET /checkout` shows the discount in `summary-discount`, the code in
  `data-testid="applied-code"` (uppercase), and adjusted shipping, tax and total. `/cart` stays without discount.
- `POST /checkout` checks the applied code again, with the same rules and messages; if it fails now (for example someone
  else used the last use), the answer is `400` with the checkout page and `error-code`, and no order is placed.
- A placed order counts as one use of its code (cancelling does not give the use back) and stores its discount; the
  order page shows it in `order-discount`. The cart's code goes away with the order.

'use strict';

const { html } = require('../lib/template');

const NAV = [
  ['/', 'Home', 'home'],
  ['/books', 'Books', 'books'],
  ['/members', 'Members', 'members'],
  ['/loans', 'Loans', 'loans'],
  ['/loans/overdue', 'Overdue', 'overdue'],
];

/** The page frame every view uses: layout({ title, active, body }). */
function layout({ title, active, body }) {
  return html`<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${title} · Shelfwise</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="top">
    <a class="brand" href="/">Shelfwise</a>
    <nav>
      ${NAV.map(([href, label, key]) => html`<a href="${href}" class="${key === active ? 'active' : ''}">${label}</a>`)}
    </nav>
  </header>
  <main>
    ${body}
  </main>
</body>
</html>`;
}

module.exports = { layout };

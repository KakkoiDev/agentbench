'use strict';

/**
 * CSV as RFC 4180 says: CRLF after every line, a field is quoted when it holds
 * a comma, a quote or a line break, and quotes inside are doubled.
 */

function csvField(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** toCsv(['a', 'b'], [[1, 2], [3, 4]]) -> 'a,b\r\n1,2\r\n3,4\r\n' */
function toCsv(header, rows) {
  return [header, ...rows].map((row) => row.map(csvField).join(',') + '\r\n').join('');
}

module.exports = { csvField, toCsv };

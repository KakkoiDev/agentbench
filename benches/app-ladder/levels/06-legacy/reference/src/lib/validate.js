'use strict';

/**
 * Input checks for services. Each returns the clean value or throws a
 * ValidationError whose message names the field the way the form labels it.
 */

const { ValidationError, NotFoundError } = require('./errors');
const { isDate } = require('./dates');

function requiredText(value, label, maxLength = 200) {
  const text = String(value === undefined || value === null ? '' : value).trim();
  if (!text) throw new ValidationError(`${label} is required.`);
  if (text.length > maxLength) throw new ValidationError(`${label} must be at most ${maxLength} characters.`);
  return text;
}

function optionalText(value, maxLength = 200) {
  const text = String(value === undefined || value === null ? '' : value).trim();
  if (text.length > maxLength) throw new ValidationError(`Text must be at most ${maxLength} characters.`);
  return text;
}

function email(value) {
  const text = requiredText(value, 'Email').toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text)) throw new ValidationError('Email is not a valid address.');
  return text;
}

function optionalYear(value) {
  const text = String(value === undefined || value === null ? '' : value).trim();
  if (!text) return null;
  if (!/^\d{1,4}$/.test(text)) throw new ValidationError('Year must be a number.');
  return Number(text);
}

/** A date field that may be left empty: empty means `fallback` (usually today). */
function optionalDate(value, fallback) {
  const text = String(value === undefined || value === null ? '' : value).trim();
  if (!text) return fallback;
  if (!isDate(text)) throw new ValidationError(`Invalid date: ${text}`);
  return text;
}

/** Ids come from URLs and forms as strings; records use integers. A bad id is a 404. */
function id(value, what) {
  const text = String(value === undefined || value === null ? '' : value).trim();
  if (!/^\d+$/.test(text)) throw new NotFoundError(`No such ${what}.`);
  return Number(text);
}

module.exports = { requiredText, optionalText, email, optionalYear, optionalDate, id };

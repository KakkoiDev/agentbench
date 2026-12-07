'use strict';

/**
 * Errors the app shows to the user.
 *
 * Services throw these; controllers never catch them. The error handler in
 * src/app.js renders the error page with `status` and `message` (the message
 * is shown as is, so write it for a librarian, as a full sentence).
 * Anything else that is thrown is a bug: it is logged and shown as a 500.
 */

class AppError extends Error {
  constructor(message, status) {
    super(message);
    this.name = this.constructor.name;
    this.status = status || 500;
  }
}

/** 400: the input is wrong (missing field, bad date, ...). */
class ValidationError extends AppError {
  constructor(message) {
    super(message, 400);
  }
}

/** 404: the thing asked for does not exist. */
class NotFoundError extends AppError {
  constructor(message) {
    super(message || 'Page not found.', 404);
  }
}

/** 409: the input is fine but the library's state does not allow it. */
class ConflictError extends AppError {
  constructor(message) {
    super(message, 409);
  }
}

module.exports = { AppError, ValidationError, NotFoundError, ConflictError };

'use strict';

/**
 * Shelfwise router.
 *
 * A route is METHOD + pattern + handler. Patterns are plain paths whose
 * segments may be `:name` parameters (`/books/:id`). Every other character is
 * matched literally, so `/loans/overdue.csv` works as written.
 *
 * Routes are matched in the order they were registered: register specific
 * paths (`/books/new`) before parameter paths (`/books/:id`).
 *
 * All routes of the app are registered in src/routes.js.
 */

const SPECIALS = /[.*+?^${}()|[\]\\]/g;

function compile(pattern) {
  const keys = [];
  const source = pattern
    .split('/')
    .map((segment) => {
      if (segment.startsWith(':')) {
        keys.push(segment.slice(1));
        return '([^/]+)';
      }
      return segment.replace(SPECIALS, '\\$&');
    })
    .join('/');
  return { keys, regex: new RegExp(`^${source}/?$`) };
}

function createRouter() {
  const routes = [];

  function add(method, pattern, handler) {
    if (typeof handler !== 'function') {
      throw new TypeError(`route ${method} ${pattern}: handler is not a function`);
    }
    const { keys, regex } = compile(pattern);
    routes.push({ method, pattern, keys, regex, handler });
  }

  /**
   * Finds the route for a request.
   * Returns { route, params } when found, { allowed: [methods] } when the path
   * exists for other methods only, or null when nothing matches the path.
   */
  function match(method, pathname) {
    const allowed = [];
    for (const route of routes) {
      const m = route.regex.exec(pathname);
      if (!m) continue;
      if (route.method !== method && !(method === 'HEAD' && route.method === 'GET')) {
        allowed.push(route.method);
        continue;
      }
      const params = {};
      route.keys.forEach((key, i) => {
        params[key] = decodeURIComponent(m[i + 1]);
      });
      return { route, params };
    }
    return allowed.length ? { allowed } : null;
  }

  return {
    get: (pattern, handler) => add('GET', pattern, handler),
    post: (pattern, handler) => add('POST', pattern, handler),
    match,
    list: () => routes.map((r) => `${r.method} ${r.pattern}`),
  };
}

module.exports = { createRouter };

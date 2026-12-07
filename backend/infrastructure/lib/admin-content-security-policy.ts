const SCRIPT_SRC = ["'self'", "https://connect.facebook.net"] as const;

const STATIC_AFTER_CONNECT = {
  "img-src": ["'self'", "data:"],
  "media-src": ["'self'", "blob:"],
  "style-src": ["'self'", "'unsafe-inline'"],
  "frame-src": ["https://www.facebook.com"],
  "frame-ancestors": ["'none'"],
} as const;

function formatCsp(directives: readonly (readonly [string, readonly string[]])[]): string {
  return directives.map(([name, values]) => [name, ...values].join(" ")).join("; ");
}

/** Distribution policy. `connectSrc` is the origins after `'self'`. */
export function adminContentSecurityPolicy(connectSrc: readonly string[]): string {
  return formatCsp([
    ["default-src", ["'self'"]],
    ["script-src", SCRIPT_SRC],
    ["connect-src", ["'self'", ...connectSrc]],
    ...Object.entries(STATIC_AFTER_CONNECT),
  ]);
}

/**
 * The join pieces around the Cognito, API, and assets tokens.
 * `before + origins.join(" ") + after` equals `adminContentSecurityPolicy`.
 */
export const ADMIN_CSP_BEFORE_CONNECT =
  "default-src 'self'; script-src 'self' https://connect.facebook.net; connect-src 'self' ";

export const ADMIN_CSP_AFTER_CONNECT =
  "; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-src https://www.facebook.com; frame-ancestors 'none'";

/**
 * Mock server policy. `connect-src` is only `'self'` because the mock API is
 * this process. `script-src` allows an inline script because the Vite React
 * preamble is inline. The deployed bundle has no inline script.
 */
export function mockAdminContentSecurityPolicy(): string {
  return formatCsp([
    ["default-src", ["'self'"]],
    ["script-src", ["'self'", "'unsafe-inline'", ...SCRIPT_SRC.slice(1)]],
    ["connect-src", ["'self'"]],
    ...Object.entries(STATIC_AFTER_CONNECT),
  ]);
}

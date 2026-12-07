import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// img-src and media-src match lxsoftware-admin-web-stack.ts. connect-src is
// only 'self' because the mock API is served from this process. script-src
// allows an inline script here because the Vite React preamble is inline.
// The deployed build has no inline script, so the live policy does not.
const MOCK_CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' https://connect.facebook.net",
  "connect-src 'self'",
  "img-src 'self' data:",
  "media-src 'self' blob:",
  "style-src 'self' 'unsafe-inline'",
  "frame-src https://www.facebook.com",
  "frame-ancestors 'none'",
].join("; ");

export default defineConfig(({ mode }) => ({
  base: "/",
  build: {
    outDir: "dist",
  },
  plugins: [react()],
  server: mode === "mock"
    ? { headers: { "Content-Security-Policy": MOCK_CONTENT_SECURITY_POLICY } }
    : undefined,
  // Pin the flag so production builds replace it with "0" and drop the mock
  // chunk. Mock mode (`npm run dev:mock`, `build:mock`) stays "1".
  define: {
    "import.meta.env.VITE_ADMIN_MOCK": JSON.stringify(mode === "mock" ? "1" : "0"),
  },
}));

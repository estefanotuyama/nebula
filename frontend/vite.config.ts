import type { IncomingMessage } from "node:http";
import { fileURLToPath, URL } from "node:url";

import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

function bypassHtmlNavigation(request: IncomingMessage): string | undefined {
  return request.headers.accept?.includes("text/html") ? (request.url ?? "/") : undefined;
}

// Every top-level API prefix the backend mounts. The bypass keeps HTML document
// navigations (e.g. an SPA reload of /studies/{id} or /topics/{id}) served by Vite.
const apiPrefixes = ["/library", "/memory", "/plans", "/runs", "/studies", "/topics"];

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    proxy: Object.fromEntries(
      apiPrefixes.map((prefix) => [
        prefix,
        { target: "http://localhost:8031", bypass: bypassHtmlNavigation },
      ]),
    ),
  },
});

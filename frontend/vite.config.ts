import type { IncomingMessage } from "node:http";
import { fileURLToPath, URL } from "node:url";

import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

function bypassHtmlNavigation(request: IncomingMessage): string | undefined {
  return request.headers.accept?.includes("text/html") ? (request.url ?? "/") : undefined;
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    proxy: {
      "/library": { target: "http://localhost:8031", bypass: bypassHtmlNavigation },
      "/studies": { target: "http://localhost:8031", bypass: bypassHtmlNavigation },
    },
  },
});

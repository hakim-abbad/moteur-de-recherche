import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement, Vite joue le rôle de la passerelle Traefik :
// il envoie chaque préfixe /api/... au bon microservice et retire « /api ».
const SEARCH = process.env.VITE_SEARCH_SERVICE ?? "http://localhost:8000";
const USERS = process.env.VITE_USER_SERVICE ?? "http://localhost:8001";
const strip = (path: string) => path.replace(/^\/api/, "");
const to = (target: string) => ({ target, changeOrigin: true, rewrite: strip });

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api/search": to(SEARCH),
      "/api/products": to(SEARCH),
      "/api/facets": to(SEARCH),
      "/api/auth": to(USERS),
      "/api/me": to(USERS),
      "/api/feedback": to(USERS),
      "/api/admin": to(USERS),
    },
  },
});

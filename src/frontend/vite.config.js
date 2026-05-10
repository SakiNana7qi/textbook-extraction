import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const frontendDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(frontendDir, "../..");

function parseAllowedHosts(value) {
  if (!value) return undefined;
  if (value.trim() === "*") return true;
  return value
    .split(",")
    .map((host) => host.trim())
    .filter(Boolean);
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, repoRoot, "");

  return {
    plugins: [react()],
    envDir: repoRoot,
    server: {
      allowedHosts: parseAllowedHosts(env.VITE_ALLOWED_HOSTS),
      proxy: {
        "/api": "http://127.0.0.1:8010",
      },
    },
  };
});

import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Tarayıcı yalnızca aynı kökene (/api/...) istek atar; Vite bu istekleri CityCo backend'ine iletir.
// Böylece kullanıcıya backend adresi gösterilmez, CORS gerekmez ve LLM anahtarı tarayıcıya hiç ulaşmaz.
// Backend adresi (VITE_ öneki OLMADAN, istemci koduna girmez): CITYCO_BACKEND_URL, varsayılan 127.0.0.1:8000.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, __dirname, "");
  const backend = process.env.CITYCO_BACKEND_URL || env.CITYCO_BACKEND_URL || "http://127.0.0.1:8000";
  const proxy = { "/api": { target: backend, changeOrigin: true } };

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      // digitalTwin modülü kopyalanmadan ../digitalTwin klasöründen kullanılır; react ve maplibre-gl tek kopya.
      dedupe: ["react", "react-dom", "maplibre-gl"],
      alias: {
        "@": path.resolve(__dirname, "./src"),
        "@digitalTwin": path.resolve(__dirname, "../digitalTwin")
      }
    },
    server: {
      port: 5173,
      strictPort: false,
      fs: { allow: [path.resolve(__dirname, "..")] },
      proxy
    },
    preview: { proxy }
  };
});

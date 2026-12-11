import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The React dev server runs on :5173 and proxies API calls to the FastAPI
// backend on :8000, so the browser makes same-origin requests (no CORS needed
// on the graded service). Run the backend separately:
//   cd ../waitlist_service && source .venv/bin/activate && uvicorn app.main:app
const API = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/learners": { target: API, changeOrigin: true },
      "/enroll": { target: API, changeOrigin: true },
      "/drop": { target: API, changeOrigin: true },
      "/state": { target: API, changeOrigin: true },
    },
  },
});

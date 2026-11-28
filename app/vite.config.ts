import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// `pnpm dev` runs the app on 5190 and sends /api and /builds to `python -m variance serve` on 8960.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "./",
  server: {
    port: 5190,
    proxy: { "/api": "http://127.0.0.1:8960", "/builds": "http://127.0.0.1:8960" },
  },
})

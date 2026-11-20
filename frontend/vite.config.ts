/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import basicSsl from '@vitejs/plugin-basic-ssl'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// `npm run dev`       -> http://localhost:5173 (desktop development)
// `npm run dev:phone` -> https://<your-pc-ip>:5173 with a self-signed cert, so an
//                        Android phone on the same Wi-Fi gets microphone access
//                        (browsers only allow the mic in a secure context).
export default defineConfig(({ mode }) => {
  const phone = mode === 'phone'

  return {
    plugins: [react(), tailwindcss(), ...(phone ? [basicSsl()] : [])],
    server: {
      host: phone ? true : 'localhost',
      port: 5173,
      strictPort: true,
      // The frontend calls relative `/api/...` URLs; Vite forwards them to FastAPI.
      // Same-origin requests avoid CORS and HTTPS->HTTP mixed-content blocking on the phone.
      proxy: {
        '/api': { target: 'http://localhost:8000', changeOrigin: true },
        // Learning-session WebSocket (Phase 5). The browser's Origin header is kept, so the
        // backend's origin check still sees http(s)://localhost:5173.
        '/ws': { target: 'ws://localhost:8000', ws: true },
      },
    },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      css: false,
    },
  }
})

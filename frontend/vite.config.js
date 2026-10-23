import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [react(), tailwindcss()],
    server: {
      // The browser only ever talks to FastAPI; in dev, Vite forwards /api to it.
      proxy: { '/api': env.VITE_API_PROXY || 'http://127.0.0.1:8000' },
    },
  }
})

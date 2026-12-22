import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// In development, /api is forwarded to the backend. Set VITE_API_PROXY in frontend/.env.local if it is not on port 8000.
export default defineConfig(({ mode }) => {
  const root = fileURLToPath(new URL('.', import.meta.url))
  const env = loadEnv(mode, root, '')
  return {
    root,
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { '/api': { target: env.VITE_API_PROXY || 'http://localhost:8000', changeOrigin: true } },
    },
  }
})

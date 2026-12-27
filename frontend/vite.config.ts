import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // while developing, the site runs on port 5173 and the API on 8005:
    // every request that starts with /api is passed on to FastAPI
    proxy: { '/api': 'http://127.0.0.1:8005' },
  },
})

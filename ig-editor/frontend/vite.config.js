import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/import-instagram': 'http://localhost:8001',
      '/analyze': 'http://localhost:8001',
      '/analyze-stories': 'http://localhost:8001',
      '/profile-cache': 'http://localhost:8001',
      '/analyses': 'http://localhost:8001',
      '/feed-profile': 'http://localhost:8001',
      '/feed-profile-history': 'http://localhost:8001',
      '/vibe': 'http://localhost:8001',
    }
  },
  build: {
    outDir: '../backend/static/dist',
    modulePreload: { polyfill: false },
  }
})

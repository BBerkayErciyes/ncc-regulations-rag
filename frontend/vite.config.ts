import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { mockApi } from './mock/plugin.ts'

export default defineConfig(({ mode }) => ({
  plugins: [react(), mode === 'mock' && mockApi()],
  // "localhost" would try IPv6 first, which costs two seconds per request on Windows.
  server: { proxy: { '/api': process.env.API_URL ?? 'http://127.0.0.1:8001' } },
  test: { environment: 'jsdom', setupFiles: './src/test-setup.ts' },
}))

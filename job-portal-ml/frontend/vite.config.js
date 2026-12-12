import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const proxy = Object.fromEntries(['/api', '/health', '/manage', '/django-static'].map(path => [
  path, { target: process.env.API_TARGET || 'http://127.0.0.1:8002' },
]))

const http = {
  host: '0.0.0.0', port: 3000, strictPort: true, proxy,
  allowedHosts: process.env.WORKFRAME_PREVIEW_HOST ? [process.env.WORKFRAME_PREVIEW_HOST] : [],
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: http,
  preview: http,
})

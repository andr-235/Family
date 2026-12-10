import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

const projectRoot = fileURLToPath(new URL('../', import.meta.url))

function readPort(name: string, value: string | undefined, fallback: number) {
  if (!value) return fallback
  const port = Number(value)
  if (!/^[0-9]+$/.test(value) || port < 1 || port > 65535) {
    throw new Error(`${name} must be a port between 1 and 65535`)
  }
  return port
}

export default defineConfig(({ mode }) => {
  const { API_PORT, WEB_DEV_PORT } = loadEnv(mode, projectRoot, ['API_PORT', 'WEB_DEV_PORT'])
  const apiPort = readPort('API_PORT', API_PORT, 8000)

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: readPort('WEB_DEV_PORT', WEB_DEV_PORT, 5173),
      strictPort: true,
      proxy: {
        '/api/': { target: `http://127.0.0.1:${apiPort}`, ws: true },
      },
    },
  }
})

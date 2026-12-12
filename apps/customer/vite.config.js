import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Customer app: fixed port 3000 per the Level 1 spec. strictPort so a port
// conflict fails loudly instead of silently starting on another port.
export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.PORT) || 3000,
    strictPort: true,
  },
})

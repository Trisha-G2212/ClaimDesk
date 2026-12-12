import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Ops app: fixed port 3001 per the Level 1 spec. strictPort so a port conflict
// fails loudly instead of silently starting on another port.
export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.PORT) || 3001,
    strictPort: true,
  },
})

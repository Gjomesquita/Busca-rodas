import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [
    react({
      // 🔥 Esta configuração resolve o problema
      jsxRuntime: 'automatic',
    }),
  ],
  server: {
    host: true, // 0.0.0.0
    port: 5173,
    strictPort: true,
    open: false,
    cors: true,
    hmr: {
      clientPort: 5173,
      host: 'localhost'
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
  // Configuração alternativa se ainda der problema
  esbuild: {
    loader: 'jsx',
    include: /src\/.*\.jsx?$/,
    exclude: [],
  },
  optimizeDeps: {
    esbuildOptions: {
      loader: {
        '.js': 'jsx',
      },
    },
  }
})
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      // 用 import.meta.url 而不是 __dirname：package.json 里是 "type": "module"，
      // 配置文件按 ESM 加载时 __dirname 并不存在（Vite 7 默认用 native
      // config loader，届时会直接报 ReferenceError）。
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port: 5173,
    proxy: {
      // 前端用相对路径请求后端，由 dev server 代理转发，避免把
      // http://localhost:8000 硬编码进构建产物。
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true
      },
      '/health': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true
      },
      '/ready': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true
      }
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 1200,
    // 把体积大的库拆成独立 chunk：首屏只需要 vue + 表单，地图与导出库
    // 只在结果页用到，拆开后首页 JS 体积明显下降（移动端首屏更快）。
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/vue') || id.includes('node_modules/@vue') || id.includes('node_modules/vue-router')) {
            return 'vendor-vue'
          }
          if (id.includes('node_modules/@amap')) {
            return 'vendor-map'
          }
        }
      }
    }
  }
})

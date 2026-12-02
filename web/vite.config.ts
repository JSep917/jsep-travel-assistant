import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    // 监听所有网卡：手机连同一 Wi-Fi 就能访问
    host: true,
    proxy: {
      // 走代理，浏览器看到的是同源 5173，绕开跨域限制
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})

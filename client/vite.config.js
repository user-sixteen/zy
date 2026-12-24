import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发环境把 /api 请求代理到 Flask，生产构建则输出到 dist 由任意静态服务器托管。
export default defineConfig({
  plugins: [vue()],
  server: {
    // 仅监听本机回环地址，供本机浏览器访问，避免触发 Windows 公用网络防火墙提示。
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // 工作台按需引入 ECharts 后主图表块约 513 kB，单独调高该提示阈值。
    chunkSizeWarningLimit: 550,
  },
})


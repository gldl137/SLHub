import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 后端代理目标：开发阶段由 Vite 开发服务器代理 /api、/audio-static 到后端。
// 注意：proxy.target 是 Vite 服务器(容器内/本机)去连后端，不是浏览器连。
// 目标解析优先级：
//   1) VITE_API_BASE  (完整地址，如 http://slhub-backend:1985)  —— 最高优先
//   2) BACKEND_HOST   (仅容器名/主机，自动拼 http://<host>:1985)
//   3) 默认 http://localhost:1985 —— 前后端同容器/同机开发（与 EmbyNotifyHub 一致）
// 跨容器(同自定义网络)部署：设 BACKEND_HOST=后端容器名 即可，Docker DNS 自动解析。
// 切勿写死局域网 IP（如 192.168.2.6），在另一容器内会 ECONNREFUSED。
const API_BASE =
  process.env.VITE_API_BASE ||
  (process.env.BACKEND_HOST ? `http://${process.env.BACKEND_HOST}:1985` : 'http://localhost:1985')

// 注意：开发端口沿用 Vite 默认端口，不在此处写死 port，保持可移植。
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  // 构建产物输出到后端目录 backend/static，由 FastAPI 同源托管（端口 1985）
  build: {
    outDir: fileURLToPath(new URL('../backend/static', import.meta.url)),
    emptyOutDir: true,
  },
  server: {
    // 监听所有网卡，方便容器/局域网访问（端口沿用 Vite 默认端口）
    host: true,
    // Windows 下 Vite 文件监听可能因 FSWatcher 报错崩溃，改用轮询规避
    watch: {
      usePolling: true,
      interval: 1000,
      ignored: ['**/node_modules/**', '**/.git/**'],
    },
    proxy: {
      // 所有 /api 请求代理到后端 FastAPI
      '/api': {
        target: API_BASE,
        changeOrigin: true,
      },
      // 所有音频静态资源 /audio-static 代理到后端
      '/audio-static': {
        target: API_BASE,
        changeOrigin: true,
      },
    },
  },
})

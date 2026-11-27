import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './styles/theme.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import { setupMessage } from './utils/message'

// 顶部提示统一：2 秒自动消失 + 相同文案不重复弹（必须在任何 ElMessage 调用之前安装）
setupMessage()

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus)

for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}

app.mount('#app')

// 注册 PWA Service Worker（仅在生产构建或 localhost 安全上下文生效；
// 局域网 IP 访问时浏览器会因非安全上下文跳过，不影响正常使用）
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    const isSecure = window.location.protocol === 'https:' || window.location.hostname === 'localhost'
    if (isSecure) {
      navigator.serviceWorker.register('/sw.js').catch(() => {})
    }
  })
}

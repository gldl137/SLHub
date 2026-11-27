import axios from 'axios'

// 统一请求封装：baseURL 留空，浏览器自动使用当前域名与端口（同源同端口）
const request = axios.create({
  baseURL: '',
  timeout: 60000,
})

// 401 提示节流：并发请求同时失败时只用弹一次登录页
let lastUnauthorizedAt = 0

request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    if (import.meta.env.DEV) console.error('[SLHub] request error', error)
    const status = error?.response?.status
    // 访问密码失效 / Cookie 过期：通知根组件弹出登录页
    if (status === 401) {
      const now = Date.now()
      if (now - lastUnauthorizedAt > 1500) {
        lastUnauthorizedAt = now
        window.dispatchEvent(new CustomEvent('slhub:unauthorized'))
      }
    }
    return Promise.reject(error)
  },
)

export default request

import axios from 'axios'

// 统一请求封装：baseURL 留空，浏览器自动使用当前域名与端口（同源同端口）
const request = axios.create({
  baseURL: '',
  timeout: 60000,
})

request.interceptors.response.use(
  (response) => response.data,
  (error) => {
    if (import.meta.env.DEV) console.error('[SLHub] request error', error)
    return Promise.reject(error)
  },
)

export default request

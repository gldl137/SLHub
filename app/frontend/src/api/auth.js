import request from './request'

/**
 * 访问密码（单用户口令）相关接口。
 * 登录态用 HttpOnly Cookie 保存（浏览器自动携带），前端不接触令牌。
 */
export const authApi = {
  /** 查询是否启用访问密码、当前是否已登录 */
  status: () => request.get('/api/auth/status'),
  /** 用密码登录（成功后服务端写 Cookie） */
  login: (password) => request.post('/api/auth/login', { password }),
  /** 退出登录（清除 Cookie） */
  logout: () => request.post('/api/auth/logout'),
  /**
   * 设置 / 修改访问密码（已登录即可，无需输入当前密码）；
   * newPassword 传空字符串表示关闭密码
   */
  changePassword: (newPassword) =>
    request.post('/api/auth/password', { new_password: newPassword || '' }),
}

export default authApi

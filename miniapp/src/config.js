// 发布前改为已备案的 HTTPS API 域名，并加入微信小程序后台的 request 合法域名。
export const API_BASE = import.meta.env.VITE_API_BASE || 'https://api.example.com'

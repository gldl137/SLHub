import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/layout/Layout.vue'

// 路由集中管理，菜单与 Tab 的切换均通过路由完成
const routes = [
  {
    path: '/',
    component: Layout,
    // 默认进入第一个菜单：英语听写（菜单顺序见 layout/Layout.vue navItems）
    redirect: '/english',
    children: [
      // 语文模块（仅保留听写）
      {
        path: 'chinese',
        component: () => import('@/views/Chinese/index.vue'),
        redirect: '/chinese/dictation',
        meta: { module: 'chinese', title: '语文' },
        children: [
          { path: 'dictation', name: 'chinese-dictation', component: () => import('@/views/Chinese/Dictation.vue'), meta: { tab: '听写' } },
        ],
      },
      // 英语模块（与语文共用的听写能力，subject=english）
      {
        path: 'english',
        component: () => import('@/views/Chinese/index.vue'),
        redirect: '/english/dictation',
        meta: { module: 'english', subject: 'english', title: '英语' },
        children: [
          { path: 'dictation', name: 'english-dictation', component: () => import('@/views/Chinese/Dictation.vue'), meta: { tab: '听写', subject: 'english' } },
        ],
      },
      // 收藏：播放界面收藏的音频逐条展示
      {
        path: 'favorites',
        name: 'favorites',
        component: () => import('@/views/Favorites.vue'),
        meta: { module: 'favorites', title: '收藏' },
      },
      // 单词本：自建词语集合，逐条播放
      {
        path: 'wordbooks',
        name: 'wordbooks',
        component: () => import('@/views/Wordbooks.vue'),
        meta: { module: 'wordbooks', title: '单词本' },
      },
      // 设置
      {
        path: 'setting',
        component: () => import('@/views/Settings.vue'),
        meta: { module: 'setting', title: '设置' },
      },
      // 企业微信 deep-link：/r/{payload}，payload 编码 subject|grade|unit|mode
      // 复用手机端 Dictation.vue，由其内部 handleRecordDeepLink 解析并弹出听写批改弹窗，样式与手机端一致
      {
        path: 'r/:payload',
        component: () => import('@/views/Chinese/Dictation.vue'),
        meta: { module: 'chinese', title: '听写' },
        // 按 payload 里的 subject 动态修正 module，导航高亮才能落在正确科目
        beforeEnter(to) {
          try {
            const b64 = String(to.params.payload || '').replace(/-/g, '+').replace(/_/g, '/')
            const raw = decodeURIComponent(escape(atob(b64)))
            const subject = raw.split('|')[0]
            if (subject === 'english' || subject === 'chinese') to.meta.module = subject
          } catch (e) {
            /* 解析失败保持默认语文 */
          }
        },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  // 切换路由回到顶部：不同页面内容高度差异很大，保留上一页的滚动位置会让新页面
  // 直接定格在中段（看起来内容顶到吸顶菜单下面）。Layout.vue 里另有内容区
  // .main-inner / .el-main 的 scrollTop 归零，二者配合覆盖所有滚动容器。
  scrollBehavior() {
    return { top: 0 }
  },
})

export default router

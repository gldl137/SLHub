import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/layout/Layout.vue'

// 路由集中管理，菜单与 Tab 的切换均通过路由完成
const routes = [
  {
    path: '/',
    component: Layout,
    redirect: '/chinese',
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
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router

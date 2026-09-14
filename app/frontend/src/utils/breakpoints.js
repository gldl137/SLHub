// 全局断点常量：所有「移动端 / 窄屏」判定统一引用此处，避免散落 magic number 漂移。
// 注意：CSS @media 查询无法引用 JS 常量，但各组件媒体查询断点需与此处语义保持一致：
//   - MOBILE (768)：手机端（底部导航、搜索框间距等）
//   - TABLET (1024)：平板窄屏布局切换（听写主界面卡片/网格）
//   - CARD_DIALOG (834)：听写批改 / 词语管理弹窗的卡片↔表格切换 + 全屏媒体查询

export const BREAKPOINT_MOBILE = 768
export const BREAKPOINT_TABLET = 1024
export const BREAKPOINT_CARD_DIALOG = 834

import { ref, onMounted, onUnmounted, onBeforeUnmount } from 'vue'

// 统一的「手机端」判定（≤768px）。返回响应式 ref，自动跟随窗口尺寸。
// 用法：const isMobile = useIsMobile()
export function useIsMobile() {
  const isMobile = ref(typeof window !== 'undefined' && window.innerWidth <= BREAKPOINT_MOBILE)
  function onResize() {
    isMobile.value = window.innerWidth <= BREAKPOINT_MOBILE
  }
  onMounted(() => window.addEventListener('resize', onResize))
  onBeforeUnmount(() => window.removeEventListener('resize', onResize))
  return isMobile
}

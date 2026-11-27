// 全局断点常量：所有「移动端 / 窄屏」判定统一引用此处，避免散落 magic number 漂移。
// 注意：CSS @media 查询无法引用 JS 常量，但各组件媒体查询断点需与此处语义保持一致：
//   - MOBILE (768)：手机端（底部导航、搜索框间距等）
//   - TABLET (1024)：平板窄屏布局切换（听写主界面卡片/网格）
//   - CARD_DIALOG (834)：听写批改 / 词语管理弹窗的卡片↔表格切换 + 全屏媒体查询

export const BREAKPOINT_MOBILE = 768
export const BREAKPOINT_TABLET = 1024
export const BREAKPOINT_CARD_DIALOG = 834

import { ref, onMounted, onBeforeUnmount } from 'vue'

// 模块级共享状态：所有组件共用同一个 matchMedia 监听（只挂一次），
// 避免每个使用方各挂一个 window resize 监听
const sharedIsMobile = ref(
  typeof window !== 'undefined' &&
    (window.matchMedia
      ? window.matchMedia(`(max-width: ${BREAKPOINT_MOBILE}px)`).matches
      : window.innerWidth <= BREAKPOINT_MOBILE)
)
let bound = false
let mql = null

function bindShared() {
  if (bound || typeof window === 'undefined') return
  bound = true
  if (window.matchMedia) {
    mql = window.matchMedia(`(max-width: ${BREAKPOINT_MOBILE}px)`)
    const onChange = (e) => {
      sharedIsMobile.value = e.matches
    }
    // 现代浏览器走 change 事件（无需轮询 resize）
    if (mql.addEventListener) mql.addEventListener('change', onChange)
    else mql.addListener(onChange) // 旧 WebView 兜底
    return
  }
  // 无 matchMedia 的极旧内核：退回 resize 轮询
  window.addEventListener('resize', () => {
    sharedIsMobile.value = window.innerWidth <= BREAKPOINT_MOBILE
  })
}

// 统一的「手机端」判定（≤768px）。返回共享响应式 ref，自动跟随窗口尺寸。
// 用法：const isMobile = useIsMobile()
export function useIsMobile() {
  onMounted(bindShared)
  // 首个使用方可能在挂载前就读取，立即绑定一次
  bindShared()
  return sharedIsMobile
}

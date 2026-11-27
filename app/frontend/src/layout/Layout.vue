<template>
  <el-container class="layout">
    <!-- 桌面端顶部导航：英语听写 / 语文听写 + 右上角设置图标 -->
    <el-header v-if="!isMobile" height="auto" class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <div class="brand-logo">
            <el-icon :size="22"><Reading /></el-icon>
          </div>
          <span class="brand-name">SLHub</span>
        </div>

        <nav class="nav">
          <button
            v-for="item in navItems"
            :key="item.path"
            class="nav-item"
            :class="{ active: isActive(item.path) }"
            @click="router.push(item.path)"
          >
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </button>
        </nav>

        <div class="topbar-right">
          <el-tooltip content="设置" placement="bottom">
            <el-button circle text :icon="Setting" @click="router.push('/setting')" />
          </el-tooltip>
        </div>
      </div>
    </el-header>

    <el-main :class="{ 'has-bottom-nav': isMobile }">
      <!-- 不再用 route.path 作 key 强制重挂载：语文/英语共用 Dictation.vue，
           组件内部已 watch(subject) 主动重载（见 Dictation.vue），
           去掉 key 后切换科目保留已加载状态，也不再打断打开中的弹窗 -->
      <div ref="mainInnerRef" class="main-inner page-enter">
        <router-view />
      </div>
    </el-main>

    <!-- 返回顶部：页面滚过一屏后出现在右下角（手机端自动避开底部导航） -->
    <button
      v-show="showBackTop"
      class="back-top"
      type="button"
      title="返回顶部"
      aria-label="返回顶部"
      @click="scrollToTop"
    >
      <el-icon :size="20"><Top /></el-icon>
    </button>

    <!-- 手机端底部导航栏 -->
    <nav
      v-if="isMobile"
      class="bottom-nav"
      :class="{ hidden: bottomHidden || modalOpen || playerActive }"
    >
      <button
        v-for="item in bottomItems"
        :key="item.path"
        class="bottom-item"
        :class="{ active: isActive(item.path) }"
        @click="router.push(item.path)"
      >
        <el-icon :size="22"><component :is="item.icon" /></el-icon>
        <span>{{ item.label }}</span>
      </button>
    </nav>
  </el-container>
</template>

<script setup>
import { ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Collection, Notebook, Reading, Setting, Star, Top } from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()

import { useIsMobile } from '../utils/breakpoints'
const isMobile = useIsMobile()

// 内容区容器（首页 body.home-glass 下由它内部滚动）
const mainInnerRef = ref(null)

// 路由切换后把内容区滚动位置归零：
// .main-inner 是 Layout 的常驻节点，不会随路由重建，滚动位置会被带到下一个页面；
// 从滚动过的页面切回首页时，新页面内容就顶到 sticky 顶部菜单下面（看上去与菜单重叠，
// 半透明磨砂顶栏还会把卡片透出来）。刷新页面时 scrollTop 天然为 0，所以表现为“刷新就好”。
function resetContentScroll() {
  if (mainInnerRef.value) mainInnerRef.value.scrollTop = 0
  const mainEl = document.querySelector('.el-main')
  if (mainEl) mainEl.scrollTop = 0
  if (typeof window.scrollTo === 'function') {
    try {
      window.scrollTo(0, 0)
    } catch {
      /* 个别 WebView 忽略 */
    }
  }
  document.documentElement.scrollTop = 0
  if (document.body) document.body.scrollTop = 0
}

watch(
  () => route.fullPath,
  async () => {
    playerActive.value = false
    // 等新页面挂载完成再归零，避免随后渲染又触发滚动锚定
    await nextTick()
    resetContentScroll()
    // 异步数据回来后浏览器可能做滚动锚定，再补一次
    setTimeout(resetContentScroll, 60)
  },
)

// 手机端：向下滑动隐藏底部菜单，向上滑动显示
// 用触摸手势方向判断（而非 window.scroll 事件），避免浏览器地址栏
// 收起/展开造成的 scrollY 抖动误触发显隐。
const bottomHidden = ref(false)
// 全屏弹窗（如听写批改）打开时强制隐藏底部导航，避免遮挡内容
const modalOpen = ref(false)
// 收藏 / 单词本页的迷你播放器出现时隐藏底部导航，关闭播放器后恢复
const playerActive = ref(false)
let touchStartY = 0
function onTouchStart(e) {
  if (!isMobile.value) return
  touchStartY = e.touches[0].clientY
}
function onTouchMove(e) {
  if (!isMobile.value) return
  const currentY = e.touches[0].clientY
  const diff = touchStartY - currentY // >0 手指上滑(内容下滚) -> 隐藏；<0 手指下滑 -> 显示
  if (Math.abs(diff) > 10) {
    if (diff > 0) {
      bottomHidden.value = true
    } else {
      bottomHidden.value = false
    }
    touchStartY = currentY // 持续跟手，连续滑动时实时响应
  }
}
function onTouchEnd() {
  touchStartY = 0
}
// 回到页面顶部时始终显示菜单
function onScrollTop() {
  if (!isMobile.value) return
  const y = window.scrollY || document.documentElement.scrollTop
  if (y <= 10) bottomHidden.value = false
}
function onModalOpen() {
  modalOpen.value = true
}
function onModalClose() {
  modalOpen.value = false
}
function onPlayerShow() {
  playerActive.value = true
}
function onPlayerHide() {
  playerActive.value = false
}

// ---------------- 返回顶部 ----------------
// 页面滚动可能发生在 .main-inner（首页毛玻璃）、.el-main（其它页面）或 window 上，
// 这里统一取三者的最大 scrollTop 判断。scroll 不冒泡，所以监听要用 capture 才能
// 收到内部容器的滚动事件。
const showBackTop = ref(false)
const BACK_TOP_THRESHOLD = 320

function readScrollTop() {
  const mainInner = mainInnerRef.value || document.querySelector('.main-inner')
  const mainEl = document.querySelector('.el-main')
  return Math.max(
    mainInner ? mainInner.scrollTop : 0,
    mainEl ? mainEl.scrollTop : 0,
    window.scrollY || document.documentElement.scrollTop || 0,
  )
}
function onAnyScroll() {
  showBackTop.value = readScrollTop() > BACK_TOP_THRESHOLD
}
function scrollToTop() {
  const smooth = { top: 0, behavior: 'smooth' }
  const mainInner = mainInnerRef.value || document.querySelector('.main-inner')
  if (mainInner && mainInner.scrollTop > 0) mainInner.scrollTo(smooth)
  const mainEl = document.querySelector('.el-main')
  if (mainEl && mainEl.scrollTop > 0) mainEl.scrollTo(smooth)
  try {
    window.scrollTo(smooth)
  } catch {
    // 个别 WebView 不支持对象参数
    window.scrollTo(0, 0)
  }
  showBackTop.value = false
}

onMounted(() => {
  window.addEventListener('touchstart', onTouchStart, { passive: true })
  window.addEventListener('touchmove', onTouchMove, { passive: true })
  window.addEventListener('touchend', onTouchEnd, { passive: true })
  window.addEventListener('scroll', onScrollTop, { passive: true })
  window.addEventListener('scroll', onAnyScroll, { passive: true, capture: true })
  window.addEventListener('slhub:modal-open', onModalOpen)
  window.addEventListener('slhub:modal-close', onModalClose)
  window.addEventListener('slhub:player-show', onPlayerShow)
  window.addEventListener('slhub:player-hide', onPlayerHide)
  onAnyScroll()
})
onUnmounted(() => {
  window.removeEventListener('touchstart', onTouchStart)
  window.removeEventListener('touchmove', onTouchMove)
  window.removeEventListener('touchend', onTouchEnd)
  window.removeEventListener('scroll', onScrollTop)
  window.removeEventListener('scroll', onAnyScroll, { capture: true })
  window.removeEventListener('slhub:modal-open', onModalOpen)
  window.removeEventListener('slhub:modal-close', onModalClose)
  window.removeEventListener('slhub:player-show', onPlayerShow)
  window.removeEventListener('slhub:player-hide', onPlayerHide)
})

// 菜单顺序：英语听写在前、语文听写在后（手机端底部导航同样按此顺序）
const navItems = [
  { path: '/english/dictation', label: '英语听写', icon: Reading },
  { path: '/chinese/dictation', label: '语文听写', icon: Notebook },
  { path: '/favorites', label: '收藏', icon: Star },
  { path: '/wordbooks', label: '单词本', icon: Collection },
]
const bottomItems = [
  ...navItems,
  { path: '/setting', label: '设置', icon: Setting },
]

// 顶层模块判定：语文/英语/设置
function isActive(path) {
  if (path === '/setting') return route.meta.module === 'setting'
  if (path === '/favorites') return route.meta.module === 'favorites'
  if (path === '/wordbooks') return route.meta.module === 'wordbooks'
  return route.meta.module === (path.startsWith('/chinese') ? 'chinese' : 'english')
}
</script>

<style scoped>
.layout {
  height: 100vh;
  height: 100dvh;
}
.topbar {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 0;
  /* 顶部安全区：任何宽度都要让位。之前只在 ≤768px 生效，
     iPad 横屏（宽 1024/1194/1366）属于桌面布局，菜单直接被状态栏压住 */
  padding-top: var(--sat, 0px);
  position: sticky;
  top: 0;
  z-index: 10;
}
/* 触屏平板兜底：iPad 横屏时 env(safe-area-inset-top) 可能为 0，
   给一个最小留白，避免时间/电量条与菜单重叠 */
@media (hover: none) and (pointer: coarse) and (min-width: 769px) {
  .topbar {
    padding-top: max(var(--sat, 0px), 24px);
  }
}
.topbar-inner {
  max-width: var(--page-max);
  margin: 0 auto;
  height: 60px;
  padding: 0 28px;
  display: flex;
  align-items: center;
  gap: 24px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}
.brand-logo {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  background: linear-gradient(135deg, var(--brand) 0%, #5bb8f5 100%);
  box-shadow: 0 6px 16px rgba(59, 108, 255, 0.3);
}
.brand-name {
  font-size: 18px;
  font-weight: 700;
  color: var(--text);
}
.nav {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
}
.nav-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 38px;
  padding: 0 16px;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease;
}
.nav-item:hover {
  background: var(--brand-soft);
  color: var(--brand);
}
.nav-item.active {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 600;
}
.topbar-right {
  display: flex;
  align-items: center;
}
.el-main {
  background: var(--bg);
  /* 底部让出 iPad 横屏的 home indicator（--sab），桌面为 0 不受影响 */
  padding: 24px 28px calc(24px + var(--sab, 0px));
}
.main-inner {
  max-width: var(--page-max);
  margin: 0 auto;
}
/* 手机端：顶部让出状态栏（--sat），底部让出「底部导航 60px + 系统手势条 --sab」 */
.el-main.has-bottom-nav {
  padding: calc(var(--sat, 0px) + 16px) 14px calc(84px + var(--sab, 0px));
}
/* 状态栏保持原生透明：不再覆盖磨砂层，页面渐变直接延伸到状态栏后。
   内容仍通过 --sat 避让，不会与系统图标重叠。 */
/* 手机端悬浮胶囊菜单：参考 AmcdHub，居中悬浮、左右留白、磨砂描边 */
.bottom-nav {
  --tabbar-h: 60px;
  position: fixed;
  left: 50%;
  bottom: calc(10px + var(--sab, env(safe-area-inset-bottom, 0px)));
  transform: translateX(-50%);
  width: max-content;
  max-width: calc(100vw - 24px);
  height: var(--tabbar-h);
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 4px 6px;
  border-radius: 999px;
  border: 1px solid var(--glass-border, rgba(255, 255, 255, 0.55));
  visibility: visible;
  isolation: isolate;
  z-index: 20;
  transition: transform 0.28s cubic-bezier(0.4, 0, 0.2, 1), visibility 0s;
}
/* 独立磨砂层：避免 WebView 里 opacity 动画让 backdrop-filter 失效 */
.bottom-nav::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: rgba(255, 255, 255, 0.42);
  background: color-mix(in srgb, var(--surface) 42%, transparent);
  -webkit-backdrop-filter: blur(22px) saturate(180%);
  backdrop-filter: blur(22px) saturate(180%);
  pointer-events: none;
  z-index: 0;
}
.bottom-nav > * {
  position: relative;
  z-index: 1;
}
.bottom-nav.hidden {
  transform: translateX(-50%) translateY(calc(100% + 24px));
  visibility: hidden;
  pointer-events: none;
  transition: transform 0.28s cubic-bezier(0.4, 0, 0.2, 1), visibility 0s linear 0.28s;
}
.bottom-item {
  flex: 0 0 auto;
  min-width: 56px;
  height: 48px;
  padding: 4px 6px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.1;
  white-space: nowrap;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: color 0.18s ease, background 0.18s ease;
}
.bottom-item.active {
  color: var(--brand);
  font-weight: 600;
  background: transparent;
}

/* 返回顶部：固定右下角，与页面卡片同款毛玻璃；手机端上移避开底部导航 */
.back-top {
  position: fixed;
  right: 24px;
  bottom: 28px;
  z-index: 25;
  width: 44px;
  height: 44px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.7);
  background: rgba(255, 255, 255, 0.55);
  -webkit-backdrop-filter: blur(14px) saturate(160%);
  backdrop-filter: blur(14px) saturate(160%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 8px 22px rgba(80, 70, 160, 0.18);
  color: var(--brand, #3b6cff);
  cursor: pointer;
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.back-top:hover {
  transform: translateY(-2px);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 12px 26px rgba(80, 70, 160, 0.24);
}
.back-top:active {
  transform: scale(0.94);
}
@media (max-width: 768px) {
  .back-top {
    right: 14px;
    /* 让开手机端底部导航（60px）+ 系统手势条 */
    bottom: calc(84px + var(--sab, 0px));
  }
}
</style>

<template>
  <el-container class="layout">
    <!-- 桌面端顶部导航：语文听写 / 英语听写 + 右上角设置图标 -->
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
      <div class="main-inner page-enter" :key="routeKey">
        <router-view />
      </div>
    </el-main>

    <!-- 手机端底部导航栏 -->
    <nav v-if="isMobile" class="bottom-nav" :class="{ hidden: bottomHidden || modalOpen }">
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
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Notebook, Reading, Setting } from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const routeKey = computed(() => route.path)

import { useIsMobile } from '../utils/breakpoints'
const isMobile = useIsMobile()

// 手机端：向下滑动隐藏底部菜单，向上滑动显示
// 用触摸手势方向判断（而非 window.scroll 事件），避免浏览器地址栏
// 收起/展开造成的 scrollY 抖动误触发显隐。
const bottomHidden = ref(false)
// 全屏弹窗（如听写批改）打开时强制隐藏底部导航，避免遮挡内容
const modalOpen = ref(false)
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
onMounted(() => {
  window.addEventListener('touchstart', onTouchStart, { passive: true })
  window.addEventListener('touchmove', onTouchMove, { passive: true })
  window.addEventListener('touchend', onTouchEnd, { passive: true })
  window.addEventListener('scroll', onScrollTop, { passive: true })
  window.addEventListener('slhub:modal-open', onModalOpen)
  window.addEventListener('slhub:modal-close', onModalClose)
})
onUnmounted(() => {
  window.removeEventListener('touchstart', onTouchStart)
  window.removeEventListener('touchmove', onTouchMove)
  window.removeEventListener('touchend', onTouchEnd)
  window.removeEventListener('scroll', onScrollTop)
  window.removeEventListener('slhub:modal-open', onModalOpen)
  window.removeEventListener('slhub:modal-close', onModalClose)
})

const navItems = [
  { path: '/chinese/dictation', label: '语文听写', icon: Notebook },
  { path: '/english/dictation', label: '英语听写', icon: Reading },
]
const bottomItems = [
  ...navItems,
  { path: '/setting', label: '设置', icon: Setting },
]

// 顶层模块判定：语文/英语/设置
function isActive(path) {
  if (path === '/setting') return route.meta.module === 'setting'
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
  position: sticky;
  top: 0;
  z-index: 10;
}
/* 手机端：顶部导航也显示，沉浸到状态栏后面 */
@media (max-width: 768px) {
  .topbar {
    padding-top: env(safe-area-inset-top);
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
  padding: 24px 28px;
}
.main-inner {
  max-width: var(--page-max);
  margin: 0 auto;
}
/* 手机端：底部导航 + 内容留白 */
.el-main.has-bottom-nav {
  padding: 16px 14px 84px;
}
.bottom-nav {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: 60px;
  display: flex;
  /* 磨砂透明：半透明背景 + 背景模糊，透出下层渐变/内容 */
  background: rgba(255, 255, 255, 0.55);
  -webkit-backdrop-filter: blur(14px) saturate(160%);
  backdrop-filter: blur(14px) saturate(160%);
  border-top: 1px solid rgba(255, 255, 255, 0.6);
  padding-bottom: env(safe-area-inset-bottom);
  z-index: 20;
  transition: transform 0.28s ease;
}
.bottom-nav.hidden {
  transform: translateY(100%);
}
.bottom-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: color 0.18s ease;
}
.bottom-item.active {
  color: var(--brand);
  font-weight: 600;
}
</style>

<template>
  <!-- 启动时先确认登录态：启用访问密码且未登录时显示登录页，避免业务页面先闪出来 -->
  <div v-if="checking" class="auth-boot">
    <div class="auth-boot__spinner" />
  </div>
  <!-- 浏览器：显示网页登录页 -->
  <LoginGate v-else-if="needLogin && !isApp" @success="needLogin = false" />
  <!-- APK：密码在原生「连接设置」里与地址一起填写，这里只做引导，不再显示密码输入框 -->
  <div v-else-if="needLogin" class="app-auth">
    <div class="app-auth__card">
      <p class="app-auth__title">需要重新登录</p>
      <p class="app-auth__tip">
        访问密码已变更或登录已过期，请在 APP 的「连接设置」里重新填写服务器地址与访问密码。
      </p>
      <el-button type="primary" @click="openAppSettings">打开连接设置</el-button>
    </div>
  </div>
  <router-view v-else />
</template>

<script setup>
// 根组件：承载路由出口 + 访问密码登录拦截
import { ref, onMounted, onUnmounted } from 'vue'
import LoginGate from '@/components/LoginGate.vue'
import authApi from '@/api/auth'

const checking = ref(true)
const needLogin = ref(false)
// 是否运行在 SLHub APK 壳里（原生桥存在）：APK 的密码在连接页与地址一起填写，
// 网页不再显示密码登录框，避免出现「两个登录入口」
const isApp =
  typeof window !== 'undefined' &&
  !!(window.SLHubAndroid && typeof window.SLHubAndroid.openServerSettings === 'function')

function openAppSettings() {
  try {
    window.SLHubAndroid?.openServerSettings?.()
  } catch (e) {
    if (import.meta.env.DEV) console.warn('[SLHub] openServerSettings failed', e)
  }
}

async function checkAuth() {
  try {
    const res = await authApi.status()
    needLogin.value = !!res?.enabled && !res?.authed
  } catch {
    // 状态接口异常时不拦截，避免把用户挡在门外
    needLogin.value = false
  } finally {
    checking.value = false
  }
}

// 业务接口返回 401（密码被修改 / Cookie 过期）时回到登录页
function onUnauthorized() {
  needLogin.value = true
}

onMounted(() => {
  checkAuth()
  window.addEventListener('slhub:unauthorized', onUnauthorized)
})

onUnmounted(() => {
  window.removeEventListener('slhub:unauthorized', onUnauthorized)
})
</script>

<style>
html,
body,
#app {
  margin: 0;
  padding: 0;
  height: 100%;
  font-family: 'Helvetica Neue', Helvetica, 'PingFang SC', 'Microsoft YaHei', sans-serif;
  color: var(--text);
  background: var(--bg);
}
* {
  box-sizing: border-box;
}

/* 手机端：页面背景延伸到状态栏后面。
   安全区只在 Layout 的 .el-main 上处理（见 Layout.vue），body 不加内边距，
   这样背景铺满到状态栏后面，滚动时内容也会从顶部磨砂条下方穿过。 */
@media (max-width: 768px) {
  html {
    background: var(--bg);
  }
}

/* 启动时校验登录态的过渡页（避免业务页面闪一下再被登录页盖住） */
.auth-boot {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg);
}
.auth-boot__spinner {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 3px solid rgba(76, 110, 245, 0.2);
  border-top-color: #4c6ef5;
  animation: auth-boot-spin 0.8s linear infinite;
}
@keyframes auth-boot-spin {
  to {
    transform: rotate(360deg);
  }
}

/* APK：登录态失效时的引导页（不提供网页密码框，密码在原生「连接设置」填写） */
.app-auth {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--bg);
}
.app-auth__card {
  width: 100%;
  max-width: 320px;
  padding: 24px 20px;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 14px 40px rgba(51, 78, 160, 0.14);
  text-align: center;
}
.app-auth__title {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 600;
  color: #1f2329;
}
.app-auth__tip {
  margin: 0 0 18px;
  font-size: 13px;
  line-height: 1.7;
  color: #6b7280;
}
.app-auth__card .el-button {
  width: 100%;
  border-radius: 12px;
}
</style>

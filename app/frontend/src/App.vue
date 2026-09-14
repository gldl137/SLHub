<template>
  <router-view />
</template>

<script setup>
// 根组件：仅承载路由出口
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

/* 手机端：页面背景延伸到状态栏后面，内容区用 safe-area-inset-top 避开状态栏 */
@media (max-width: 768px) {
  html {
    background: var(--bg);
  }
  body {
    padding-top: env(safe-area-inset-top);
  }
  .layout .el-main.has-bottom-nav {
    padding-top: calc(env(safe-area-inset-top) + 16px);
  }
}
</style>

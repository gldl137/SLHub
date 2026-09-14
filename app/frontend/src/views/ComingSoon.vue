<template>
  <div class="coming-soon">
    <el-result
      icon="info"
      :title="`「${title}」开发中`"
      sub-title="该模块正在开发中，敬请期待。"
    />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const title = computed(() => route.meta.title || '该')
</script>

<style scoped>
.coming-soon {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 60vh;
}
</style>

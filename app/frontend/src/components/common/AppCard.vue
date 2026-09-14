<template>
  <div class="app-card" :class="{ hover }" @click="emit('click', $event)">
    <slot />
  </div>
</template>

<script setup>
defineProps({
  hover: { type: Boolean, default: true },
})
const emit = defineEmits(['click'])
</script>

<style scoped>
.app-card {
  background: var(--surface);
  border-radius: var(--radius);
  box-shadow: var(--shadow-card);
  padding: 20px;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.app-card.hover:hover {
  transform: translateY(-4px);
  box-shadow: var(--shadow-hover);
}
</style>

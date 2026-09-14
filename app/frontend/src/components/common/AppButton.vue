<template>
  <el-button
    :type="type"
    :round="round"
    :icon="icon"
    :disabled="disabled"
    :size="size"
    @click="emit('click', $event)"
  >
    <slot />
  </el-button>
</template>

<script setup>
defineProps({
  type: { type: String, default: 'primary' },
  round: { type: Boolean, default: true },
  icon: { type: [String, Object], default: '' },
  disabled: { type: Boolean, default: false },
  size: { type: String, default: 'default' },
})
const emit = defineEmits(['click'])
</script>

<template>
  <el-dialog
    v-model="visible"
    class="wbe-dialog"
    modal-class="wbe-overlay"
    title="导出词库"
    width="min(620px, 92vw)"
    align-center
    append-to-body
  >
    <div class="wbe-body">
      <section class="wbe-block">
        <div class="wbe-head">
          <span class="wbe-title">给 AI 的提示词</span>
          <el-button text size="small" @click="copyPrompt">{{ copied ? '已复制' : '复制提示词' }}</el-button>
        </div>
        <pre class="wbe-pre wbe-prompt">{{ prompt }}</pre>
      </section>

    </div>

    <template #footer>
      <div class="wbe-footer">
        <span class="wbe-summary">
          {{ hasUnits ? `当前共 ${unitCount} 个卡片，可导出全部词语` : '当前还没有可导出的卡片' }}
        </span>
        <div class="wbe-actions">
          <el-button @click="visible = false">取消</el-button>
          <el-button @click="emit('export-template')">导出模板</el-button>
          <el-button
            type="primary"
            :disabled="!hasUnits"
            :loading="loading"
            @click="emit('export-all')"
          >
            导出全部
          </el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
/**
 * 导出弹窗：不再多选，直接两个动作——
 *   导出全部：把当前菜单（语文）所有卡片的词语合并成一个 txt；
 *   导出模板：只下载格式模板，拿去让 AI 按同样格式生成新词库。
 * 弹窗里给出可直接复制的 AI 提示词。
 */
import { computed, ref } from 'vue'
import { WORD_BANK_PROMPT, WORD_BANK_PROMPT_EN } from '@/utils/wordbank-text'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  hasUnits: { type: Boolean, default: false },
  unitCount: { type: Number, default: 0 },
  // 科目：提示词都是中文，只有「格式示例」里的词语按科目换成英文单词
  subject: { type: String, default: 'chinese' },
})
const emit = defineEmits(['update:modelValue', 'export-all', 'export-template'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

// 提示词随科目切换：正文都是中文，只有示例模板里的词语是英文单词
const prompt = computed(() => (props.subject === 'english' ? WORD_BANK_PROMPT_EN : WORD_BANK_PROMPT))
const copied = ref(false)

async function copyPrompt() {
  const text = prompt.value
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      // 兼容非安全上下文（http 访问）
      const area = document.createElement('textarea')
      area.value = text
      area.style.position = 'fixed'
      area.style.opacity = '0'
      document.body.appendChild(area)
      area.select()
      document.execCommand('copy')
      document.body.removeChild(area)
    }
    copied.value = true
    setTimeout(() => { copied.value = false }, 1500)
  } catch {
    copied.value = false
  }
}
</script>

<style scoped>
.wbe-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.wbe-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.wbe-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.wbe-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}
.wbe-pre {
  margin: 0;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg);
  color: var(--text);
  font-size: 12px;
  line-height: 1.7;
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  white-space: pre-wrap;
  word-break: break-word;
}
/* 提示词高度跟随内容；只有撑不下时由弹窗主体滚动，避免顶出屏幕 */
.wbe-prompt {
  max-height: none;
  overflow: visible;
}
/* 弹窗整体高度不超过视口：标题栏 / 底部按钮固定，中间内容区自适应并滚动 */
.wbe-dialog {
  display: flex;
  flex-direction: column;
  max-height: 88vh;
}
.wbe-dialog :deep(.el-dialog__header) {
  flex: none;
}
.wbe-dialog :deep(.el-dialog__body) {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.wbe-dialog :deep(.el-dialog__footer) {
  flex: none;
}
.wbe-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.wbe-summary {
  font-size: 12px;
  color: var(--text-secondary);
}
.wbe-actions {
  display: flex;
  gap: 8px;
}
@media (max-width: 768px) {
  /* 手机端：提示词框自己上下滚动，长提示词也不会把弹窗撑高 */
  .wbe-prompt {
    max-height: 38vh;
    max-height: 38dvh;
    overflow-y: auto;
    overscroll-behavior: contain;
    -webkit-overflow-scrolling: touch;
  }
  .wbe-footer {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  .wbe-summary {
    text-align: center;
  }
  .wbe-actions {
    justify-content: stretch;
  }
  .wbe-actions :deep(.el-button) {
    flex: 1 1 0;
    min-width: 0;
    margin-left: 0;
  }
}
</style>

<!-- 遮罩层渲染在 body 下，只有全局样式能命中：手机端按安全区留白，确保不盖住状态栏 -->
<style>
@media (max-width: 768px) {
  .wbe-overlay .el-overlay-dialog {
    display: flex;
    align-items: center;
    justify-content: center;
    /* 顶部让出状态栏（--sat），底部让出手势条（--sab），中间才是可用高度 */
    padding: calc(var(--sat, 0px) + 10px) 12px calc(var(--sab, 0px) + 10px);
    box-sizing: border-box;
  }
  .wbe-overlay .el-dialog.wbe-dialog {
    max-height: 100%;
    /* dvh 兜底：即使百分比算不出高度，也严格限制在「视口 − 上下安全区」内 */
    max-height: calc(100vh - var(--sat, 0px) - var(--sab, 0px) - 20px);
    max-height: calc(100dvh - var(--sat, 0px) - var(--sab, 0px) - 20px);
    margin: 0;
  }
}
</style>

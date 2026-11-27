<template>
  <el-dialog
    v-model="visible"
    title="导入词库"
    width="min(420px, 92vw)"
    align-center
    append-to-body
  >
    <input
      ref="fileInput"
      type="file"
      accept=".txt,text/plain,application/octet-stream"
      class="wbi-hidden"
      @change="onFileChange"
    />
    <p v-if="errorMsg" class="wbi-error">{{ errorMsg }}</p>

    <template #footer>
      <div class="wbi-actions">
        <el-button class="wbi-btn" type="primary" :icon="FolderOpened" :loading="loading" @click="pickFile">
          选择
        </el-button>
        <el-button class="wbi-btn" @click="visible = false">取消</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
/**
 * 词库导入弹窗：只认 .txt（导出即为该格式），选完文件立即导入。
 * 弹窗里不放任何提示文案，底部只有「选择 txt 文件 / 取消」两个并排按钮；
 * 科目跟随当前菜单，文件里不写；解析与去重全部在内存完成，不落任何临时文件。
 */
import { computed, ref, watch } from 'vue'
import { FolderOpened } from '@element-plus/icons-vue'
import { readTextFile } from '@/utils/download'
import { parseWordbankText, parseWordbankJson, dedupeUnitsWords } from '@/utils/wordbank-text'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  menuName: { type: String, default: '语文听写' },
  subject: { type: String, default: 'chinese' },
  // 文件里没有年级/单元时的兜底落点
  fallbackGrade: { type: String, default: '' },
  fallbackUnit: { type: String, default: '未命名单元' },
})
const emit = defineEmits(['update:modelValue', 'import'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const errorMsg = ref('')
const fileInput = ref(null)

function pickFile() {
  fileInput.value?.click()
}

/** 去重：同一单元内、以及同一年级里跨单元重复的词语只保留第一条 */
function applyDedupe(list) {
  return dedupeUnitsWords(list).units
}

function submit(units) {
  if (!units?.length) {
    errorMsg.value = '文件里的词语全部重复，没有可导入的内容'
    return
  }
  emit('import', { units })
}

async function onFileChange(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  errorMsg.value = ''
  if (!file) return
  if (!/\.txt$/i.test(file.name)) {
    errorMsg.value = '只能导入 .txt 文件'
    return
  }

  let text
  try {
    text = await readTextFile(file)
  } catch (e) {
    errorMsg.value = e?.message || '文件读取失败'
    return
  }

  try {
    // 1) 纯文本格式（导出即为该格式）
    const { units: parsedUnits, orphanWords, hasHeader } = parseWordbankText(text, props.subject)
    if (parsedUnits.length) {
      if (parsedUnits.some((u) => !u.grade)) {
        errorMsg.value = '文件缺少「年级；」行，请在每个单元前补两行，如「年级；三年级上册」「名称；第一单元」'
        return
      }
      // 补齐缺失的单元名（只有年级行的情况）
      submit(applyDedupe(parsedUnits.map((u) => ({ ...u, unit: u.unit || '未命名单元' }))))
      return
    }
    // 2) 旧版 JSON 内容（后缀已是 .txt 时的兜底）
    const jsonUnits = parseWordbankJson(text)
    if (jsonUnits?.length) {
      const list = jsonUnits.map((u) => ({
        ...u,
        words: u.words.filter((w) => (typeof w === 'string' ? w.trim() : w?.word)),
      }))
      submit(applyDedupe(list))
      return
    }
    // 3) 只有词语、没有年级/单元 -> 落到当前选中位置
    if (orphanWords.length || !hasHeader) {
      if (!orphanWords.length) {
        errorMsg.value = '文件里没有解析到词语，请检查格式'
        return
      }
      submit(applyDedupe([{ grade: props.fallbackGrade, unit: props.fallbackUnit, words: orphanWords }]))
      return
    }
    errorMsg.value = '文件里没有解析到词语，请检查格式'
  } catch (e) {
    errorMsg.value = e?.message || '文件解析失败'
  }
}

watch(visible, (v) => {
  if (v) errorMsg.value = ''
})
</script>

<style scoped>
.wbi-hidden {
  display: none;
}
.wbi-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: 100%;
}
/* 两个按钮等分弹窗宽度，随弹窗宽度自适应（手机端也不会挤） */
.wbi-actions .wbi-btn {
  flex: 1 1 0;
  min-width: 0;
  margin-left: 0;
}
.wbi-actions .wbi-btn :deep(span) {
  white-space: nowrap;
}
.wbi-error {
  margin: 0;
  font-size: 13px;
  color: #f56c6c;
}
</style>

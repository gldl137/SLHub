<template>
  <el-dialog
    v-model="visible"
    width="640px"
    align-center
    append-to-body
    :show-close="false"
    class="add-word-dialog"
    @open="onOpen"
    @closed="onClosed"
  >
    <template #header>
      <div class="add-word-header">
        <span class="add-word-title">{{ subject === 'english' ? '添加单词' : '添加词语 / 句子' }}</span>
        <button class="add-word-close" type="button" aria-label="关闭" @click="visible = false">✕</button>
      </div>
    </template>
    <div v-loading="loading" class="add-form">
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="年级" prop="grade" required>
          <el-select
            v-model="form.grade"
            placeholder="选择或输入年级"
            clearable
            filterable
            allow-create
            default-first-option
            style="width: 100%"
          >
            <el-option
              v-for="g in gradeOptions"
              :key="g.id"
              :label="g.name"
              :value="g.id"
            >
              <span class="opt-name">{{ g.name }}</span>
            </el-option>
          </el-select>
        </el-form-item>

        <el-form-item
          label="名称"
          prop="newName"
          :rules="[{ required: true, message: '请输入名称', trigger: 'blur' }]"
        >
          <el-input
            v-model="form.newName"
            placeholder="名称（如：第二单元），系统自动分配编号 Y0002"
            clearable
            style="width: 100%"
          />
        </el-form-item>

        <div class="word-head-row">
          <span class="word-head-label">词语 / 句子<i class="word-req">*</i></span>
          <div class="word-head-actions">
            <el-button
              class="word-label-ocr"
              size="small"
              type="success"
              :icon="Upload"
              :loading="ocrLoading"
              @click="ocrFileInput?.click()"
            >导入图片</el-button>
            <input
              ref="ocrFileInput"
              type="file"
              accept="image/png,image/jpeg,image/jpg,image/webp"
              style="display: none"
              @change="onOcrFileChange"
            />
            <el-button
              class="word-clear-btn"
              size="small"
              type="danger"
              :icon="Delete"
              @click="clearWord"
            >清空</el-button>
          </div>
        </div>
        <el-form-item prop="word" required style="margin-top: 8px">
          <el-input
            v-model="form.word"
            type="textarea"
            :autosize="{ minRows: 4, maxRows: 20 }"
            :placeholder="wordPlaceholder"
            maxlength="500"
            show-word-limit
            @input="onWordInput"
            @keydown.enter.ctrl.prevent="submit"
          />
        </el-form-item>

      </el-form>
    </div>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">添加</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Upload, Delete } from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'

// 年级预置选项：一年级上学期 ~ 高中三年级下学期
const GRADE_PRESET = (() => {
  const result = []
  const groups = [
    ['一年级', '二年级', '三年级', '四年级', '五年级', '六年级'], // 小学
    ['初一', '初二', '初三'], // 初中
    ['高一', '高二', '高三'], // 高中
  ]
  for (const prefixes of groups) {
    for (const p of prefixes) {
      for (const term of ['上学期', '下学期']) {
        result.push(`${p}${term}`)
      }
    }
  }
  return result
})()

// 单元预置标题：第一单元 ~ 第二十单元
const props = defineProps({
  modelValue: { type: Boolean, default: false },
  subject: { type: String, default: 'chinese' },
})

// 记住上次选择的年级（按学科分别保存），打开弹窗时自动填选
function lastGradeKey() {
  return `addword_last_grade_${props.subject}`
}
function getLastGrade() {
  try {
    return localStorage.getItem(lastGradeKey()) || ''
  } catch {
    return ''
  }
}
function saveLastGrade(grade) {
  try {
    if (grade) localStorage.setItem(lastGradeKey(), grade)
  } catch {
    /* ignore */
  }
}
const emit = defineEmits(['update:modelValue', 'added'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const loading = ref(false)
const submitting = ref(false)
const gradeOptions = ref([])
const formRef = ref()
const ocrLoading = ref(false)
const ocrFileInput = ref(null)

const form = reactive({
  grade: '',
  newName: '', // 新建单元的名称
  word: '',
})

const rules = {
  grade: [{ required: true, message: '请选择年级', trigger: 'change' }],
  unit: [{ required: true, message: '请输入名称', trigger: 'blur' }],
  word: [{ required: true, validator: (_rule, _val, cb) => {
    if (!splitWords(form.word).length) cb(new Error('请输入词语 / 句子'))
    else cb()
  }, trigger: 'blur' }],
}

// 词语输入框提示：按科目给出示例，说明分隔符与「词语：注释」写法
// 注意：空格不是分隔符（含空格的内容整体算一个词语），故提示中不提空格
const wordPlaceholder = computed(() => {
  if (props.subject === 'english') {
    return [
      '一行一个，格式：单词：注释（中间用冒号隔开）',
      '例：',
      'price：n.价格',
      'apple：n.苹果',
      'beautiful：adj.美丽的',
    ].join('\n')
  }
  return [
    '一行一个，格式：词语：注释（中间用冒号隔开）',
    '例：',
    '葡萄：一种酸甜可口的水果',
    '蜿蜒：弯弯曲曲地延伸的样子',
    '春眠不觉晓：春天的早晨不知不觉天就亮了',
  ].join('\n')
})

// 词语分隔规则：
// - 换行、顿号、中文逗号、英文逗号 为"词语分隔符"，用于区分多个词语；
// - 分号 ; ； 不再是分隔符；
// - 空格不再作为分隔符，含空格的内容整体算一个词语（如 "the USA"、"USA PR"）；
// - 中英文均支持用 "词语：注释" 或 "词语；注释"（：= ； 均可）声明注释，
//   注释直接存入表格的「注释」列。
// 例：
//   the USA\nUSA PR\nChina Asia          => 3 个词语：the USA / USA PR / China Asia
//   蜿蜒：弯弯曲曲，延伸的样子          => 1 个词语，注释「弯弯曲曲，延伸的样子」（注释内逗号不切分）
//   苹果、香蕉                         => 2 个词语（无冒号的行按顿号/逗号切分）
function splitWords(text) {
  const result = []
  const lines = (text || '')
    .split(/\n+/)
    .map((s) => s.trim())
    .filter(Boolean)
  // 把一段文本解析成词语（：/ ； 之后为注释）
  function pushSeg(seg) {
    const m = seg.match(/^(.+?)[：;；](.+)$/)
    if (m) {
      const word = m[1].trim()
      const translation = m[2].trim()
      if (word) result.push({ word, translation })
    } else {
      result.push({ word: seg })
    }
  }
  for (const line of lines) {
    // 含注释分隔符的行：整体作为一个词语，避免注释内部的顿号/逗号被误切成多个词
    if (/[：;；]/.test(line)) {
      pushSeg(line)
      continue
    }
    // 不含注释分隔符的行：按顿号/逗号切分为多个词语
    for (const seg of line.split(/[、，,]+/).map((s) => s.trim()).filter(Boolean)) {
      pushSeg(seg)
    }
  }
  return result
}

function onWordInput(val) {
  form.word = val
}

function clearWord() {
  form.word = ''
  formRef.value?.clearValidate('word')
}

// 导入图片：调用 OCR 接口识别为词语列表，合并到词语输入框（用户确认后点添加才入库）
async function onOcrFileChange(e) {
  const file = e?.target?.files?.[0]
  // 重置 input，保证同一文件再次选择也能触发 change
  if (ocrFileInput.value) ocrFileInput.value.value = ''
  if (!file) return
  ocrLoading.value = true
  try {
    const res = await dictationApi.ocrImport(file)
    const words = res.words || []
    if (!words.length) {
      ElMessage.warning('未从图片中识别到词语，请手动输入或换一张更清晰的图片')
      return
    }
    // 与已有输入合并：原有文本按行 + 识别词，去重保序
    const existing = splitWords(form.word).map((x) => (typeof x === 'object' ? x.word : x))
    const merged = [...existing]
    for (const w of words) {
      if (!merged.includes(w)) merged.push(w)
    }
    form.word = merged.join('\n')
    ElMessage.success(`已识别 ${words.length} 个词语，请确认后点「添加」`)
  } catch (err) {
    const detail = err?.response?.data?.detail || err?.message || '请确认 OCR 服务可用'
    ElMessage.error('图片识别失败：' + detail)
  } finally {
    ocrLoading.value = false
  }
}

async function loadOptions() {
  loading.value = true
  try {
    const data = await dictationApi.listUnits()
    // 后端已存在的年级（含 count）
    const existing = (data[props.subject] || []).map((g) => ({
      id: g.id,
      name: g.name,
      count: g.count || 0,
    }))
    const existingIds = new Set(existing.map((g) => g.id))
    // 预置选项（无词，count=0），已存在的用已存在项覆盖以保留 count
    const preset = GRADE_PRESET.map((name) =>
      existingIds.has(name)
        ? existing.find((g) => g.id === name)
        : { id: name, name, count: 0 }
    )
    // 已存在但不在预置中的年份（如历史数据），补充到末尾
    const extra = existing.filter((g) => !GRADE_PRESET.includes(g.id))
    gradeOptions.value = [...preset, ...extra]
  } finally {
    loading.value = false
  }
}

async function onOpen() {
  await loadOptions()
  // 自动填选上次选择的年级（若仍存在选项中）
  if (!form.grade) {
    const last = getLastGrade()
    if (last && gradeOptions.value.some((g) => g.id === last)) {
      form.grade = last
    }
  }
}

function onClosed() {
  // 年级保留，下次打开自动填选上次选择；仅清空名称与词语输入
  form.newName = ''
  form.word = ''
  if (formRef.value) formRef.value.clearValidate()
}

async function submit() {
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  const list = splitWords(form.word)
  if (!list.length) {
    ElMessage.warning('请输入词语 / 句子')
    return
  }
  submitting.value = true
  try {
    // 永远是新建单元：传名称，后端按 id 自增生成 Y0002 等新文件
    await dictationApi.addWords({
      subject: props.subject,
      grade: form.grade,
      unit: form.newName.trim(),
      words: list.map((x) =>
        typeof x === 'object' ? { word: x.word, translation: x.translation || '' } : x
      ),
    })
    ElMessage.success(`成功添加 ${list.length} 个词语`)
    saveLastGrade(form.grade)
    emit('added')
    visible.value = false
  } catch (e) {
    ElMessage.error('添加失败：' + (e?.message || '请稍后再试'))
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.add-form {
  padding: 4px 2px;
}
/* 词语输入框由 el-input autosize 控制高度，自适应内容 */
.opt-name {
  flex: 1;
}
/* 词语/句子 标签行：标签居左，按钮组居右 */
.word-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.word-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.word-head-label {
  font-size: 14px;
  color: #606266;
}
.word-req {
  color: #f56c6c;
  font-style: normal;
  margin-left: 2px;
}
.word-label-ocr {
  margin-left: 0;
}
.word-clear-btn {
  margin-left: 0;
}

</style>

<!-- 弹窗全局样式：el-dialog append-to-body 挂到 body，scoped 无法命中 -->
<style>
.add-word-dialog {
  max-height: calc(100dvh - 10vh);
  min-height: 60vh;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(circle at 14% 24%, rgba(120, 110, 255, 0.42), transparent 46%),
    radial-gradient(circle at 86% 30%, rgba(255, 130, 200, 0.34), transparent 48%),
    radial-gradient(circle at 28% 86%, rgba(90, 200, 255, 0.32), transparent 50%),
    radial-gradient(circle at 72% 68%, rgba(255, 200, 120, 0.24), transparent 50%),
    linear-gradient(135deg, var(--bg-a, #8e9cf6) 0%, var(--bg-b, #a9c8ff) 50%, var(--bg-c, #e3b8f0) 100%) !important;
  border-radius: 16px;
  box-shadow: 0 20px 60px rgba(31, 41, 55, 0.25);
}
.add-word-dialog .el-dialog__body {
  background: transparent;
}
.add-word-dialog .el-overlay {
  background: transparent !important;
}
/* 自定义 header：标题居左，关闭按钮居右（与词语管理弹窗一致） */
.add-word-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.add-word-title {
  font-size: 16px;
  font-weight: 600;
  color: #111827;
}
.add-word-close {
  min-width: 44px;
  height: 32px;
  padding: 0 12px;
  margin-right: -6px;
  border: none;
  background: transparent;
  color: #111827;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  border-radius: 6px;
  transition: background 0.15s ease, color 0.15s ease;
}
.add-word-close:hover {
  background: rgba(0, 0, 0, 0.06);
  color: #111827;
}
.add-word-dialog .el-dialog__body {
  overflow-y: auto;
  flex: 1;
}
@media (max-width: 768px) {
  /* 手机端：添加单词弹窗全屏显示 */
  .add-word-dialog {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    margin: 0 !important;
    width: 100vw !important;
    max-width: 100vw !important;
    height: 100dvh !important;
    max-height: 100dvh !important;
    border-radius: 0 !important;
    display: flex;
    flex-direction: column;
    padding-top: env(safe-area-inset-top, 0);
    padding-bottom: env(safe-area-inset-bottom, 0);
  }
  .add-word-dialog .el-dialog__header {
    padding: 14px 16px 8px;
    margin-right: 0;
    flex: 0 0 auto;
    border-bottom: 1px solid rgba(255, 255, 255, 0.35);
  }
  .add-word-dialog .el-dialog__body {
    flex: 1 1 auto;
    min-height: 0;
    padding: 12px 16px 20px;
    overflow-y: auto;
  }
  /* footer 按钮在手机端水平并排 */
  .add-word-dialog .el-dialog__footer {
    display: flex;
    justify-content: flex-end;
    gap: 12px;
  }
  .add-word-dialog .el-dialog__footer .el-button {
    flex: 1 1 0;
    margin: 0;
  }
}
</style>

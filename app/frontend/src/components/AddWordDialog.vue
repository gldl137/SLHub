<template>
  <el-dialog
    v-model="visible"
    width="640px"
    align-center
    append-to-body
    :show-close="false"
    class="add-word-dialog glass-dialog"
    modal-class="glass-overlay"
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
          <!-- 高度由 CSS 撑满弹窗剩余空间（不用 autosize，避免内联 height 覆盖） -->
          <el-input
            v-model="form.word"
            class="word-textarea"
            type="textarea"
            resize="none"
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
import {
  parseWordbankInput,
  parseWordLines,
  formatWordLines,
  mergeWordRows,
  ocrResultToRows,
} from '@/utils/wordbank-text'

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

// 词语输入框提示：格式与「导入词库」完全一致（词语：拼音：释义），
// 但添加时年级和名称是手动选择/填写的，不需要在文本里写「年级；」「名称；」
const wordPlaceholder = computed(() => {
  if (props.subject === 'english') {
    return [
      '格式与导入一致，一行一个：单词：音标：词性.释义（音标可省略，释义须带词性）',
      '例：',
      'apple：/ˈæpl/：n.苹果',
      'beautiful：/ˈbjuːtɪfl/：adj.美丽的',
      'run：v.跑；奔跑',
    ].join('\n')
  }
  return [
    '格式与导入一致，一行一个：词语：拼音：释义（拼音、释义可省略）',
    '例：',
    '蔚蓝：wèi lán：像晴朗天空那样的颜色',
    '徘徊：pái huái：在一个地方来回地走',
    '崎岖：山路不平',
  ].join('\n')
})

// 词语解析：与词库导入共用同一套规则（见 utils/wordbank-text.js）
// - 一行一个，列之间用中文冒号「：」分隔，格式「词语：拼音/音标：释义」；
// - 拼音/音标、释义都可省略；两列时中文内容自动识别为释义；
// - 没有冒号的行仍支持用顿号/逗号一次输入多个词语；
// - 空格不是分隔符（"the USA" 整体算一个词语）。
function splitWords(text) {
  return parseWordLines(text, props.subject)
}

function onWordInput(val) {
  form.word = val
  // 支持直接粘贴整份导入模板：自动把「年级；」「名称；」填进对应控件
  const parsed = parseWordbankInput(val, props.subject)
  if (parsed.grade && !form.grade) form.grade = parsed.grade
  if (parsed.unit && !form.newName.trim()) form.newName = parsed.unit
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
    const res = await dictationApi.ocrImport(file, props.subject)
    // 识别结果统一成「词语：拼音/音标：释义」结构化行（与导入格式一致）
    const rows = ocrResultToRows(res, props.subject)
    if (!rows.length) {
      ElMessage.warning('未从图片中识别到词语，请手动输入或换一张更清晰的图片')
      return
    }
    // 与已有输入合并：按词语去重保序，再统一格式回填输入框
    const merged = mergeWordRows(splitWords(form.word), rows)
    form.word = formatWordLines(merged, props.subject)
    onWordInput(form.word)
    ElMessage.success(`已识别 ${rows.length} 个词语，请确认后点「添加」`)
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
    // 传名称给后端：本年级已有同名单元时直接并入该单元（不再重复建卡片），
    // 没有才新建 Y0002 等新单元
    // 词语按统一格式「词语：拼音/音标：释义」提交三列（拼音/音标留空则由后端生成）
    const res = await dictationApi.addWords({
      subject: props.subject,
      grade: form.grade,
      unit: form.newName.trim(),
      words: list.map((x) => {
        const row = { word: x.word, translation: x.translation || '' }
        if (props.subject === 'english') row.phonetic = x.phonetic || ''
        else row.pinyin = x.pinyin || ''
        return row
      }),
    })
    ElMessage.success(
      res?.merged_unit
        ? `成功添加 ${list.length} 个词语（本年级已有同名单元，已并入该单元）`
        : `成功添加 ${list.length} 个词语`,
    )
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
/* 词语输入框高度由弹窗剩余空间决定（见下方全局样式 .word-textarea） */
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
/* 外观走全局 .glass-dialog + .el-overlay.glass-overlay（styles/theme.css）：
   与首页 body.home-glass 同一套做法——渐变铺在视口级遮罩层，弹窗本体半透明磨砂，
   底部/安全区透出的都是同一块背景，不再是一整块不透明色。 */
.add-word-dialog {
  max-height: calc(100vh - 10vh);
  max-height: calc(100dvh - 10vh);
  min-height: 60vh;
  display: flex;
  flex-direction: column;
  border-radius: 16px;
}
.add-word-dialog .el-dialog__body {
  background: transparent;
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
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  /* 内边距不叠加到高度上，否则 flex 拉伸时会溢出、出现多余滚动条 */
  box-sizing: border-box;
}
/* ===== 词语输入框自适应弹窗高度 =====
   链路：dialog(body flex:1) → .add-form → .el-form → 最后一个 form-item → content → textarea，
   每一层都用 flex 传递高度，textarea 撑满剩余空间，弹窗变高/变矮时随之伸缩。 */
.add-word-dialog .add-form {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  padding: 0;
}
.add-word-dialog .add-form .el-form {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
/* 最后一个表单项（词语 / 句子）吃掉剩余高度 */
.add-word-dialog .add-form .el-form > .el-form-item:last-child {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
  margin-bottom: 0;
}
.add-word-dialog .add-form .el-form > .el-form-item:last-child .el-form-item__content {
  flex: 1 1 auto;
  min-height: 0;
  flex-direction: column;
  align-items: stretch;
}
.add-word-dialog .word-textarea.el-textarea {
  position: relative;
  flex: 1 1 auto;
  display: block;
  width: 100%;
  min-height: 120px;
}
/* 绝对定位填满容器：不依赖百分比高度解析，容器被 flex 拉多高就填多高 */
.add-word-dialog .word-textarea .el-textarea__inner {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100% !important;
  resize: none;
  box-sizing: border-box;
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
    /* 不用 100vh/100dvh 写死高度：WebView 里 dvh 可能小于实际可视高度，
       底部会露出一条与弹窗背景不同的浅色带（手势条区域看起来不透明）。
       改由 top/bottom 拉伸铺满，磨砂玻璃才能一直铺到手势条下面。 */
    height: auto !important;
    max-height: none !important;
    border-radius: 0 !important;
    display: flex;
    flex-direction: column;
    padding-top: var(--sat, 0px);
    padding-bottom: var(--sab, 0px);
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

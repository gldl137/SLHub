<template>
  <el-dialog
    v-model="visible"
    :show-close="false"
    width="900px"
    align-center
    append-to-body
    class="word-order-dialog glass-dialog"
    modal-class="word-order-overlay glass-overlay"
    @open="onOpen"
    @closed="onClosed"
  >
    <template #header>
      <div class="wo-dialog-header">
        <span class="wo-dialog-title">{{ title }}</span>
        <div class="wo-header-actions">
          <div class="wo-photo">
            <span v-if="hasImage" class="wo-photo-tag">听写照片</span>
            <template v-if="hasImage">
              <button
                type="button"
                class="wo-photo-btn"
                :disabled="uploading"
                @click="onPickImage"
              >重传</button>
              <button
                type="button"
                class="wo-photo-btn is-danger"
                :disabled="uploading"
                @click="onDeleteImage"
              >删除</button>
            </template>
            <button
              v-else
              type="button"
              class="wo-photo-btn is-primary"
              :disabled="uploading"
              @click="onPickImage"
            >上传图片</button>
            <input
              ref="fileInput"
              type="file"
              accept="image/*"
              hidden
              @change="onFileChange"
            />
          </div>
          <button class="wo-close" type="button" aria-label="关闭" @click="tryClose">关闭</button>
        </div>
      </div>
    </template>
    <!-- 桌面端：听写时间置于照片固定区之前，随内容一起滚动（与微信固定表头区分） -->
    <div v-if="!isCardMode && lastDictationTime" class="wo-meta wo-meta--scroll">
      <span class="wo-time">听写时间：{{ formatTime(lastDictationTime) }}</span>
    </div>

    <!-- 听写照片固定区：有照片时才显示（滚动记录卡片时保持不动，方便对照照片改对错） -->
    <div v-if="hasImage" class="wo-photo-sticky">
      <div class="wo-photo-fixed">
        <div class="wo-photo-fixed__bar">
          <button
            type="button"
            class="wo-zoom-btn"
            :disabled="photoZoom <= 1"
            title="缩小"
            @click="zoomOut"
          >−</button>
          <span class="wo-zoom-label">{{ photoZoom }}×</span>
          <button
            type="button"
            class="wo-zoom-btn"
            :disabled="photoZoom >= 4"
            title="放大"
            @click="zoomIn"
          >+</button>
          <span class="wo-zoom-hint">（仅调整显示大小，不影响记录）</span>
        </div>
        <div class="wo-photo-fixed__imgwrap">
          <img
            class="wo-photo-fixed__img"
            :src="imageContentUrl"
            alt="听写照片"
            :style="photoImgStyle"
            @click="previewVisible = true"
          />
        </div>
      </div>
    </div>

    <!-- 手机端：卡片形式 -->
    <div v-if="isCardMode" v-loading="loading" class="wo-cards">
      <div v-if="lastDictationTime" class="wo-meta wo-meta--scroll">
        <span class="wo-time">听写时间：{{ formatTime(lastDictationTime) }}</span>
      </div>
      <div v-if="!rows.length && !loading" class="wo-empty">该单元暂无词语</div>
      <div
        v-for="(row, idx) in rows"
        :key="row.id != null ? row.id : idx"
        class="wo-card glass-card"
      >
        <div class="wo-card__head">
          <span class="wo-card__idx">{{ idx + 1 }}</span>
          <span
            class="wo-card__title"
            :class="{ 'wo-word--playable': row.audio || row.data_url }"
            @click="playAudio(row)"
          >
            {{ row.word }}
          </span>
          <button
            type="button"
            class="wo-fav-btn"
            :class="{ 'is-fav': isFav(row) }"
            :title="isFav(row) ? '取消收藏' : '收藏该词语'"
            @click.stop="toggleFavorite(row)"
          >
            <el-icon><component :is="isFav(row) ? StarFilled : Star" /></el-icon>
          </button>
          <button
            type="button"
            class="wo-fav-btn wo-wordbook-btn"
            :class="{ 'is-in-wordbook': isWordInWordbooks(row, wordbookContext) }"
            title="加入单词本"
            @click.stop="openWordbookPicker(row)"
          >
            <el-icon><Collection /></el-icon>
          </button>
          <span class="wo-result-group">
            <span
              class="wo-result is-right"
              :class="{ 'is-active': wordResults[String(row.id)] === true }"
              title="写对了"
              @click="setResult(row.id, true)"
              @touchend.prevent.stop="setResult(row.id, true)"
            >✔</span>
            <span
              class="wo-result is-wrong"
              :class="{ 'is-active': wordResults[String(row.id)] === false }"
              title="写错了"
              @click="setResult(row.id, false)"
              @touchend.prevent.stop="setResult(row.id, false)"
            >✖</span>
          </span>
        </div>
        <div class="wo-card__sep" />
        <div class="wo-card__row">
          <span class="wo-card__label">{{ phoneticLabel }}</span>
          <div class="wo-card__content" :class="phoneticClass">{{ phoneticOf(row) || '—' }}</div>
        </div>
        <div class="wo-card__row">
          <span class="wo-card__label">注释</span>
          <div class="wo-card__content">{{ row.translation || '—' }}</div>
        </div>
      </div>
      <!-- 手机端汇总 -->
      <div v-if="rows.length" class="wo-summary" :class="summaryClass">
        {{ summaryText }}
      </div>
    </div>

    <!-- 桌面端：表格形式 -->
    <div v-else v-loading="loading" class="wo-wrap">
      <div v-if="!rows.length && !loading" class="wo-empty">该单元暂无词语</div>
      <el-table v-else :data="rows" border stripe empty-text="暂无词语" style="width: 100%">
        <el-table-column type="index" label="序列" width="70" align="center" />
        <el-table-column label="结果" width="100" align="center" header-align="center">
          <template #default="{ row }">
            <span class="wo-result-group">
              <span
                class="wo-result is-right"
                :class="{ 'is-active': wordResults[String(row.id)] === true }"
                title="写对了"
                @click="setResult(row.id, true)"
                @touchend.prevent.stop="setResult(row.id, true)"
              >✔</span>
              <span
                class="wo-result is-wrong"
                :class="{ 'is-active': wordResults[String(row.id)] === false }"
                title="写错了"
                @click="setResult(row.id, false)"
                @touchend.prevent.stop="setResult(row.id, false)"
              >✖</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="词语" :width="wordColWidth" align="left" header-align="left">
          <template #default="{ row }">
            <span
              class="wo-word"
              :class="{ 'wo-word--playable': row.audio || row.data_url }"
              @click="playAudio(row)"
            >
              {{ row.word }}
            </span>
          </template>
        </el-table-column>
        <el-table-column :label="phoneticLabel" :width="phoneticColWidth" header-align="center">
          <template #default="{ row }">
            <div class="wo-phonetic">{{ phoneticOf(row) || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="translation" label="注释" :min-width="transColWidth" header-align="center">
          <template #default="{ row }">
            <div class="wo-trans">{{ row.translation || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="88" align="center" header-align="center">
          <template #default="{ row }">
            <button
              type="button"
              class="wo-fav-btn"
              :class="{ 'is-fav': isFav(row) }"
              :title="isFav(row) ? '取消收藏' : '收藏该词语'"
              @click.stop="toggleFavorite(row)"
            >
              <el-icon><component :is="isFav(row) ? StarFilled : Star" /></el-icon>
            </button>
            <button
              type="button"
              class="wo-fav-btn wo-wordbook-btn"
              :class="{ 'is-in-wordbook': isWordInWordbooks(row, wordbookContext) }"
              title="加入单词本"
              @click.stop="openWordbookPicker(row)"
            >
              <el-icon><Collection /></el-icon>
            </button>
          </template>
        </el-table-column>
      </el-table>
      <!-- 桌面端汇总 -->
      <div v-if="rows.length" class="wo-summary" :class="summaryClass">
        {{ summaryText }}
      </div>
    </div>
  </el-dialog>

  <!-- 听写照片大图预览 -->
  <el-dialog
    v-model="previewVisible"
    title="听写照片"
    width="min(92vw, 720px)"
    align-center
    append-to-body
    class="wo-image-preview glass-dialog"
    modal-class="glass-overlay-clear"
  >
    <div class="wo-image-wrap">
      <img
        v-if="imageContentUrl"
        :src="imageContentUrl"
        alt="听写照片"
        class="wo-image"
        @click="previewVisible = false"
      />
    </div>
  </el-dialog>
  <WordbookPicker v-model="wordbookPickerOpen" :word="wordbookPickerWord" />
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { Star, StarFilled, Collection } from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'
import { favoriteIdsFor, syncFavorites, setFavorite } from '@/utils/favorites-store'
import { isWordInWordbooks, syncWordbookMembers } from '@/utils/wordbook-store'
import WordbookPicker from './WordbookPicker.vue'
import { BREAKPOINT_CARD_DIALOG } from '@/utils/breakpoints'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  subject: { type: String, default: 'chinese' },
  grade: { type: String, default: '' },
  unit: { type: String, default: '' },
  unitName: { type: String, default: '' },
  lastDictationTime: { type: String, default: '' },
  lastDictationWords: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'cleared'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const title = computed(() => `${props.unitName || props.unit} · 听写批改`)

// 语文显示"拼音"，英语显示"音标"
const phoneticLabel = computed(() =>
  props.subject === 'english' ? '音标' : '拼音'
)
function phoneticOf(row) {
  return props.subject === 'english' ? row.phonetic : row.pinyin
}
// 音标(英语)蓝色，拼音(语文)灰色，与编辑弹窗一致
const phoneticClass = computed(() =>
  props.subject === 'english' ? 'wo-card__content--phonetic' : 'wo-card__content--pinyin'
)

const loading = ref(false)
const rows = ref([])
const wordColWidth = ref(90)
const phoneticColWidth = ref(110)
const transColWidth = ref(280)

// 听写照片（拍照上传听写内容，存后端 data/Temp，随听写记录重置/删除一并清除）
const hasImage = ref(false)
const previewVisible = ref(false)
const uploading = ref(false)
const fileInput = ref(null)

// 听写照片单独缩放（仅调整固定区显示尺寸，不影响记录/词语管理页面与数据）
const photoZoom = ref(1)
const PHOTO_ZOOM_MIN = 1
const PHOTO_ZOOM_MAX = 4
const PHOTO_ZOOM_STEP = 0.5
function zoomIn() {
  photoZoom.value = Math.min(PHOTO_ZOOM_MAX, +(photoZoom.value + PHOTO_ZOOM_STEP).toFixed(2))
}
function zoomOut() {
  photoZoom.value = Math.max(PHOTO_ZOOM_MIN, +(photoZoom.value - PHOTO_ZOOM_STEP).toFixed(2))
}
const photoImgStyle = computed(() => ({
  // 相对固定视窗（.wo-photo-fixed__imgwrap）缩放：
  // 1× 时整图缩略显示；放大后图片超出视窗，可在视窗内左右/上下移动查看。
  // 视窗尺寸固定，故放大不会撑大固定区、不影响下方记录卡片。
  maxWidth: `${photoZoom.value * 100}%`,
  maxHeight: `${photoZoom.value * 100}%`,
}))

// 图片地址：优先用后端内联的 base64（绕开企业微信对非标端口图片子资源的拦截），兜底回退绝对路径外链
const imageContentUrl = ref('')

async function loadImage() {
  if (!props.subject || !props.grade || !props.unit) {
    hasImage.value = false
    return
  }
  imageContentUrl.value = ''
  try {
    const res = await dictationApi.getRecordImage(props.subject, props.grade, props.unit)
    hasImage.value = !!(res && res.exists)
    if (res && res.content_base64) {
      imageContentUrl.value = res.content_base64
    } else if (res && res.url) {
      // 兜底：微信里相对路径可能因网页容器 base 异常而解析失败，统一用绝对地址
      imageContentUrl.value = res.url.startsWith('/')
        ? window.location.origin + res.url
        : res.url
    }
  } catch {
    hasImage.value = false
  }
}

function onPickImage() {
  fileInput.value && fileInput.value.click()
}

async function onFileChange(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  if (!file.type.startsWith('image/')) {
    ElMessage.warning('请选择图片文件')
    return
  }
  if (file.size > 4 * 1024 * 1024) {
    ElMessage.warning('图片不能超过 4MB，请压缩后再上传（超过 4MB 在企业微信里无法显示）')
    return
  }
  uploading.value = true
  try {
    await dictationApi.uploadRecordImage(props.subject, props.grade, props.unit, file)
    hasImage.value = true
    ElMessage.success('图片上传成功')
  } catch {
    ElMessage.error('图片上传失败')
  } finally {
    uploading.value = false
  }
}

async function onDeleteImage() {
  try {
    await dictationApi.deleteRecordImage(props.subject, props.grade, props.unit)
    hasImage.value = false
    ElMessage.success('图片已删除')
  } catch {
    ElMessage.error('删除图片失败')
  }
}

// 手机端（窄屏）切换为卡片形式，参考编辑弹窗
const isCardMode = ref(false)
function checkCardMode() {
  if (typeof window === 'undefined') return
  isCardMode.value = window.innerWidth <= BREAKPOINT_CARD_DIALOG
}
onMounted(() => {
  checkCardMode()
  window.addEventListener('resize', checkCardMode)
})
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') window.removeEventListener('resize', checkCardMode)
  // 组件随路由切换被销毁（弹窗未走 onClosed）时兜底：停播 + 恢复底部导航
  stopAudio()
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('slhub:modal-close'))
})

function formatTime(t) {
  if (!t) return ''
  const iso = String(t).trim().replace(' ', 'T')
  const d = new Date(iso)
  if (isNaN(d.getTime())) return String(t).replace('T', ' ').slice(0, 19)
  const pad = (n) => String(n).padStart(2, '0')
  const date = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  const wd = weekdays[d.getDay()]
  return `${date} ${time} 周${wd}`
}

function measureText(text, fontSize) {
  if (!text) return 0
  let w = 0
  for (const ch of text) {
    w += /[一-鿿　-〿＀-￯]/.test(ch) ? fontSize : fontSize * 0.6
  }
  return w
}

async function fitColumns() {
  await nextTick()
  // 词语列与拼音/音标列按内容自适应，注释列弹性占满剩余空间（多余宽度都给注释）
  let wordMax = measureText('词语', 14)
  let phMax = measureText('音标/拼音', 14)
  for (const r of rows.value) {
    wordMax = Math.max(wordMax, measureText(r.word || '', 14))
    phMax = Math.max(phMax, measureText(r.phonetic || r.pinyin || '', 14))
  }
  wordColWidth.value = Math.min(220, Math.max(90, Math.ceil(wordMax) + 24))
  phoneticColWidth.value = Math.min(200, Math.max(80, Math.ceil(phMax) + 24))
  // 注释列不写死宽度，用 min-width 弹性占满，多余的列宽都给到它
  transColWidth.value = 280
}

async function fetchWords() {
  loading.value = true
  try {
    const res = await dictationApi.getWords(props.subject, props.grade, props.unit)
    const list = Array.isArray(res) ? res : (res.words || [])
    // 按"最近一次听写的词"（lastDictationWords，播放顺序）显示：
    // 正常听写只播了几个词，听写记录就只显示这几个词；不做"显示全部词"。
    const idList = props.lastDictationWords
    if (Array.isArray(idList) && idList.length) {
      const byId = new Map()
      list.forEach((w) => byId.set(w.id, w))
      let rowsById = idList.map((id) => byId.get(id)).filter(Boolean)
      // 兼容：历史数据可能存的是"原始下标"（旧版），若按 id 一个都没匹配上，退回按下标映射
      if (rowsById.length === 0) {
        const byIdx = new Map()
        list.forEach((w, i) => byIdx.set(i, w))
        rowsById = idList.map((i) => byIdx.get(i)).filter(Boolean)
      }
      rows.value = rowsById
    } else {
      // 未听写过：显示空白（不展示任何词）
      rows.value = []
    }
    await fitColumns()
  } finally {
    loading.value = false
  }
}

let currentAudio = null

// 停止当前逐词音频（关闭弹窗/卸载组件时调用，避免退出后仍在后台播放）
function stopAudio() {
  if (currentAudio) {
    try { currentAudio.pause() } catch (e) { /* noop */ }
    currentAudio = null
  }
}
// 词语音频的完整可访问地址（收藏入库时也用这个，保证收藏页能直接播放）
function audioUrlOf(row) {
  const audio = (row.audio || '').toString().trim()
  if (row.data_url) return row.data_url
  if (!audio) return ''
  if (audio.startsWith('http://') || audio.startsWith('https://') || audio.startsWith('/')) {
    // 后端返回的已是完整可访问路径（AUDIO_URL_PREFIX），直接用作 URL
    return audio
  }
  const base = import.meta.env.VITE_API_BASE || ''
  return `${base}/api/dictation/audio/${props.subject}/${props.grade}/${props.unit}/${encodeURIComponent(audio)}`
}

function playAudio(row) {
  const url = audioUrlOf(row)
  if (!url) return
  try {
    if (currentAudio) {
      try { currentAudio.pause() } catch (e) { /* noop */ }
    }
    const a = new Audio(url)
    currentAudio = a
    a.play().catch(() => ElMessage.warning('音频播放失败'))
  } catch (e) {
    ElMessage.warning('音频播放失败')
  }
}

// 收藏：与播放器/收藏页共享同一份状态，任一处增删这里立即同步
const favoriteIds = computed(() => favoriteIdsFor(props.subject, props.grade, props.unit))
const wordbookContext = computed(() => ({
  subject: props.subject,
  grade: props.grade,
  unit: props.unit,
}))
function isFav(row) {
  return row?.id != null && favoriteIds.value.has(Number(row.id))
}
function loadFavorites() {
  return syncFavorites(props.subject, props.grade, props.unit)
}
async function toggleFavorite(row) {
  if (row?.id == null) return
  const key = Number(row.id)
  const was = isFav(row)
  const set = favoriteIds.value
  if (was) set.delete(key)
  else set.add(key) // 乐观更新
  try {
    await setFavorite(
      {
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        word_id: row.id,
        word: row.word || '',
        pinyin: row.pinyin || '',
        phonetic: row.phonetic || '',
        translation: row.translation || '',
        audio: audioUrlOf(row),
      },
      !was
    )
    ElMessage.success(was ? '已取消收藏' : '已收藏，可在「收藏」页面查看')
  } catch {
    if (was) set.add(key)
    else set.delete(key)
    ElMessage.error('收藏操作失败，请重试')
  }
}

// 单词本：收藏按钮旁打开选择弹窗
const wordbookPickerOpen = ref(false)
const wordbookPickerWord = ref(null)
function openWordbookPicker(row) {
  if (!row || row.id == null) return
  wordbookPickerWord.value = {
    subject: props.subject,
    grade: props.grade,
    unit: props.unit,
    id: row.id,
    word: row.word || '',
    pinyin: row.pinyin || '',
    phonetic: row.phonetic || '',
    translation: row.translation || '',
    audio: audioUrlOf(row),
  }
  wordbookPickerOpen.value = true
}

// 逐词听写结果：{ word_id: true(写对) / false(写错) }
// 持久化在后端 dictation_stats.word_results 列，跨设备一致。
const wordResults = reactive({})

async function loadWordResults() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.getWordResults(props.subject, props.grade, props.unit)
    Object.keys(wordResults).forEach((k) => delete wordResults[k])
    if (res?.results && typeof res.results === 'object') {
      Object.assign(wordResults, res.results)
    }
  } catch {
    Object.keys(wordResults).forEach((k) => delete wordResults[k])
  }
}

// 点击结果图标：直接设为"写对(true)"/"写错(false)"，一次到位。
// 再次点击已选中的同一个图标则取消（回到未标记）。
function setResult(id, val) {
  if (id == null) return
  const key = String(id)
  if (wordResults[key] === val) {
    // 取消标记：从对象上彻底删除该 key（reactive 必触发重渲染）
    delete wordResults[key]
  } else {
    wordResults[key] = val
  }
  saveWordResults()
}

async function saveWordResults() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.saveWordResults({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      results: { ...wordResults },
      // 判定基数：本弹窗显示的词数（与"4/4"一致），传给后端作"全部正确"判定依据
      total: rows.value.length,
    })
    // 后端自动计算 check_status（全对=合格 / 有错=重听），同步到单元卡片。
    // 不在每次标记时弹提示——弹窗顶部已有实时汇总(全部正确/有 N 个写错)，
    // 每次点击就弹"有错误需要重听"会持续打扰用户。
    window.dispatchEvent(new CustomEvent('slhub:check-changed', { detail: {} }))
  } catch {
    ElMessage.error('保存听写结果失败')
  }
}

// 汇总：统计只针对"当前显示的这些词"（rows，即最近一次听写的词），
// 与列表口径一致；不能拿全单元历史 wordResults 直接统计，否则会出现
// "总共1，错1，对6"这类自相矛盾的计数。
const summaryState = computed(() => {
  const total = rows.value.length
  if (!total) return 'empty'
  const markedVals = rows.value
    .map((r) => wordResults[String(r.id)])
    .filter((v) => v === true || v === false)
  if (!markedVals.length) return 'empty'
  if (markedVals.length >= total && markedVals.every((v) => v === true)) return 'pass'
  if (markedVals.some((v) => v === false)) return 'fail'
  return 'partial'
})
const summaryText = computed(() => {
  const total = rows.value.length
  // 仅统计当前显示词的判定结果
  let wrong = 0
  let right = 0
  for (const r of rows.value) {
    const v = wordResults[String(r.id)]
    if (v === true) right++
    else if (v === false) wrong++
  }
  const marked = right + wrong
  // 正确率：基于"已标记"的词（写对/已标记数）计算；一个都没标记则为 0
  const accuracy = marked > 0 ? (right / marked) * 100 : 0
  const base = `总共 ${total}，错 ${wrong}，对 ${right}，正确率 ${accuracy.toFixed(1)}%`
  switch (summaryState.value) {
    case 'pass':
      return base
    case 'fail':
      return base
    case 'partial':
      return `${base}（已标记 ${marked}/${total}，请完成每个词的判定）`
    default:
      return `总共 ${total}，错 0，对 0，正确率 0.0%`
  }
})
const summaryClass = computed(() => ({
  'is-pass': summaryState.value === 'pass',
  'is-fail': summaryState.value === 'fail',
  'is-partial': summaryState.value === 'partial',
  'is-empty': summaryState.value === 'empty',
}))

function onOpen() {
  // 通知布局层：全屏弹窗打开，隐藏手机端底部导航，避免遮挡
  window.dispatchEvent(new CustomEvent('slhub:modal-open'))
  loadWordResults()
  loadFavorites()
  syncWordbookMembers(props.subject, props.grade, props.unit)
  fetchWords()
  loadImage()
}
// 直接关闭：不再强制要求全部标记。未判定词在关闭时已被实时写入数据库，
// 用户可随时关闭弹窗查看/检测，不影响已标记结果的保存。
function tryClose() {
  visible.value = false
}
function onClosed() {
  stopAudio()
  rows.value = []
  Object.keys(wordResults).forEach((k) => delete wordResults[k])
  hasImage.value = false
  previewVisible.value = false
  photoZoom.value = 1
  // 通知布局层：弹窗关闭，恢复手机端底部导航
  window.dispatchEvent(new CustomEvent('slhub:modal-close'))
}
</script>

<style scoped>
.wo-meta {
  margin-bottom: 12px;
  min-height: 18px;
}
/* 听写时间放在滚动内容顶部（非固定），随卡片一起滑动，
   与微信批改界面的固定表头做出区别 */
.wo-meta--scroll {
  margin-bottom: 12px;
  padding: 0 2px;
}
.wo-time {
  font-size: 13px;
  color: #111827;
}
/* 听写照片上传/查看/删除（位于弹窗头部、关闭按钮旁） */
.wo-photo {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.wo-photo-tag {
  font-size: 13px;
  font-weight: 600;
  color: #3b6cff;
}
.wo-photo-btn {
  min-width: 64px;
  height: 30px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px solid #dcdfe6;
  background: #fff;
  color: #606266;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  transition: all 0.15s ease;
}
.wo-photo-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.wo-photo-btn:hover:not(:disabled) {
  border-color: #c0c4cc;
}
.wo-photo-btn.is-primary {
  background: #3b6cff;
  border-color: #3b6cff;
  color: #fff;
}
.wo-photo-btn.is-primary:hover:not(:disabled) {
  background: #2f5ce6;
  border-color: #2f5ce6;
}
.wo-photo-btn.is-danger {
  color: #ef4444;
  border-color: #f3c6c6;
  background: #fff7f7;
}
.wo-photo-btn.is-danger:hover:not(:disabled) {
  background: #fdecec;
  border-color: #ef4444;
}
/* 自定义弹窗头部（标题 + 照片按钮组 + 关闭按钮） */
.wo-dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  flex-wrap: wrap;
}
.wo-header-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.wo-dialog-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--el-text-color-primary, #303133);
}
.wo-close {
  min-width: 44px;
  height: 32px;
  padding: 0 12px;
  margin-right: -6px;
  border: none;
  background: transparent;
  color: #111827;
  font-size: 15px;
  font-weight: 500;
  line-height: 1;
  cursor: pointer;
  border-radius: 6px;
  transition: background 0.15s ease, color 0.15s ease;
}
.wo-close:hover {
  background: rgba(0, 0, 0, 0.06);
  color: #111827;
}
.wo-wrap {
  padding: 2px;
  width: 100%;
  box-sizing: border-box;
}
.wo-empty {
  text-align: center;
  color: var(--text-secondary);
  font-size: 13px;
  padding: 24px 0;
}

/* 听写照片固定区：滚动记录卡片时保持不动，方便对照照片改对错 */
.wo-photo-sticky {
  position: sticky;
  top: 0;
  z-index: 5;
  /* 磨砂底，挡住下方滚动内容，避免文字穿透 */
  background: rgba(255, 255, 255, 0.72);
  -webkit-backdrop-filter: blur(8px) saturate(1.2);
  backdrop-filter: blur(8px) saturate(1.2);
  border: 1px solid rgba(255, 255, 255, 0.6);
  border-radius: 12px;
  margin-bottom: 14px;
  padding: 10px 12px;
  box-shadow: 0 4px 14px rgba(31, 41, 55, 0.08);
}
.wo-photo-fixed {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.wo-photo-fixed__bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.wo-zoom-btn {
  width: 28px;
  height: 28px;
  padding: 0;
  border-radius: 8px;
  border: 1px solid #dcdfe6;
  background: #fff;
  color: #303133;
  font-size: 18px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  transition: all 0.15s ease;
}
.wo-zoom-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.wo-zoom-btn:hover:not(:disabled) {
  border-color: #3b6cff;
  color: #3b6cff;
}
.wo-zoom-label {
  min-width: 30px;
  text-align: center;
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}
.wo-zoom-hint {
  font-size: 11px;
  color: #909399;
}
.wo-photo-fixed__imgwrap {
  /* 固定视窗：缩放只改变内部图片大小，视窗本身尺寸不变，
     故不会撑大顶部固定区、不影响下方记录卡片布局 */
  width: 100%;
  height: 170px;
  overflow: auto;
  border-radius: 8px;
  background: #f3f4f8;
  -webkit-overflow-scrolling: touch;
}
.wo-photo-fixed__img {
  width: auto;
  height: auto;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 6px;
  cursor: zoom-in;
  display: block;
}

/* 逐词结果：✔/✖ 两个图标并排，点哪个选哪个，一次到位
   注意：本弹窗使用 append-to-body，内容被 teleport 到 body 下，
   scoped 样式对其子元素可能不生效，故 .wo-result 相关样式统一放在
   文件末尾的全局 <style> 中（带 .word-order-dialog 前缀）。 */

/* 底部汇总状态条 */
.wo-summary {
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  text-align: center;
  /* 磨砂透明：半透明底 + 背景模糊，透出弹窗渐变 */
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  border: 1px solid rgba(255, 255, 255, 0.6);
}
.wo-summary.is-pass {
  color: #15803d;
  background: rgba(34, 197, 94, 0.14);
  border: 1px solid rgba(34, 197, 94, 0.4);
}
.wo-summary.is-fail {
  color: #b91c1c;
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(239, 68, 68, 0.4);
}
.wo-summary.is-partial {
  color: #b45309;
  background: rgba(245, 158, 11, 0.14);
  border: 1px solid rgba(245, 158, 11, 0.4);
}
.wo-summary.is-empty {
  color: #6b7280;
  background: rgba(255, 255, 255, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.6);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
}

/* 手机端卡片形式（与编辑弹窗一致） */
.wo-cards {
  display: flex;
  flex-direction: column;
  /* 全屏模式下由 dialog body 统一滚动，不再限制高度 */
  padding: 2px 0 6px;
}
/* 基础磨砂样式见全局 .glass-card（theme.css）；此处仅追加特有规则 */
.wo-card:nth-child(even) {
  border-left-color: #00b96b;
}
.wo-card:last-child {
  margin-bottom: 0;
}
.wo-card__head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.wo-card__idx {
  flex: 0 0 auto;
  min-width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #ecf0ff;
  color: #3b6cff;
  font-size: 12px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
}
.wo-card__title {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 17px;
  font-weight: 700;
  color: #18a058;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: default;
}
.wo-card__title.wo-word--playable {
  cursor: pointer;
}
.wo-card__title.wo-word--playable:active {
  color: #0e7a40;
}
.wo-card__sep {
  height: 1px;
  background: #ebeef5;
  margin: 10px 0;
}
.wo-card__row {
  display: flex;
  align-items: stretch;
  gap: 10px;
  margin-top: 8px;
}
.wo-card__label {
  flex: 0 0 38px;
  align-self: center;
  font-size: 12px;
  color: #909399;
  font-weight: 600;
}
.wo-card__content {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 15px;
  color: #1f2329;
  line-height: 1.6;
  white-space: normal;
  word-break: break-word;
  overflow-wrap: anywhere;
}
.wo-card__content--phonetic {
  color: #2563eb;
}
.wo-card__content--pinyin {
  color: #6b7280;
}
.wo-wrap :deep(.wo-word) {
  font-weight: 600;
  color: #1f2329;
  cursor: default;
}
.wo-wrap :deep(.wo-word--playable) {
  color: #18a058;
  cursor: pointer;
}
.wo-wrap :deep(.wo-word--playable:hover) {
  text-decoration: underline;
}
.wo-wrap :deep(.wo-phonetic) {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: #909399;
  font-size: 13px;
}
.wo-wrap :deep(.wo-trans) {
  white-space: normal;
  word-break: break-word;
  overflow-wrap: anywhere;
  line-height: 1.6;
  color: #606266;
}

/* 合格/不合格按钮栏 */
.wo-check-bar {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}
</style>

<style>
/* 外观走全局 .glass-dialog + .el-overlay.glass-overlay（styles/theme.css），
   与首页 body.home-glass 同一套做法：渐变铺在视口级遮罩层，弹窗本体半透明磨砂。
   这里不再给弹窗自己画实色渐变——那样弹窗底部（内容区以下）永远是一块不透明的色带。 */
.word-order-dialog {
  border-radius: 16px;
}
.word-order-dialog .el-dialog__body {
  background: transparent;
  /* 桌面端作为滚动容器，让顶部照片区可 sticky 固定；
     注意：手机端全屏时会用媒体查询覆盖 max-height 与 padding，避免底部留白 */
  max-height: 84vh;
  overflow-y: auto;
  padding: 12px 16px;
}
/* 逐词结果：✔/✖ 两个图标（全局样式，确保 append-to-body teleport 后仍生效） */
.word-order-dialog .wo-result-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}
.word-order-dialog .wo-card__head .wo-result-group {
  margin-left: 12px;
}
.word-order-dialog .wo-result {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  user-select: none;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
  transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease, opacity 0.15s ease;
}
.word-order-dialog .wo-result.is-right,
.word-order-dialog .wo-result.is-wrong {
  color: #b6bcc8;
  background: #f3f4f8;
  border: 1px solid #e3e7f0;
  opacity: 0.85;
}
.word-order-dialog .wo-result.is-right:hover {
  color: #fff;
  background: #22c55e;
  border-color: #22c55e;
}
.word-order-dialog .wo-result.is-wrong:hover {
  color: #fff;
  background: #ef4444;
  border-color: #ef4444;
}
/* 选中态：实心高亮（绿色=写对，红色=写错） */
.word-order-dialog .wo-result.is-right.is-active {
  color: #fff;
  background: #22c55e;
  border-color: #22c55e;
  opacity: 1;
  box-shadow: 0 2px 8px rgba(34, 197, 94, 0.35);
}
.word-order-dialog .wo-result.is-wrong.is-active {
  color: #fff;
  background: #ef4444;
  border-color: #ef4444;
  opacity: 1;
  box-shadow: 0 2px 8px rgba(239, 68, 68, 0.35);
}
/* 遮罩层的首页同款渐变由全局 .glass-overlay 提供（见 styles/theme.css），
   这里只清掉内边距，让手机端弹窗全屏贴边 */
.el-overlay.word-order-overlay {
  padding: 0 !important;
}
.el-overlay.word-order-overlay .el-overlay-dialog {
  padding: 0 !important;
}
/* 听写照片大图预览弹窗（append-to-body，需全局样式） */
.wo-image-preview .el-dialog__body {
  padding: 12px;
}
.wo-image-wrap {
  max-height: 70vh;
  overflow: auto;
  text-align: center;
}
.wo-image {
  max-width: 100%;
  max-height: 68vh;
  border-radius: 8px;
  cursor: zoom-out;
}

/* 手机端媒体查询：与词语管理(.word-table-dialog)完全一致写法，
   单独成「合法」媒体查询块，避免此前逗号选择器语法导致整条规则被浏览器丢弃 */
@media (max-width: 834px) {
  .word-order-dialog {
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
  .word-order-dialog .el-dialog__header {
    padding: 14px 16px 8px;
    flex: 0 0 auto;
    border-bottom: 1px solid #ebeef5;
  }
  .word-order-dialog .el-dialog__body {
    flex: 1 1 auto;
    min-height: 0;
    /* 全屏时取消桌面端的 84vh 高度限制与 16px 底部内边距；
       底部安全区已由弹窗自身 padding-bottom 处理，这里不再重复留白（否则会多出一条空带） */
    max-height: none;
    padding: 12px 0;
    overflow-y: auto;
  }
  .word-order-overlay .el-overlay-dialog {
    padding: 0 !important;
  }
  /* 手机卡片头：序号/词语/判定一行，收藏与单词本按钮换到第二行，避免标题被挤没 */
  .word-order-dialog .wo-card__head {
    flex-wrap: wrap;
    row-gap: 6px;
  }
  .word-order-dialog .wo-card__idx { order: 1; }
  .word-order-dialog .wo-card__title { order: 2; }
  .word-order-dialog .wo-card__head .wo-result-group {
    order: 3;
    margin-left: 0;
  }
  .word-order-dialog .wo-card__head::before {
    content: '';
    flex-basis: 100%;
    height: 0;
    order: 4;
  }
  .word-order-dialog .wo-card__head .wo-fav-btn {
    order: 5;
    margin-left: auto;
    width: 32px;
    height: 32px;
  }
  .word-order-dialog .wo-card__head .wo-wordbook-btn {
    order: 6;
    margin-left: 8px;
    width: 32px;
    height: 32px;
  }
}
/* 批改表格 / 手机卡片里的逐词收藏按钮（teleport 到 body，需全局样式） */
.word-order-dialog .wo-fav-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.7);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.5);
  -webkit-backdrop-filter: blur(10px) saturate(160%);
  backdrop-filter: blur(10px) saturate(160%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 2px 8px rgba(80, 70, 160, 0.16);
  color: #8e8e93;
  cursor: pointer;
  transition: transform 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.word-order-dialog .wo-fav-btn:hover {
  transform: scale(1.08);
}
.word-order-dialog .wo-fav-btn.is-fav {
  background: var(--brand, #3b6cff);
  border-color: var(--brand, #3b6cff);
  color: #fff;
}
.word-order-dialog .wo-fav-btn .el-icon {
  font-size: 15px;
}
.word-order-dialog .wo-wordbook-btn {
  margin-left: 4px;
  color: var(--brand, #3b6cff);
}
.word-order-dialog .wo-wordbook-btn.is-in-wordbook {
  background: var(--brand, #3b6cff);
  border-color: var(--brand, #3b6cff);
  color: #fff;
}
.word-order-dialog .wo-card__head .wo-fav-btn {
  margin-left: auto;
  flex: 0 0 auto;
}
</style>

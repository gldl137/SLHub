<template>
  <el-dialog
    v-model="visible"
    :title="title"
    width="900px"
    align-center
    append-to-body
    :show-close="false"
    class="word-table-dialog glass-dialog"
    modal-class="glass-overlay"
    @open="onOpen"
    @closed="onClosed"
  >
    <template #header>
      <div class="wt-dialog-header">
        <span class="wt-dialog-title">{{ title }}</span>
        <button class="wt-close" type="button" aria-label="关闭" @click="handleClose">关闭</button>
      </div>
    </template>
    <div v-loading="loading" class="wt-wrap">
      <!-- 添加弹窗（点击添加图标才显示输入框） -->
      <el-dialog
        v-model="addDialogVisible"
        :title="subject === 'english' ? '添加单词' : '添加词语'"
        width="460px"
        align-center
        append-to-body
        class="wt-add-dialog glass-dialog"
        modal-class="glass-overlay-clear"
        @open="onAddOpen"
        @closed="onAddClosed"
      >
        <div class="wt-add-form">
          <el-input
            ref="addInputRef"
            v-model="addText"
            type="textarea"
            :rows="6"
            :placeholder="addPlaceholder"
            maxlength="500"
            show-word-limit
            @input="onAddInput"
            @keydown.enter.ctrl.prevent="addWords"
          />
          <div v-if="addPreview" class="wt-add-preview">{{ addPreview }}</div>
          <div class="wt-add-ocr">
            <el-button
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
          </div>
        </div>
        <template #footer>
          <el-button @click="addDialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="adding" @click="addWords">添加</el-button>
        </template>
      </el-dialog>

      <!-- 编辑词语弹窗：词语 / 拼音（英语为音标） / 注释 -->
      <el-dialog
        v-model="editVisible"
        title="编辑词语"
        width="min(420px, 92vw)"
        align-center
        append-to-body
        class="wt-edit-dialog glass-dialog"
        modal-class="glass-overlay-clear"
        @closed="editForm.id = null"
      >
        <el-form label-position="top" class="wt-edit-form" @submit.prevent>
          <el-form-item label="词语" required>
            <el-input v-model="editForm.word" maxlength="60" placeholder="词语 / 单词" />
          </el-form-item>
          <el-form-item :label="subject === 'english' ? '音标' : '拼音'">
            <el-input
              v-model="editForm.pron"
              maxlength="80"
              :placeholder="subject === 'english' ? '如 /ˈæpl/' : '如 píng guǒ'"
            />
          </el-form-item>
          <el-form-item label="注释">
            <el-input
              v-model="editForm.translation"
              type="textarea"
              :rows="2"
              maxlength="200"
              show-word-limit
              placeholder="注释 / 中文意思"
            />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="editVisible = false">取消</el-button>
          <el-button type="primary" :loading="savingEdit" @click="saveEdit">保存</el-button>
        </template>
      </el-dialog>

      <!-- 手机端操作菜单弹窗 -->
      <el-dialog
        v-model="menuVisible"
        title="更多操作"
        width="300px"
        align-center
        append-to-body
        class="wt-menu-dialog glass-dialog"
        modal-class="glass-overlay-clear"
      >
        <div class="wt-menu-list">
          <div class="wt-menu-item" @click="handleMenuAction('refreshMeta')">
            <el-icon><Refresh /></el-icon>
            <span>刷新拼音/注释</span>
          </div>
          <div class="wt-menu-item" @click="handleMenuAction('regenerateUnitAudio')">
            <el-icon><RefreshRight /></el-icon>
            <span>重新生成音频</span>
          </div>
          <div class="wt-menu-item" @click="handleMenuAction('clearMasteredWords')">
            <el-icon><CircleClose /></el-icon>
            <span>清除掌握词语</span>
          </div>
          <div class="wt-menu-item" @click="handleMenuAction('clearDictationOrder')">
            <el-icon><Switch /></el-icon>
            <span>重置听写状态</span>
          </div>
        </div>
      </el-dialog>

      <!-- 工具栏（只读预览时不显示） -->
      <div v-if="!readonly" class="wt-toolbar">
        <!-- 桌面端：全部按钮 -->
        <template v-if="!isNarrow">
          <el-button
            size="small"
            :icon="Refresh"
            :loading="refreshing"
            title="刷新拼音/注释"
            @click="refreshMeta"
          ><span class="tb-text">刷新拼音/注释</span></el-button>
          <el-button
            size="small"
            type="warning"
            :icon="RefreshRight"
            :loading="regenerating"
            title="重新生成音频"
            @click="regenerateUnitAudio"
          ><span class="tb-text">重新生成音频</span></el-button>
          <el-button
            class="wt-clear-mastered"
            size="small"
            type="danger"
            plain
            :icon="CircleClose"
            :loading="clearingMastered"
            title="清除掌握词语"
            @click="clearMasteredWords"
          ><span class="tb-text">清除掌握词语</span></el-button>
          <el-button
            size="small"
            type="danger"
            plain
            :icon="Switch"
            :loading="clearingOrder"
            title="重置听写状态"
            @click="clearDictationOrder"
          ><span class="tb-text">重置听写状态</span></el-button>
          <el-button
            class="wt-add-icon"
            size="small"
            type="primary"
            :icon="Plus"
            title="添加词语"
            @click="addDialogVisible = true"
          ><span class="tb-text">添加词语</span></el-button>
        </template>
        <!-- 手机端：操作按钮 + 弹窗 -->
        <template v-else>
          <el-button size="small" :icon="Operation" @click="menuVisible = true">更多</el-button>
          <el-button
            class="wt-add-icon"
            size="small"
            type="primary"
            :icon="Plus"
            @click="addDialogVisible = true"
          ><span class="tb-text">添加词语</span></el-button>
        </template>
      </div>

      <!-- 名称编辑（只读预览时不显示） -->
      <div v-if="!readonly" class="wt-name-edit">
        <span class="wt-name-label">名称</span>
        <el-input
          v-model="unitNameEdit"
          size="small"
          class="wt-name-input"
          placeholder="名称"
          maxlength="50"
          show-word-limit
          @keyup.enter="saveUnitName"
        />
        <el-button
          size="small"
          type="primary"
          :loading="savingName"
          :disabled="unitNameEdit.trim() === (props.unitName || '')"
          @click="saveUnitName"
        >保存名称</el-button>
      </div>

      <!-- 表格：容器够宽时显示；放不下时由 isCardMode 切换为卡片 -->
      <div v-show="!isCardMode" class="wt-scroll">
      <el-table :data="words" border stripe empty-text="暂无词语" style="width: 100%">
        <el-table-column type="index" label="#" width="44" align="center" />
        <el-table-column label="词语" :width="wordColWidth">
          <template #default="{ row }">
            <span
              class="wt-word"
              :class="{ 'wt-word--noaudio': !row.has_audio, 'wt-word--loading': audioLoadingId === row.id }"
              :title="row.has_audio ? '点击播放音频' : (audioLoadingId === row.id ? '正在生成音频…' : '暂无音频，点击重新生成')"
              @click="playAudio(row)"
            >{{ row.word }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="subject === 'english'" prop="phonetic" label="音标" :width="phoneticColWidth" align="center">
          <template #default="{ row }">
            <span class="wt-phonetic">{{ row.phonetic || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="subject === 'english'" prop="translation" label="注释" :min-width="transColWidth" header-align="center">
          <template #default="{ row }">
            <div class="wt-trans-text">{{ row.translation || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column v-else prop="pinyin" label="拼音" :width="pinyinColWidth" align="center">
          <template #default="{ row }">
            <span class="wt-py">{{ row.pinyin || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="subject !== 'english'" prop="translation" label="注释" :min-width="transColWidth" header-align="center">
          <template #default="{ row }">
            <div class="wt-trans-text">{{ row.translation || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column v-if="!readonly" label="操作" width="240" align="center">
          <template #default="{ row }">
            <div class="wt-ops">
              <button
                type="button"
                class="wt-fav-btn"
                :class="{ 'is-fav': isWordFav(row) }"
                :title="isWordFav(row) ? '取消收藏' : '收藏该词语'"
                @click="toggleFav(row)"
              >
                <el-icon><component :is="isWordFav(row) ? StarFilled : Star" /></el-icon>
              </button>
              <button
                type="button"
                class="wt-fav-btn wt-wordbook-btn"
                :class="{ 'is-in-wordbook': isWordInWordbooks(row, wordbookContext) }"
                title="加入单词本"
                @click="openWordbookPicker(row)"
              >
                <el-icon><Collection /></el-icon>
              </button>
              <el-tooltip content="编辑" placement="top">
                <el-button
                  class="edit-icon-btn"
                  type="primary"
                  text
                  size="small"
                  :icon="Edit"
                  @click="openEdit(row)"
                />
              </el-tooltip>
              <el-tooltip :content="subject === 'english' ? '刷新音标' : '刷新拼音'" placement="top">
                <el-button
                  class="regen-phon-btn"
                  type="primary"
                  text
                  size="small"
                  :icon="RefreshRight"
                  :loading="phonLoadingId === row.id"
                  @click="regenPhonetic(row)"
                />
              </el-tooltip>
              <el-tooltip content="刷新注释" placement="top">
                <el-button
                  class="regen-trans-btn"
                  type="success"
                  text
                  size="small"
                  :icon="Refresh"
                  :loading="transLoadingId === row.id"
                  @click="regenTranslation(row)"
                />
              </el-tooltip>
              <el-tooltip content="删除" placement="top">
                <el-button
                  class="del-icon-btn"
                  type="danger"
                  text
                  size="small"
                  :icon="Delete"
                  @click="removeWord(row)"
                />
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
        <!-- 掌握状态：仅预览显示（已掌握打勾） -->
        <el-table-column v-if="readonly" label="掌握" width="72" align="center">
          <template #default="{ row, $index }">
            <el-icon
              v-if="isMastered(row, $index)"
              class="wt-mastered-icon"
              title="已掌握"
            >
              <Select />
            </el-icon>
            <span v-else class="wt-mastered-empty">—</span>
          </template>
        </el-table-column>
        <!-- 预览模式：收藏 / 单词本作为最后一列「操作」 -->
        <el-table-column v-if="readonly" label="操作" width="88" align="center" header-align="center">
          <template #default="{ row }">
            <button
              type="button"
              class="wt-fav-btn"
              :class="{ 'is-fav': isWordFav(row) }"
              :title="isWordFav(row) ? '取消收藏' : '收藏该词语'"
              @click="toggleFav(row)"
            >
              <el-icon><component :is="isWordFav(row) ? StarFilled : Star" /></el-icon>
            </button>
            <button
              type="button"
              class="wt-fav-btn wt-wordbook-btn"
              :class="{ 'is-in-wordbook': isWordInWordbooks(row, wordbookContext) }"
              title="加入单词本"
              @click="openWordbookPicker(row)"
            >
              <el-icon><Collection /></el-icon>
            </button>
          </template>
        </el-table-column>
      </el-table>
      </div>

      <!-- 卡片列表（窄屏显示） -->
      <div v-if="isCardMode" class="wt-cards">
        <div v-if="!words.length" class="wt-empty">暂无词语</div>
        <div v-for="(row, idx) in words" v-else :key="row.id ?? idx" class="wt-card glass-card">
          <div class="wt-card__head">
            <span class="wt-card__idx">{{ idx + 1 }}</span>
            <span
              class="wt-card__title"
              :class="{ 'wt-card__title--noaudio': !row.has_audio, 'wt-word--loading': audioLoadingId === row.id }"
              :title="row.has_audio ? '点击播放' : (audioLoadingId === row.id ? '正在生成音频…' : '暂无音频，点击重新生成')"
              @click="playAudio(row)"
            >{{ row.word }}</span>
            <button
              type="button"
              class="wt-fav-btn"
              :class="{ 'is-fav': isWordFav(row) }"
              :title="isWordFav(row) ? '取消收藏' : '收藏该词语'"
              @click.stop="toggleFav(row)"
            >
              <el-icon><component :is="isWordFav(row) ? StarFilled : Star" /></el-icon>
            </button>
            <button
              type="button"
              class="wt-fav-btn wt-wordbook-btn"
              :class="{ 'is-in-wordbook': isWordInWordbooks(row, wordbookContext) }"
              title="加入单词本"
              @click.stop="openWordbookPicker(row)"
            >
              <el-icon><Collection /></el-icon>
            </button>
          </div>
          <div class="wt-card__sep" />
          <template v-if="subject === 'english'">
            <div class="wt-card__row">
              <span class="wt-card__label">音标</span>
              <div class="wt-card__content wt-card__phonetic">{{ row.phonetic || '—' }}</div>
            </div>
            <div class="wt-card__row">
              <span class="wt-card__label">注释</span>
              <div class="wt-card__content">{{ row.translation || '—' }}</div>
            </div>
          </template>
          <template v-else>
            <div class="wt-card__row">
              <span class="wt-card__label">拼音</span>
              <div class="wt-card__content wt-card__py">{{ row.pinyin || '—' }}</div>
            </div>
            <div v-if="row.translation" class="wt-card__row">
              <span class="wt-card__label">注释</span>
              <div class="wt-card__content wt-card__trans">{{ row.translation }}</div>
            </div>
          </template>
          <!-- 卡片底部操作栏：只读预览时不显示 -->
          <template v-if="!readonly">
          <div class="wt-card__sep" />
          <div class="wt-card__foot">
            <span class="wt-card__icons">
              <el-button
                class="wt-card__edit"
                text
                size="small"
                :icon="Edit"
                @click="openEdit(row)"
              >编辑</el-button>
              <el-button
                class="wt-card__refresh-phon"
                text
                size="small"
                :icon="RefreshRight"
                :loading="phonLoadingId === row.id"
                @click="regenPhonetic(row)"
              >{{ subject === 'english' ? '音标' : '拼音' }}</el-button>
              <el-button
                class="wt-card__refresh-trans"
                text
                size="small"
                :icon="Refresh"
                :loading="transLoadingId === row.id"
                @click="regenTranslation(row)"
              >注释</el-button>
              <el-button
                class="wt-card__del"
                text
                size="small"
                :icon="Delete"
                @click="removeWord(row)"
              >删除</el-button>
            </span>
          </div>
          </template>
          <!-- 已掌握对勾：预览时固定在卡片右下角，与最后一行「注释」同一水平线 -->
          <span
            v-if="readonly && isMastered(row, idx)"
            class="wt-card__mastered"
            title="已掌握"
          >
            <el-icon><Select /></el-icon>
          </span>
        </div>
      </div>
    </div>
    <audio ref="audioRef" style="display: none" />
  </el-dialog>
  <WordbookPicker v-model="wordbookPickerOpen" :word="wordbookPickerWord" />
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Edit, Plus, Refresh, RefreshRight, CircleClose, Upload, Switch, Operation, Select, Star, StarFilled, Collection } from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'
import { favoriteIdsFor, syncFavorites, setFavorite } from '@/utils/favorites-store'
import { isWordInWordbooks, syncWordbookMembers } from '@/utils/wordbook-store'
import WordbookPicker from './WordbookPicker.vue'
import { BREAKPOINT_CARD_DIALOG } from '@/utils/breakpoints'
import {
  parseWordLines,
  formatWordLines,
  mergeWordRows,
  ocrResultToRows,
} from '@/utils/wordbank-text'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  subject: { type: String, default: 'chinese' },
  grade: { type: String, default: '' },
  unit: { type: String, default: '' },
  unitName: { type: String, default: '' },
  // 只读预览：复用同一张表格，隐藏工具栏/名称编辑/操作列（卡片预览按钮使用）
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'changed'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const title = computed(
  () => `${props.unitName || props.unit} · ${props.readonly ? '词语预览' : '词语管理'}`,
)

const loading = ref(false)
const refreshing = ref(false)
const adding = ref(false)
const phonLoadingId = ref(null)
const transLoadingId = ref(null)
const audioLoadingId = ref(null)
const regenerating = ref(false)

const clearingOrder = ref(false)
const clearingMastered = ref(false)
const menuVisible = ref(false)
const words = ref([])
const unitNameEdit = ref('')
const savingName = ref(false)
const addText = ref('')
const addPreview = ref('')
const addDialogVisible = ref(false)
const addInputRef = ref(null)
const ocrLoading = ref(false)
const ocrFileInput = ref(null)

// 编辑单个词语（操作列「编辑」图标 / 卡片「编辑」按钮打开）
const editVisible = ref(false)
const savingEdit = ref(false)
const editForm = ref({ id: null, word: '', pron: '', translation: '' })

function openEdit(row) {
  editForm.value = {
    id: row.id,
    word: row.word || '',
    pron: (props.subject === 'english' ? row.phonetic : row.pinyin) || '',
    translation: row.translation || '',
  }
  editVisible.value = true
}

async function saveEdit() {
  const word = (editForm.value.word || '').trim()
  if (!word) {
    ElMessage.warning('词语不能为空')
    return
  }
  const id = editForm.value.id
  const oldWord = words.value.find((w) => w.id === id)?.word || ''
  savingEdit.value = true
  try {
    const payload = {
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      id,
      word,
      translation: editForm.value.translation || '',
    }
    if (props.subject === 'english') payload.phonetic = editForm.value.pron || ''
    else payload.pinyin = editForm.value.pron || ''
    await dictationApi.updateWord(payload)
    editVisible.value = false
    await fetchWords()
    emit('changed')
    ElMessage.success('已保存')
    // 词语文本变了：音频文件名含词语，旧音频已失效，后台静默重新生成
    if (word !== oldWord) {
      dictationApi
        .generateAudio({ subject: props.subject, grade: props.grade, unit: props.unit, id })
        .then(() => fetchWords())
        .catch(() => {})
    }
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingEdit.value = false
  }
}

// 卡片模式判定：纯屏幕宽度断点。
// ≤834px（手机、iPad 竖屏等窄屏）使用卡片形式 + toolbar 只显图标；
// 更宽使用表格 + toolbar 显示图标 + 文字。
// 注意：与下方 .wt-dialog 全屏媒体查询断点（834px）保持一致，避免 JS/CSS 错位。
const CARD_MAX_WIDTH = BREAKPOINT_CARD_DIALOG
const screenWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 0)
function onResize() {
  screenWidth.value = window.innerWidth
}
const isNarrow = computed(() => screenWidth.value > 0 && screenWidth.value <= CARD_MAX_WIDTH)
const isCardMode = computed(() => screenWidth.value > 0 && screenWidth.value <= CARD_MAX_WIDTH)
onMounted(() => {
  window.addEventListener('resize', onResize)
})
// 添加完成后的延迟刷新句柄：弹窗关闭/组件卸载时清除，避免多发无用请求
let refreshTimers = []
function clearRefreshTimers() {
  refreshTimers.forEach(clearTimeout)
  refreshTimers = []
}
// 关闭弹窗/卸载组件时的统一清理：停掉试听音频、清延迟刷新、恢复底部导航
function cleanupOnClose() {
  try { audioRef.value?.pause() } catch (e) { /* noop */ }
  clearRefreshTimers()
  window.dispatchEvent(new CustomEvent('slhub:modal-close'))
}
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  // 组件随路由切换被销毁（弹窗未走 onClosed）时兜底清理
  cleanupOnClose()
})

function onAddOpen() {
  // 打开时聚焦输入框，便于直接输入
  nextTick(() => addInputRef.value?.focus())
}
function onAddClosed() {
  addText.value = ''
  addPreview.value = ''
  clearTimeout(previewTimer)
}

// 导入图片：调用 OCR 接口识别为词语列表，合并到添加输入框（用户确认后点添加才入库）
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
    addText.value = formatWordLines(mergeWordRows(splitWords(addText.value), rows), props.subject)
    ElMessage.success(`已识别 ${rows.length} 个词语，请确认后点「添加」`)
    onAddInput(addText.value)
  } catch (err) {
    const detail = err?.response?.data?.detail || err?.message || '请确认 OCR 服务可用'
    ElMessage.error('图片识别失败：' + detail)
  } finally {
    ocrLoading.value = false
  }
}
const audioRef = ref(null)
// 词语 / 拼音 / 音标 三列按列内最长内容自适应定宽（用 width 固定，不弹性拉伸）；
// 中文意思列用 min-width 弹性瓜分剩余空间（内容换行）。
const wordColWidth = ref(90)
const pinyinColWidth = ref(110)
const phoneticColWidth = ref(110)
const transColWidth = ref(280)

/**
 * 按内容自适应「词语 / 拼音」列宽：贴近最长内容，带上下限，
 * 不占用过多宽度，剩余空间留给中文意思列弹性占用。
 */
function measureText(text, fontSize) {
  if (!text) return 0
  // 中文/全角按 1em 估算，英文/数字按 0.6em
  let w = 0
  for (const ch of text) {
    w += /[一-鿿　-〿＀-￯]/.test(ch) ? fontSize : fontSize * 0.6
  }
  return w
}

async function fitColumnsToContent() {
  await nextTick()
  // 词语 / 音标 / 拼音 三列按列内最长内容自适应定宽（贴近内容，不弹性拉伸）；
  // 中文意思列用固定 min-width 弹性瓜分剩余空间（内容换行，不撑宽）。
  // 各列带下限与上限，避免过窄截断或过宽溢出。
  const WORD_MIN = 48
  const WORD_MAX = 220
  const PHON_MIN = 72
  const PHON_MAX = 200

  let wordMax = measureText('词语', 14)
  let phoneticMax = measureText('音标', 12)
  let pinyinMax = measureText('拼音', 12)
  for (const row of words.value) {
    wordMax = Math.max(wordMax, measureText(row.word || '', 14))
    if (props.subject !== 'english') {
      pinyinMax = Math.max(pinyinMax, measureText(row.pinyin || '', 12))
    } else {
      phoneticMax = Math.max(phoneticMax, measureText(row.phonetic || '', 12))
    }
  }
  // 词语列与「音标/拼音」列统一使用同一套比例（下限/上限/padding 一致），
  // 保证语文与英语编辑表格的列宽比例一致。
  wordColWidth.value = Math.min(WORD_MAX, Math.max(WORD_MIN, Math.ceil(wordMax) + 16))
  phoneticColWidth.value = Math.min(PHON_MAX, Math.max(PHON_MIN, Math.ceil(phoneticMax) + 16))
  pinyinColWidth.value = Math.min(PHON_MAX, Math.max(PHON_MIN, Math.ceil(pinyinMax) + 16))
  transColWidth.value = 280
}

// 添加输入框提示：与「导入词库」格式完全一致（当前单元的年级/名称已固定，无需填写）
const addPlaceholder = computed(() => {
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

// 词语解析：与「导入词库」及顶部「添加」弹窗共用同一套规则
// （utils/wordbank-text.js：一行一个「词语：拼音/音标：释义」，拼音/释义可省略）；
// 没有冒号的行仍支持用顿号/逗号一次输入多个词语；空格保留在词内（如 "the USA"）。
function splitWords(text) {
  return parseWordLines(text, props.subject)
}

// 批量刷新本单元词语的元数据（英语：音标+翻译；中文：拼音）
async function refreshMeta() {
  if (refreshing.value) return
  try {
    await ElMessageBox.confirm(
      '将重新获取本单元所有词语的拼音/注释信息，是否继续？',
      '刷新拼音/注释',
      { type: 'warning', confirmButtonText: '刷新', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  refreshing.value = true
  try {
    const res = await dictationApi.refreshMeta({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
    })
    ElMessage.success(`已刷新 ${res.count} 个词语`)
    await fetchWords()
  } catch (e) {
    ElMessage.error('刷新失败：' + (e?.message || e))
  } finally {
    refreshing.value = false
  }
}

let previewTimer = null
function onAddInput(val) {
  addText.value = val
  const list = splitWords(val)
  if (!list.length) {
    addPreview.value = ''
    return
  }
  clearTimeout(previewTimer)
  previewTimer = setTimeout(async () => {
    try {
      if (props.subject === 'english') {
        const [ph, tr] = await Promise.all([
          dictationApi.getPhonetic(list[0].word),
          dictationApi.getTranslate(list[0].word),
        ])
        const phText = ph.phonetic ? ` /${ph.phonetic}/` : ''
        addPreview.value = list.length === 1
          ? `${list[0].word}${phText} → ${tr.translation || '（暂未获取翻译）'}`
          : `将添加 ${list.length} 个单词（中文意思自动生成）`
      } else {
        const res = await dictationApi.getPinyin(list[0].word)
        addPreview.value = list.length === 1
          ? `${list[0].word} → ${res.pinyin || ''}`
          : `将添加 ${list.length} 个词语（拼音自动生成）`
      }
    } catch {
      addPreview.value =
        list.length === 1 ? list[0].word : `将添加 ${list.length} 个词语`
    }
  }, 300)
}

async function fetchWords() {
  loading.value = true
  try {
    const res = await dictationApi.getWords(props.subject, props.grade, props.unit)
    words.value = Array.isArray(res) ? res : (res.words || [])
  } finally {
    loading.value = false
  }
  await fitColumnsToContent()
}

async function addWords() {
  const list = splitWords(addText.value)
  if (!list.length) {
    ElMessage.warning('请输入要添加的词语')
    return
  }
  adding.value = true
  try {
    // 按统一格式「词语：拼音/音标：释义」提交三列（留空则由后端生成/补全）
    await dictationApi.addWords({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      words: list.map((x) => {
        const row = { word: x.word, translation: x.translation || '' }
        if (props.subject === 'english') row.phonetic = x.phonetic || ''
        else row.pinyin = x.pinyin || ''
        return row
      }),
    })
    ElMessage.success(`成功添加 ${list.length} 个词语`)
    addText.value = ''
    addPreview.value = ''
    addDialogVisible.value = false
    await fetchWords()
    emit('changed')
    // 元数据（翻译/音标）与音频均在后台异步补全，稍后多次刷新以展示结果
    // （句柄保存下来，弹窗关闭时取消，避免关掉后仍发请求）
    refreshTimers.push(setTimeout(() => fetchWords(), 3000))
    refreshTimers.push(setTimeout(() => fetchWords(), 6000))
  } catch (e) {
    ElMessage.error('添加失败：' + (e?.message || '请稍后再试'))
  } finally {
    adding.value = false
  }
}

function playAudio(row) {
  if (!row.audio) {
    // 只读预览不触发音频生成（避免仅浏览就产生写操作）
    if (props.readonly) return
    // 无音频（灰色）：立即触发单词语音重新生成，成功后自动播放
    regenAudioOnly(row)
    return
  }
  const a = audioRef.value
  if (!a) return
  a.src = row.audio
  a.play().catch(() => {
    ElMessage.warning('播放失败，请检查音频文件或浏览器策略')
  })
}

// 仅重新生成单个词语的语音（无音频点击时自动调用），成功后刷新该行并自动播放
async function regenAudioOnly(row) {
  if (audioLoadingId.value === row.id) return
  audioLoadingId.value = row.id
  try {
    const res = await dictationApi.generateAudio({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      id: row.id,
    })
    if (res.status === 'ok') {
      // 重新拉取该词语最新数据，刷新 audio / has_audio
      const fresh = await fetchWord(row.id)
      if (fresh) {
        row.has_audio = fresh.has_audio
        row.audio = fresh.audio
      }
      if (row.audio) {
        ElMessage.success('音频已生成，正在播放')
        const a = audioRef.value
        if (a) {
          a.src = row.audio
          a.play().catch(() => {})
        }
      } else {
        ElMessage.warning('音频生成失败，请确认网络或 TTS 服务可用')
      }
    } else {
      ElMessage.warning('音频生成失败，请确认网络或 TTS 服务可用')
    }
  } catch {
    ElMessage.warning('音频生成失败，请确认网络或 TTS 服务可用')
  } finally {
    audioLoadingId.value = null
  }
}

// 拉取单个词语最新数据
async function fetchWord(id) {
  try {
    const res = await dictationApi.getWords(props.subject, props.grade, props.unit)
    const list = Array.isArray(res) ? res : (res.words || [])
    return list.find((w) => (w.id ?? w.word) === id) || null
  } catch {
    return null
  }
}

// 仅刷新音标（英语）或拼音（语文）
async function regenPhonetic(row) {
  phonLoadingId.value = row.id
  try {
    if (props.subject === 'english') {
      const ph = await dictationApi.getPhonetic(row.word)
      await dictationApi.updateWord({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        id: row.id,
        phonetic: ph.phonetic,
      })
      row.phonetic = ph.phonetic
      ElMessage.success('音标已刷新')
    } else {
      const res = await dictationApi.getPinyin(row.word)
      await dictationApi.updateWord({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        id: row.id,
        pinyin: res.pinyin,
      })
      row.pinyin = res.pinyin
      ElMessage.success('拼音已刷新')
    }
  } catch (e) {
    ElMessage.error('刷新失败：' + (e?.message || '请稍后再试'))
  } finally {
    phonLoadingId.value = null
  }
}

// 仅刷新注释（中文意思）
async function regenTranslation(row) {
  transLoadingId.value = row.id
  try {
    if (props.subject === 'english') {
      const tr = await dictationApi.getTranslate(row.word)
      console.log('[regenTranslation] 刷新注释返回:', row.word, '->', JSON.stringify(tr.translation))
      await dictationApi.updateWord({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        id: row.id,
        translation: tr.translation,
      })
      row.translation = tr.translation
      ElMessage.success('中文意思已刷新')
    } else {
      const def = await dictationApi.getDefinition(row.word)
      if (def.definition) {
        await dictationApi.updateWord({
          subject: props.subject,
          grade: props.grade,
          unit: props.unit,
          id: row.id,
          translation: def.definition,
        })
        row.translation = def.definition
        ElMessage.success('注释已刷新')
      } else {
        ElMessage.warning('未获取到中文注释：请在系统设置配置 AI 服务（地址 / Key / 模型）')
      }
    }
  } catch (e) {
    ElMessage.error('刷新失败：' + (e?.message || '请稍后再试'))
  } finally {
    transLoadingId.value = null
  }
}

// 整单元批量重新生成语音（更换音色后使用）
async function regenerateUnitAudio() {
  try {
    await ElMessageBox.confirm(
      '将按当前音色重新生成本单元全部词语的语音，是否继续？',
      '重新生成音频',
      { type: 'warning', confirmButtonText: '重新生成', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  regenerating.value = true
  try {
    const res = await dictationApi.regenerateAudio({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
    })
    ElMessage.success(res.message || '已重新生成全部音频')
    await fetchWords()
    emit('changed')
  } catch (e) {
    ElMessage.error('重新生成失败：' + (e?.message || '请稍后再试'))
  } finally {
    regenerating.value = false
  }
}

// 清除本单元的「已掌握」标记（mastered）。
// 与卡片上的「清除学习次数」是两个独立功能：这里不动学习次数，
// 清空后重新「全部掌握」会按规则再记一次学习次数。
async function clearMasteredWords() {
  try {
    await ElMessageBox.confirm(
      '将清除本单元所有词语的「已掌握」标记（学习次数不清零），是否继续？',
      '清除掌握词语',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  clearingMastered.value = true
  try {
    await dictationApi.setProgress({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      mastered: [],
    })
    // 通知卡片（UnitCard 已监听该事件）实时刷新"已学习"按钮状态
    window.dispatchEvent(new CustomEvent('slhub:mastered-changed', { detail: {} }))
    ElMessage.success('已清除掌握词语')
    emit('changed')
  } catch (e) {
    ElMessage.error('清除失败：' + (e?.message || '请稍后再试'))
  } finally {
    clearingMastered.value = false
  }
}

// 重置本单元状态：清空听写记录、检查状态、已学习标记，恢复初始"听写""学习"
async function clearDictationOrder() {
  try {
    await ElMessageBox.confirm(
      '将清除本单元的听写记录、检查状态和已学习标记，所有按钮恢复为初始状态，是否继续？',
      '重置状态',
      { type: 'warning', confirmButtonText: '重置', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  clearingOrder.value = true
  try {
    await dictationApi.resetDictation({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
    })
    // 检查状态、已掌握、已听、学习侧判定标记 均存于后端数据库：一次性清空四项（跨设备一致）
    try {
      await dictationApi.setProgress({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        check_status: '',
        mastered: [],
        heard: [],
        study_fail: '',
      })
    } catch {}
    window.dispatchEvent(new CustomEvent('slhub:check-changed', { detail: {} }))
    window.dispatchEvent(new CustomEvent('slhub:mastered-changed'))
    ElMessage.success('已重置状态')
    emit('changed')
  } catch (e) {
    ElMessage.error('重置失败：' + (e?.message || '请稍后再试'))
  } finally {
    clearingOrder.value = false
  }
}

// 手机端操作菜单：点击后关闭弹窗并执行
function handleMenuAction(cmd) {
  menuVisible.value = false
  switch (cmd) {
    case 'refreshMeta': refreshMeta(); break
    case 'regenerateUnitAudio': regenerateUnitAudio(); break
    case 'clearMasteredWords': clearMasteredWords(); break
    case 'clearDictationOrder': clearDictationOrder(); break
  }
}

async function removeWord(row) {
  try {
    await ElMessageBox.confirm(`确定删除词语「${row.word}」？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await dictationApi.deleteWord({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      id: row.id,
    })
    ElMessage.success('已删除')
    await fetchWords()
    emit('changed')
  } catch (e) {
    ElMessage.error('删除失败：' + (e?.message || '请稍后再试'))
  }
}

// 修改单元显示名（仅改 JSON 的 name 字段，不改目录名/unit id）
async function saveUnitName() {
  const name = unitNameEdit.value.trim()
  if (!name) {
    ElMessage.warning('名称不能为空')
    return
  }
  if (name === (props.unitName || '')) return
  savingName.value = true
  try {
    await dictationApi.renameUnit({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      name,
    })
    ElMessage.success('名称已更新')
    emit('changed', { name })
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingName.value = false
  }
}

// 已掌握词语集合（来自后端学习进度，跨设备一致）；预览模式用于「掌握」列打勾
const masteredIds = ref(new Set())
// 学习界面写入的 mastered 是「词表下标」（DictationBoard 用 _origIdx 记录）。
// 若集合里出现 ≥ 词数的值，说明是老版本按词 id 存的，退化为按 id 判断；
// 两种体系不能同时认（下标 3 与词 id 3 是两回事，混用会误打勾）。
const masteredMax = computed(() => {
  let m = -1
  for (const v of masteredIds.value) if (v > m) m = v
  return m
})
function isMastered(row, index) {
  const set = masteredIds.value
  // 词语还没加载完时不打勾，避免用错误的参照系造成整列闪烁
  if (!set || !set.size || !words.value.length) return false
  if (masteredMax.value < words.value.length) return set.has(Number(index))
  const id = Number(row?.id)
  return Number.isFinite(id) && set.has(id)
}
async function fetchMastered() {
  if (!props.readonly) return
  try {
    const res = await dictationApi.getProgress(props.subject, props.grade, props.unit)
    let list = res?.mastered
    if (typeof list === 'string') {
      try {
        list = JSON.parse(list || '[]')
      } catch {
        list = []
      }
    }
    masteredIds.value = new Set((Array.isArray(list) ? list : []).map((x) => Number(x)))
  } catch {
    masteredIds.value = new Set()
  }
}

// 收藏 / 单词本：与播放器、批改表格、收藏页共享状态
const favoriteIds = computed(() => favoriteIdsFor(props.subject, props.grade, props.unit))
const wordbookContext = computed(() => ({
  subject: props.subject,
  grade: props.grade,
  unit: props.unit,
}))
function isWordFav(row) {
  return row?.id != null && favoriteIds.value.has(Number(row.id))
}
function wordPayload(row) {
  return {
    subject: props.subject,
    grade: props.grade,
    unit: props.unit,
    id: row.id,
    word: row.word || '',
    pinyin: row.pinyin || '',
    phonetic: row.phonetic || '',
    translation: row.translation || '',
    audio: row.audio || '',
  }
}
async function toggleFav(row) {
  if (row?.id == null) return
  const was = isWordFav(row)
  const key = Number(row.id)
  const set = favoriteIds.value
  if (was) set.delete(key)
  else set.add(key)
  try {
    await setFavorite(wordPayload(row), !was)
    ElMessage.success(was ? '已取消收藏' : '已收藏，可在「收藏」页面查看')
  } catch (e) {
    if (was) set.add(key)
    else set.delete(key)
    ElMessage.error('收藏操作失败，请重试')
  }
}

const wordbookPickerOpen = ref(false)
const wordbookPickerWord = ref(null)
function openWordbookPicker(row) {
  if (!row || row.id == null) return
  wordbookPickerWord.value = wordPayload(row)
  wordbookPickerOpen.value = true
}

function onOpen() {
  unitNameEdit.value = props.unitName || ''
  fetchWords()
  fetchMastered()
  syncFavorites(props.subject, props.grade, props.unit)
  syncWordbookMembers(props.subject, props.grade, props.unit)
  window.dispatchEvent(new CustomEvent('slhub:modal-open'))
}
function onClosed() {
  addText.value = ''
  addPreview.value = ''
  words.value = []
  clearTimeout(previewTimer)
  cleanupOnClose()
}
function handleClose() {
  visible.value = false
}
</script>

<style scoped>
/* 组件内元素样式（slot 内容带 scoped 标记，scoped 生效） */
/* 预览「掌握」列：已掌握打勾（绿），未掌握显示破折号 */
.wt-mastered-icon {
  color: #10b981;
  font-size: 18px;
  vertical-align: middle;
}
.wt-mastered-empty {
  color: #c0c4cc;
}
/* 手机端卡片：已掌握对勾固定在卡片右下角（与最后一行「注释」同一水平线），
   不再挤在标题行右侧 */
.wt-card__mastered {
  position: absolute;
  right: 12px;
  bottom: 12px;
  display: inline-flex;
  align-items: center;
  color: #10b981;
  font-size: 18px;
  line-height: 1;
  pointer-events: none;
}
.wt-dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}
.wt-dialog-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--el-text-color-primary, #303133);
}
.wt-close {
  min-width: 44px;
  height: 32px;
  padding: 0 12px;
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
.wt-close:hover {
  background: rgba(0, 0, 0, 0.06);
  color: #111827;
}
.wt-wrap {
  padding: 2px;
  min-width: 0;
  width: 100%;
  box-sizing: border-box;
}
/* 表格随容器宽度弹性铺满，不强制横向滚动 */
.wt-wrap :deep(.el-table) {
  width: 100%;
}
/* 添加弹窗内表单样式 */
.wt-add-form :deep(.el-textarea) {
  width: 100%;
}
.wt-add-preview {
  margin-top: 10px;
  font-size: 13px;
  color: var(--text-secondary);
  word-break: break-word;
}
/* 导入图片行：按钮 + 隐藏 input */
.wt-add-ocr {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
}
/* 词语列：可点击播放音频（有音频时显示手型与主题色） */
.wt-scroll :deep(.wt-word) {
  cursor: pointer;
  color: #18a058;
  font-weight: 600;
  transition: color 0.15s;
}
.wt-scroll :deep(.wt-word:hover) {
  color: #0e7a40;
  text-decoration: underline;
}
/* 无音频的词语：不可播放，弱化样式 */
.wt-scroll :deep(.wt-word--noaudio) {
  cursor: pointer;
  color: var(--text-secondary);
  font-weight: 400;
}
.wt-scroll :deep(.wt-word--noaudio:hover) {
  text-decoration: underline dotted;
}
.wt-scroll :deep(.wt-word--loading) {
  cursor: wait;
  opacity: 0.6;
}
/* 工具栏：刷新/重新生成按钮 + 右侧添加图标；
   窄屏按钮较多时自动换行，避免横向滑动溢出 */
.wt-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
/* 工具栏按钮基础样式 */
.wt-toolbar .el-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
}
/* 窄屏（手机端）：下拉菜单按钮 */
@media (max-width: 834px) {
  .wt-toolbar {
    justify-content: flex-end;
  }
}
/* 桌面端：普通矩形按钮，显示图标 + 文字 */
@media (min-width: 835px) {
  .wt-toolbar .el-button {
    border-radius: var(--el-border-radius-base, 4px) !important;
    padding: 5px 12px !important;
    width: auto !important;
    height: auto !important;
    min-width: 0 !important;
  }
}
.wt-toolbar .wt-add-icon {
  margin-left: auto;
}
/* 名称编辑区：与工具栏分隔，左标签 + 输入框 + 保存按钮 */
.wt-name-edit {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0 0 14px;
  padding: 10px 12px;
  /* 磨砂透明 */
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  border: 1px solid rgba(235, 238, 245, 0.6);
  border-radius: 10px;
}
.wt-name-label {
  flex: 0 0 auto;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary, #909399);
}
.wt-name-input {
  flex: 1 1 auto;
  min-width: 0;
  max-width: 360px;
}
.wt-toolbar-tip {
  font-size: 12px;
  color: var(--text-secondary);
}

/* 手机端操作菜单弹窗 */
.wt-menu-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.wt-menu-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-radius: 10px;
  font-size: 15px;
  color: #111827;
  cursor: pointer;
  /* 磨砂透明：透出弹窗渐变 */
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  transition: background 0.15s;
}
.wt-menu-item:active {
  background: rgba(255, 255, 255, 0.7);
}
.wt-menu-item .el-icon {
  font-size: 18px;
  color: #111827;
  flex-shrink: 0;
}
/* 表格滚动容器：桌面端限制高度，行数多时内部竖向滚动；
   不设 overflow-x:auto，避免容器宽度收缩到内容宽导致表格不铺满。
   手机端全屏时由弹窗 body 统一滚动，不再限制高度（见媒体查询）。 */
.wt-scroll {
  width: 100%;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
  max-height: 60vh;
  overflow-y: auto;
  overflow-x: visible;
  border-radius: 4px;
}
@media (max-width: 834px) {
  .wt-scroll {
    max-height: none;
    overflow-y: visible;
  }
}
.wt-scroll :deep(.el-table) {
  width: 100%;
}
/* 词语/拼音单元格不换行、不缩略，完整显示 */
.wt-scroll :deep(.el-table .el-table__cell .cell) {
  white-space: nowrap;
  overflow: visible;
  text-overflow: clip;
}
.wt-py {
  color: #6b7280;
  font-size: 13px;
}
/* 音标：小字体、灰蓝色，过长自动折行 */
.wt-scroll :deep(.wt-phonetic) {
  color: #2563eb;
  font-size: 12px;
  font-family: "Cambria Math", "Segoe UI", sans-serif;
  white-space: normal;
  word-break: break-word;
  line-height: 1.4;
}
/* 中文意思列：内容 div 强制换行（覆盖全局 .cell 的 nowrap），
   长翻译在列宽内自动折行，绝不撑宽列导致横向滚动 */
.wt-scroll :deep(.el-table__cell) .wt-trans-text,
.wt-scroll :deep(.wt-trans-text) {
  white-space: normal !important;
  word-break: break-word !important;
  overflow-wrap: anywhere !important;
  line-height: 1.6;
  display: block;
}
/* 操作列：图标按钮横向排列 */
.wt-ops {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}
.regen-phon-btn,
.regen-trans-btn,
.del-icon-btn,
.edit-icon-btn {
  font-size: 15px;
  padding: 2px;
}
.regen-phon-btn :deep(.el-icon),
.regen-trans-btn :deep(.el-icon),
.del-icon-btn :deep(.el-icon),
.edit-icon-btn :deep(.el-icon) {
  font-size: 16px;
}
/* 编辑弹窗表单：字段间距收紧一点，手机端更好看 */
.wt-edit-form :deep(.el-form-item) {
  margin-bottom: 14px;
}
.wt-edit-form :deep(.el-form-item__label) {
  padding-bottom: 4px;
  font-size: 13px;
}
/* ===== 卡片列表 ===== */
/* 卡片列表空态提示 */
.wt-empty {
  text-align: center;
  color: var(--text-secondary);
  font-size: 13px;
  padding: 24px 0;
}
/* 基础磨砂样式见全局 .glass-card（theme.css）；此处仅追加特有规则 */
/* 为右下角的「已掌握」对勾提供定位参照 */
.wt-card {
  position: relative;
}
/* 最后一行（注释 / 拼音）右侧留出对勾位置，避免长文本压到图标下面 */
.wt-card__row:last-of-type .wt-card__content {
  padding-right: 24px;
}
.wt-card:nth-child(even) {
  border-left-color: #00b96b;
}
.wt-card:last-child {
  margin-bottom: 0;
}
/* 头部行：序号 + 标题 + 播放/删除图标（右对齐） */
.wt-card__head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.wt-card__idx {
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
.wt-card__title {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 17px;
  font-weight: 700;
  color: #18a058;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  transition: color 0.15s;
}
.wt-card__title:hover {
  text-decoration: underline;
}
.wt-card__title:active {
  color: #0e7a40;
}
.wt-card__title--noaudio {
  color: #909399;
  cursor: pointer;
}
.wt-card__title--noaudio:hover {
  text-decoration: underline dotted;
}
.wt-card__foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 4px;
}
.wt-card__icons {
  flex: 0 1 auto;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}
.wt-card__foot .el-button {
  margin: 0;
  padding: 4px 8px;
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-light, #f4f4f5);
  border: 1px solid var(--el-border-color-lighter, #ebeef5);
  border-radius: 6px;
}
.wt-card__foot .el-button:hover {
  color: var(--el-text-color-primary);
  background: var(--el-fill-color, #ebedf0);
}
.wt-card__icons :deep(.el-icon) {
  font-size: 16px;
}
.wt-card__sep {
  height: 1px;
  background: #ebeef5;
  margin: 10px 0;
}
/* 词语 / 拼音 行：标签固定，内容可横向滑动复制 */
.wt-card__row {
  display: flex;
  align-items: stretch;
  gap: 10px;
  margin-top: 8px;
}
.wt-card__label {
  flex: 0 0 38px;
  align-self: center;
  font-size: 12px;
  color: #909399;
  font-weight: 600;
}
.wt-card__content {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 15px;
  color: #1f2329;
  line-height: 1.6;
  white-space: normal;
  word-break: break-word;
  overflow-wrap: anywhere;
}
.wt-card__phonetic {
  color: #2563eb;
  font-family: "Cambria Math", "Segoe UI", sans-serif;
}
.wt-card__py {
  color: #6b7280;
}
/* 卡片列表：由 isCardMode（容器宽度 < 表格最小宽度）控制是否渲染，
   这里只定义其布局样式，无需媒体查询硬切换 */
.wt-cards {
  display: flex;
  flex-direction: column;
  gap: 0;
  width: 100%;
  box-sizing: border-box;
  /* 卡片列表仅在窄屏渲染，手机全屏时由弹窗 body 滚动，故不限制高度 */
  padding: 2px 2px 6px;
}
@media (max-width: 834px) {
  .wt-cards {
    padding: 2px 0 6px;
  }
}
</style>

<!-- 弹窗全局样式：el-dialog append-to-body 挂到 body，scoped 无法命中 -->
<style>
/* 外观走全局 .glass-dialog + .el-overlay.glass-overlay（styles/theme.css），
   与首页 body.home-glass 同一套做法：渐变铺在视口级遮罩层上，弹窗本体半透明磨砂。
   这里不再给弹窗自己画实色渐变——否则内容区以下的「底部」永远是一块不透明的色带。
   注意：主弹窗用 modal-class="glass-overlay"（铺背景），
   叠在它上面的添加 / 编辑 / 更多操作弹窗用 glass-overlay-clear（遮罩透明，不重复铺背景）。 */
.word-table-dialog,
.wt-menu-dialog,
.wt-add-dialog,
.wt-edit-dialog {
  border-radius: 16px;
}
@media (max-width: 834px) {
  /* 手机端：编辑弹窗全屏显示，占满整个视口 */
  .word-table-dialog {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    margin: 0 !important;
    width: 100vw !important;
    max-width: 100vw !important;
    /* 不再用 100vh/100dvh 写死高度：WebView 里 dvh 可能小于实际可视高度，
       底部会露出一条与弹窗背景不同的浅色带（手机手势条区域看起来不透明）。
       改由 top/bottom 拉伸铺满 WebView，渐变背景才能一直铺到手势条下面。 */
    height: auto !important;
    max-height: none !important;
    border-radius: 0 !important;
    display: flex;
    flex-direction: column;
    padding-top: var(--sat, 0px);
    padding-bottom: var(--sab, 0px);
  }
  .word-table-dialog .el-dialog__header {
    padding: 14px 16px 8px;
    margin-right: 0;
    flex: 0 0 auto;
    border-bottom: 1px solid rgba(255, 255, 255, 0.35);
  }
  .word-table-dialog .el-dialog__body {
    flex: 1 1 auto;
    min-height: 0;
    /* 底部安全区已由弹窗自身 padding-bottom 处理，这里不再重复留白（否则会多出一条空带） */
    padding: 12px 0;
    overflow-y: auto;
  }
  .word-table-dialog .el-dialog__footer {
    flex: 0 0 auto;
  }
  /* footer 按钮在手机端全宽堆叠 */
  .word-table-dialog .el-dialog__footer .el-button {
    width: 100%;
    margin: 6px 0 0;
  }
  .word-table-dialog .el-dialog__footer .el-button + .el-button {
    margin-left: 0;
  }
}
/* 添加子弹窗同样是 append-to-body，手机端居中收缩 */
@media (max-width: 834px) {
  .wt-add-dialog {
    position: fixed !important;
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    top: auto !important;
    transform: none !important;
    margin: 0 !important;
    width: 100vw !important;
    max-width: 100vw !important;
    height: 75vh !important;
    height: 75dvh !important;
    max-height: 75vh !important;
    max-height: 75dvh !important;
    border-radius: 16px 16px 0 0 !important;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    padding-bottom: var(--sab, 0px);
    animation: wt-add-slide-up 0.28s ease-out;
  }
  @keyframes wt-add-slide-up {
    from {
      transform: translateY(100%);
    }
    to {
      transform: translateY(0);
    }
  }
  .wt-add-dialog .el-dialog__header {
    flex: 0 0 auto;
    padding: 16px 18px 10px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.35);
  }
  .wt-add-dialog .el-dialog__body {
    overflow-y: auto;
    flex: 1 1 auto;
    min-height: 0;
  }
  .wt-add-dialog .el-dialog__footer {
    display: flex;
    justify-content: flex-end;
    gap: 12px;
    flex: 0 0 auto;
    padding: 12px 18px;
  }
  .wt-add-dialog .el-dialog__footer .el-button {
    width: auto;
    margin: 0;
    flex: 1 1 0;
  }
  /* 手机端输入框更高，方便输入 */
  .wt-add-dialog .wt-add-form .el-textarea__inner {
    min-height: 38vh !important;
    font-size: 16px;
    line-height: 1.6;
  }
}
/* 词语表格 / 卡片里的收藏、单词本按钮（弹窗 teleport 到 body，需全局） */
.word-table-dialog .wt-fav-btn {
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
.word-table-dialog .wt-fav-btn:hover {
  transform: scale(1.08);
}
.word-table-dialog .wt-fav-btn.is-fav {
  background: var(--brand, #3b6cff);
  border-color: var(--brand, #3b6cff);
  color: #fff;
}
.word-table-dialog .wt-fav-btn .el-icon {
  font-size: 15px;
}
.word-table-dialog .wt-wordbook-btn {
  margin-left: 4px;
  color: var(--brand, #3b6cff);
}
.word-table-dialog .wt-wordbook-btn.is-in-wordbook {
  background: var(--brand, #3b6cff);
  border-color: var(--brand, #3b6cff);
  color: #fff;
}
.word-table-dialog .wt-card__head .wt-fav-btn {
  margin-left: auto;
  flex: 0 0 auto;
}
.word-table-dialog .wt-card__head .wt-wordbook-btn {
  margin-left: 0;
}
@media (max-width: 834px) {
  /* 手机卡片头：词语单独一行，收藏 / 单词本按钮换到第二行并放大触摸区 */
  .word-table-dialog .wt-card__head {
    flex-wrap: wrap;
    row-gap: 6px;
  }
  .word-table-dialog .wt-card__head::before {
    content: '';
    flex-basis: 100%;
    height: 0;
    order: 3;
  }
  .word-table-dialog .wt-card__head .wt-fav-btn {
    order: 4;
    margin-left: auto;
    width: 32px;
    height: 32px;
  }
  .word-table-dialog .wt-card__head .wt-wordbook-btn {
    order: 5;
    margin-left: 8px;
    width: 32px;
    height: 32px;
  }
}
</style>

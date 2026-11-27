<template>
  <div class="dictation-page">
    <div class="page-header">
      <div class="header-top">
        <el-input
          v-model="searchText"
          class="search-input"
          size="default"
          placeholder="搜索所有科目 / 年级的卡片"
          clearable
          :prefix-icon="Search"
        />
        <div class="header-actions">
          <!-- 手机端：玻璃质感透明搜索图标，点击弹出录入框（与右侧按钮同排等宽，桌面隐藏） -->
          <button
            class="search-toggle"
            type="button"
            title="搜索"
            aria-label="搜索"
            @click="searchDialogVisible = true"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
                 stroke-width="1.9" stroke-linecap="round" aria-hidden="true">
              <circle cx="10.8" cy="10.8" r="6.4" />
              <path d="M15.6 15.6 20 20" />
            </svg>
          </button>
          <!-- 词库导入 / 导出：语文、英语都有（格式相同，英语的 AI 提示词是英文） -->
          <el-button :icon="Upload" :loading="importing" title="导入" @click="importVisible = true">
            <span class="btn-text">导入</span>
          </el-button>
          <el-button :icon="Download" title="导出" @click="exportVisible = true">
            <span class="btn-text">导出</span>
          </el-button>
          <el-button type="primary" :icon="Plus" title="添加" @click="addVisible = true">
            <span class="btn-text">添加</span>
          </el-button>
          <!-- 刷新：重新拉取卡片列表 -->
          <el-button :icon="Refresh" :loading="loading" title="刷新" @click="refreshCards">
            <span class="btn-text btn-text--refresh">刷新</span>
          </el-button>
          <!-- 编辑：进入编辑模式后，卡片上的「学习 / 听写」换成「编辑 / 删除」，可多选删除；
               顶部可对当前年级做编辑 / 删除。手机端顶栏按钮只显示图标 -->
          <el-button
            :icon="editMode ? Select : Edit"
            :type="editMode ? 'primary' : ''"
            :plain="editMode"
            :class="{ 'is-on': editMode }"
            :title="editMode ? '完成' : '编辑'"
            @click="toggleEditMode"
          >
            <span class="btn-text">{{ editMode ? '完成' : '编辑' }}</span>
          </el-button>
        </div>
      </div>
      <!-- 年级分类筛选（直接分类，无"全部"，默认选中第一个年级）
           编辑模式下每个 tab 右侧出现 ◀ ▶ 箭头，点一下移动一位 -->
      <div class="grade-tabs">
        <button
          v-for="(g, gi) in gradeList"
          :key="g.id"
          class="grade-tab"
          :class="{ active: activeGrade === g.id }"
          type="button"
          @click="activeGrade = g.id"
        >
          <span class="grade-tab-label">{{ g.name }}</span>
          <span v-if="editMode" class="grade-tab-move">
            <span
              class="grade-move-btn"
              :class="{ 'is-disabled': gi === 0 }"
              title="前移"
              @click.stop="moveGrade(gi, -1)"
            >
              <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true">
                <path
                  d="M8 2 4 6l4 4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
            <span
              class="grade-move-btn"
              :class="{ 'is-disabled': gi === gradeList.length - 1 }"
              title="后移"
              @click.stop="moveGrade(gi, 1)"
            >
              <svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true">
                <path
                  d="M4 2l4 4-4 4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
          </span>
        </button>
      </div>
    </div>

    <!-- 骨架屏只在「确实没有任何内容」时出现：科目切换 / 手动刷新都保留旧卡片，
         否则内容区先塌陷再画浅色骨架条，切换瞬间会白闪一下 -->
    <div v-if="loading && !silentLoading && !cards.length" class="loading-wrap">
      <el-skeleton :rows="3" animated />
    </div>

    <el-empty
      v-else-if="!cards.length && !silentLoading"
      description="暂无内容，点击右上角添加"
    />

    <!-- 编辑模式工具栏：多选删除 + 当前年级的编辑 / 删除 -->
    <div v-else-if="editMode" class="edit-toolbar">
      <el-checkbox
        class="edit-select-all"
        :model-value="allChecked"
        :indeterminate="someChecked"
        @change="onToggleSelectAll"
      >
        全选
      </el-checkbox>
      <span class="edit-selected">已选 {{ selectedKeys.length }} 项</span>
      <div class="edit-toolbar-actions">
        <el-button
          size="small"
          type="danger"
          :disabled="!selectedKeys.length"
          @click="deleteSelected"
        >
          删除所选
        </el-button>
        <el-button size="small" :icon="Edit" :disabled="!activeGrade" @click="renameCurrentGrade">
          编辑年级
        </el-button>
        <el-button
          size="small"
          type="danger"
          plain
          :disabled="!activeGrade"
          @click="deleteCurrentGrade"
        >
          删除年级
        </el-button>
      </div>
    </div>

    <div v-if="cards.length" class="card-grid">
      <!-- 编辑模式：只有按住左上角手柄才拖动（鼠标 / 触屏一致）；data-* 供命中检测 -->
      <unit-card
        v-for="card in cards"
        :key="card.key"
        :data-drag-type="editMode ? 'unit' : null"
        :data-drag-key="editMode ? card.key : null"
        :class="{
          'drag-source': dragState.active && dragState.key === card.key,
          'drag-over':
            dragState.active && dragState.overKey === card.key && dragState.key !== card.key,
          'drag-over-before':
            dragState.active &&
            dragState.overKey === card.key &&
            dragState.key !== card.key &&
            !dragState.overAfter,
          'drag-over-after':
            dragState.active &&
            dragState.overKey === card.key &&
            dragState.key !== card.key &&
            dragState.overAfter,
        }"
        :style="cardDragStyle(card)"
        :ref="(el) => setCardRef(el, card.key)"
        @drag-start="onCardPointerDown(card, $event)"
        @pointerdown="onCardFallbackPointerDown(card, $event)"
        :title="card.title"
        :subtitle="card.subtitle"
        :count="card.count"
        :audio-count="card.audioCount"
        :listen-count="card.listenCount"
        :study-count="card.studyCount"
        :subject="card.subject"
        :grade="card.grade"
        :unit="card.unit"
        :editing="editMode"
        :selected="selectedKeys.includes(card.key)"
        @check-status="onCardCheckStatus(card, $event)"
        @listen="openBoard(card)"
        @study="openStudy(card)"
        @edit="openEdit(card)"
        @delete="removeCard(card)"
        @order="openOrder(card)"
        @preview="openPreview(card)"
        @toggle-select="toggleSelect(card)"
        @clear-study="clearStudyCount(card)"
        @clear-listen="clearListenCount(card)"
      />
    </div>

    <!-- 听写播放弹窗 -->
    <el-dialog
      v-model="boardVisible"
      :show-close="false"
      align-center
      append-to-body
      class="dictation-dialog"
      modal-class="dictation-overlay"
      @close="onBoardCloseStop"
      @opened="onBoardOpened"
      @closed="onBoardClosed"
    >
      <template #header>
        <div class="dict-header">
          <div class="dict-back-row">
            <el-button
              class="dict-back-btn"
              :icon="ArrowLeft"
              circle
              @click="boardVisible = false"
            />
            <el-popover
              v-model:visible="volumePopover"
              :width="48"
              trigger="manual"
              placement="bottom"
              popper-class="dict-volume-popover"
            >
              <template #reference>
                <el-button
                  class="dict-volume-btn"
                  :icon="boardVolume === 0 ? Mute : Bell"
                  circle
                  @click.stop="volumePopover = !volumePopover"
                />
              </template>
              <div class="dict-volume-panel">
                <el-slider
                  v-model="boardVolume"
                  vertical
                  height="160px"
                  :min="0"
                  :max="100"
                  :step="1"
                  :format-tooltip="(v) => v + '%'"
                />
              </div>
            </el-popover>
          </div>
          <div class="dict-header-title">{{ boardTitle }}</div>
        </div>
      </template>
      <dictation-board
        ref="boardRef"
        :subject="active.subject"
        :grade="active.grade"
        :unit="active.unit"
        :mode="active.mode"
        :resume-ids="boardResumeIds"
        :filter-ids="boardFilterIds"
        :volume="boardVolume"
        :has-prev-unit="hasPrevUnit"
        :has-next-unit="hasNextUnit"
        @finished="onBoardFinished"
        @started="onBoardStarted"
        @switch-unit="onSwitchUnit"
        @study-count="onStudyCount"
      />
    </el-dialog>

    <!-- 待检续听选择：居中双按钮，无多余文字；点空白或右上角 X 取消 -->
    <Teleport to="body">
      <div v-if="resumeDialogVisible" class="resume-mask" @click="onResumeClose">
        <div class="resume-card" @click.stop>
          <button class="resume-close" type="button" aria-label="关闭" @click="onResumeClose">×</button>
          <div class="resume-actions">
            <button class="resume-btn resume-btn--primary" @click="onResumeChoice('resume')">
              继续听写
            </button>
            <button class="resume-btn resume-btn--ghost" @click="onResumeChoice('restart')">
              重新听写
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- 重听选项：存在听写错误词时，让用户选择"只听错误词语"或"重新听全部" -->
    <Teleport to="body">
      <div v-if="relistenDialogVisible" class="resume-mask" @click="onRelistenClose">
        <div class="resume-card" @click.stop>
          <button class="resume-close" type="button" aria-label="关闭" @click="onRelistenClose">×</button>
          <div class="resume-actions">
            <button class="resume-btn resume-btn--ghost" @click="onRelistenChoice('all')">
              {{ relistenMode === 'study' ? '重新学全部' : '重新听全部' }}
            </button>
            <button class="resume-btn resume-btn--primary" @click="onRelistenChoice('wrong')">
              {{ relistenMode === 'study' ? '只学错误的词语' : '只听错误的词语' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- 添加弹窗 -->
    <add-word-dialog v-model="addVisible" :subject="subject" @added="onAdded" />

    <!-- 词语管理弹窗（编辑） -->
    <word-table-dialog
      v-model="editVisible"
      :subject="editTarget.subject"
      :grade="editTarget.grade"
      :unit="editTarget.unit"
      :unit-name="editTarget.name"
      @changed="onEditChanged"
    />

    <!-- 词语预览弹窗（只读：同一张词语表格，无工具栏 / 操作列） -->
    <word-table-dialog
      v-model="previewVisible"
      :subject="previewTarget.subject"
      :grade="previewTarget.grade"
      :unit="previewTarget.unit"
      :unit-name="previewTarget.name"
      readonly
    />

    <!-- 听写批改弹窗（只读，按词语 id 复现听写记录） -->
    <word-order-dialog
      v-model="orderVisible"
      :subject="orderTarget.subject"
      :grade="orderTarget.grade"
      :unit="orderTarget.unit"
      :unit-name="orderTarget.name"
      :last-dictation-time="orderTarget.lastDictationTime"
      :last-dictation-words="orderTarget.lastDictationWords"
      @cleared="onOrderCleared"
    />

    <!-- 手机端搜索弹窗（顶栏只留图标） -->
    <el-dialog
      v-model="searchDialogVisible"
      title="搜索"
      width="min(420px, 92vw)"
      align-center
      append-to-body
      @opened="mobileSearchRef?.focus()"
    >
      <el-input
        ref="mobileSearchRef"
        v-model="searchText"
        size="large"
        placeholder="搜索词语 / 句子 / 单元"
        clearable
        :prefix-icon="Search"
      />
      <template #footer>
        <el-button @click="searchText = ''">清空</el-button>
        <el-button type="primary" @click="searchDialogVisible = false">完成</el-button>
      </template>
    </el-dialog>

    <!-- 词库导出弹窗：导出全部 / 导出模板 + 给 AI 的提示词 -->
    <word-bank-export-dialog
      v-model="exportVisible"
      :loading="exporting"
      :has-units="exportAllUnits.length > 0"
      :unit-count="exportAllUnits.length"
      :subject="subject"
      @export-all="onExportAll"
      @export-template="onExportTemplate"
    />

    <!-- 词库导入弹窗（文件与导出格式一致，科目跟随当前菜单） -->
    <word-bank-import-dialog
      v-model="importVisible"
      :loading="importing"
      :menu-name="subject === 'english' ? '英语听写' : '语文听写'"
      :subject="subject"
      :fallback-grade="importFallbackGrade"
      :fallback-unit="importFallbackUnit"
      @import="onImportConfirm"
    />
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Refresh, Search, ArrowLeft, Mute, Bell, Upload, Download, Edit, Select } from '@element-plus/icons-vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import UnitCard from '@/components/UnitCard.vue'
import DictationBoard from '@/components/DictationBoard.vue'
import AddWordDialog from '@/components/AddWordDialog.vue'
import WordTableDialog from '@/components/WordTableDialog.vue'
import WordOrderDialog from '@/components/WordOrderDialog.vue'
import WordBankExportDialog from '@/components/WordBankExportDialog.vue'
import WordBankImportDialog from '@/components/WordBankImportDialog.vue'
import dictationApi from '@/api/dictation'
import { downloadText, hasNativeFileBridge } from '@/utils/download'
import { WORD_BANK_TEMPLATE, WORD_BANK_TEMPLATE_EN } from '@/utils/wordbank-text'

// 当前科目：来自路由 meta（chinese / english），语文与英语共用本页面
const route = useRoute()
// 企业微信 deep-link：/r/{payload}，payload = base64url(subject|grade|unit|mode)
const deepLinkPayload = computed(() => {
  const p = route.params.payload
  if (!p) return null
  try {
    const b64 = String(p).replace(/-/g, '+').replace(/_/g, '/')
    const bin = atob(b64)
    const raw = decodeURIComponent(escape(bin))
    const [s, g, u, m] = raw.split('|')
    return { subject: s, grade: g, unit: u, mode: m || '' }
  } catch (e) {
    console.warn('[deep-link] payload 解析失败', e)
    return null
  }
})
const subject = computed(() => deepLinkPayload.value?.subject || route.meta.subject || route.meta.module || 'chinese')

// 首页毛玻璃背景：进入本页给 body 加 home-glass，让全局样式把 mesh 渐变铺到 .el-main
onMounted(() => document.body.classList.add('home-glass'))
onBeforeUnmount(() => document.body.classList.remove('home-glass'))

const loading = ref(false)
// 科目切换时的静默加载标记：不发骨架屏、不清空旧卡片，避免中间态白闪
const silentLoading = ref(false)
const cards = ref([])
const allCards = ref([])
// 收集 unit-card 组件实例，用于在学习弹窗关闭后刷新"已学习"状态
const cardRefs = {}
function setCardRef(el, key) {
  if (el) cardRefs[key] = el
  else delete cardRefs[key]
}
const gradeList = ref([])
const activeGrade = ref('')
const searchText = ref('')
const addVisible = ref(false)
// 词库导入 / 导出（仅语文）：导出用多选卡片弹窗，导入读「同格式的单元数组文件」
const exportVisible = ref(false)
const exporting = ref(false)
// 手机端搜索：顶栏只显示一个图标，点开弹窗录入
const searchDialogVisible = ref(false)
const mobileSearchRef = ref(null)
const importing = ref(false)
const importVisible = ref(false)

const boardVisible = ref(false)
const boardRef = ref(null)
// 播放器音量（0-100），与播放器头部音量图标联动，传给 DictationBoard
const boardVolume = ref(80)
const volumePopover = ref(false)
const active = reactive({ grade: '', unit: '', key: '', subject: '', mode: 'dictation' })
const boardTitle = ref('')
// 续听模式：已播放过的词 id 列表，传给 DictationBoard 作为断点（空=全新听写）
const boardResumeIds = ref([])
// 只听部分词（如仅听写错误的词）：传给 DictationBoard 的 filterIds（空/null=听全部）
const boardFilterIds = ref(null)
// 待检弹窗：pendingCard 暂存待处理的单元，resumeDialogVisible 控制双按钮弹窗显隐
const pendingCard = ref(null)
const resumeDialogVisible = ref(false)
// 重听选项弹窗：存在听写错误词时，让用户选择"只听错误词语"或"重新听全部"
const relistenCard = ref(null)
const relistenWrongIds = ref([])
const relistenDialogVisible = ref(false)
// 弹窗模式：'dictation'=重听，'study'=重学（影响按钮文案）
const relistenMode = ref('dictation')

const editVisible = ref(false)
const editTarget = reactive({ grade: '', unit: '', subject: '', name: '' })

// 词语预览（只读）：复用「词语管理」的表格，隐藏工具栏与操作列
const previewVisible = ref(false)
const previewTarget = reactive({ grade: '', unit: '', subject: '', name: '' })

const orderVisible = ref(false)
const orderTarget = reactive({ grade: '', unit: '', subject: '', name: '', lastDictationTime: '', lastDictationWords: [] })

// ---------------- 编辑模式：多选删除 + 当前年级的编辑 / 删除 ----------------
const editMode = ref(false)
// 选中的卡片 key（形如 chinese-G0001-Y0001），仅对当前可见卡片生效
const selectedKeys = ref([])
const allChecked = computed(
  () => cards.value.length > 0 && selectedKeys.value.length === cards.value.length,
)
const someChecked = computed(
  () => selectedKeys.value.length > 0 && selectedKeys.value.length < cards.value.length,
)
// 当前年级的显示名（编辑年级弹窗的默认值）
const currentGradeName = computed(
  () => gradeList.value.find((g) => g.id === activeGrade.value)?.name || activeGrade.value || '',
)

function toggleEditMode() {
  editMode.value = !editMode.value
  // 退出编辑模式时清空选择，避免下次进入残留
  if (!editMode.value) selectedKeys.value = []
}

function toggleSelect(card) {
  const idx = selectedKeys.value.indexOf(card.key)
  if (idx >= 0) selectedKeys.value.splice(idx, 1)
  else selectedKeys.value.push(card.key)
}

// 全选 / 取消全选（“全选”只针对当前可见卡片）
function onToggleSelectAll(val) {
  selectedKeys.value = val ? cards.value.map((c) => c.key) : []
}

// 卡片列表变化（切年级 / 搜索 / 刷新）后清理已不可见的选中项
watch(cards, () => {
  if (!selectedKeys.value.length) return
  const visible = new Set(cards.value.map((c) => c.key))
  selectedKeys.value = selectedKeys.value.filter((k) => visible.has(k))
})

// 批量删除所选单元（每个单元下的词语一并删除）
async function deleteSelected() {
  const targets = cards.value.filter((c) => selectedKeys.value.includes(c.key))
  if (!targets.length) return
  try {
    await ElMessageBox.confirm(
      `确定删除所选 ${targets.length} 个单元？这些单元下的所有词语将一并删除。`,
      '批量删除',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  let done = 0
  for (const card of targets) {
    try {
      await dictationApi.deleteUnit({
        subject: card.subject,
        grade: card.grade,
        unit: card.unit,
      })
      done += 1
    } catch {
      /* 单个失败不阻断其余删除 */
    }
  }
  if (done) ElMessage.success(`已删除 ${done} 个单元`)
  if (done < targets.length) ElMessage.error(`${targets.length - done} 个单元删除失败`)
  selectedKeys.value = []
  await loadCards()
}

// 编辑当前年级名称：与其它年级同名时，询问「合并 / 仅重命名」
async function renameCurrentGrade() {
  const grade = activeGrade.value
  if (!grade) return
  let input
  try {
    const res = await ElMessageBox.prompt('请输入新的年级名称', '编辑年级', {
      confirmButtonText: '保存',
      cancelButtonText: '取消',
      inputValue: currentGradeName.value,
      inputValidator: (v) => (!!(v || '').trim() || '年级名称不能为空'),
    })
    input = (res?.value || '').trim()
  } catch {
    return
  }
  if (!input) return

  // 同名检测：与其它年级的显示名相同 → 弹窗询问是否合并
  const dup = gradeList.value.find(
    (g) => g.id !== grade && String(g.name || g.id).trim() === input,
  )
  if (dup) {
    let action = 'merge'
    try {
      await ElMessageBox.confirm(
        `已存在同名年级「${dup.name}」，是否合并到该年级？合并后「${currentGradeName.value}」`
          + `下的单元会全部并入「${dup.name}」，本年级将被删除。`,
        '年级同名',
        {
          type: 'warning',
          confirmButtonText: '合并',
          cancelButtonText: '仅重命名',
          distinguishCancelAndClose: true,
        },
      )
    } catch (e) {
      // 点「仅重命名」继续改名；点右上角关闭 / ESC 则中止
      if (e !== 'cancel') return
      action = 'rename'
    }
    if (action === 'merge') {
      try {
        const res = await dictationApi.mergeGrade({
          subject: subject.value,
          from_grade: grade,
          to_grade: dup.id,
        })
        ElMessage.success(
          `已合并到「${dup.name}」` + (res?.moved != null ? `，迁移 ${res.moved} 个单元` : ''),
        )
        selectedKeys.value = []
        activeGrade.value = dup.id
        await loadCards()
      } catch (e) {
        ElMessage.error('合并失败：' + apiErrorText(e))
      }
      return
    }
  }

  try {
    await dictationApi.renameGrade({ subject: subject.value, grade, name: input })
    ElMessage.success('已重命名')
    await loadCards()
  } catch (e) {
    ElMessage.error('重命名失败：' + apiErrorText(e))
  }
}

// 删除当前年级（其下所有单元与词语一并删除）
async function deleteCurrentGrade() {
  const grade = activeGrade.value
  if (!grade) return
  try {
    await ElMessageBox.confirm(
      `确定删除年级「${currentGradeName.value}」？该年级下所有单元与词语将一并删除。`,
      '删除年级',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await dictationApi.deleteGrade({ subject: subject.value, grade })
    ElMessage.success('已删除年级')
    selectedKeys.value = []
    // 置空后由 loadCards 自动选中剩余年级中的第一个
    activeGrade.value = ''
    await loadCards()
  } catch (e) {
    ElMessage.error('删除失败：' + apiErrorText(e))
  }
}

async function loadCards() {
  loading.value = true
  try {
    const data = await dictationApi.listUnits()
    const list = []
    const subjectName = (s) => (s === 'english' ? '英语' : s === 'chinese' ? '语文' : s)
    for (const subj of Object.keys(data)) {
      const grades = data[subj] || []
      for (const g of grades) {
        for (const u of g.units || []) {
          list.push({
            key: `${subj}-${g.id}-${u.id}`,
            title: u.name,
            subtitle: `${subjectName(subj)} · ${g.name}`,
            subject: subj,
            grade: g.id,
            unit: u.id,
            count: u.count || 0,
            audioCount: u.audioCount != null ? u.audioCount : 0,
            listenCount: u.listenCount || 0,
            studyCount: u.studyCount || 0,
            // 听写判定状态：'' 未判定 / 'pass' 合格 / 'fail' 重听（合格卡片排到列表后面）
            checkStatus: u.checkStatus || '',
            lastDictationTime: u.lastDictationTime || '',
            lastDictationWords: u.lastDictationWords || [],
          })
        }
      }
    }
    // 顺序完全采用后端返回：年级按 grades.sort_order、单元按 units.sort_order
    // （后端 list_units_with_stats 已是 ORDER BY sort_order, unit_id）。
    // 这里千万不能再按 unit_id / 名称重排一遍，否则编辑模式拖拽排序保存成功后
    // 一刷新就还原，表现为「拖了没反应」。
    allCards.value = list
    // 年级分类：仅显示当前科目下实际有单元的年级（无卡片的空年级不显示）
    const grades = data[subject.value] || []
    gradeList.value = grades.map((g) => ({ id: g.id, name: g.name }))
    // 选中的年级必须属于当前科目：科目无内容、或残留上一科目的年级时，重置为空/第一个年级
    if (!gradeList.value.some((g) => g.id === activeGrade.value)) {
      activeGrade.value = gradeList.value.length ? gradeList.value[0].id : ''
    }
    applyGradeFilter()
  } finally {
    loading.value = false
  }
}

// 刷新按钮：重新拉取卡片列表（保留当前年级筛选与搜索词）
async function refreshCards() {
  try {
    await loadCards()
    ElMessage.success('已刷新')
  } catch (e) {
    ElMessage.error('刷新失败：' + (e?.message || '请稍后再试'))
  }
}

// 过滤卡片：
// - 未搜索时，按选中年级（当前科目）过滤，实现年级分类浏览；
// - 搜索时，跨越所有科目与年级，只按关键词匹配卡片名称。
function applyGradeFilter() {
  const kw = (searchText.value || '').trim().toLowerCase()
  let list = allCards.value
  if (kw) {
    // 搜索模式：匹配所有科目、年级的卡片名称
    list = list.filter((c) => (c.title || '').toLowerCase().includes(kw))
  } else {
    // 浏览模式：始终限定当前科目。
    // 注意：activeGrade 为空（当前科目下无任何单元）时，必须返回空列表，
    // 否则会把其它科目的卡片显示到当前科目界面上。
    list = list.filter(
      (c) => c.subject === subject.value && !!activeGrade.value && c.grade === activeGrade.value,
    )
  }
  cards.value = applyPassLast(list)
}

// 「合格」的卡片排到列表后面：判定为 pass 说明该单元听写已完成，
// 后续重点关注还没合格的单元。稳定排序（保持各自原有相对顺序）。
// 注意：编辑模式也照样排序，否则「点编辑顺序就跳一下」会很突兀；
// 代价是合格卡片只能是最后几个之间互相调整。
function applyPassLast(list) {
  const normal = []
  const passed = []
  for (const c of list) {
    if (c.checkStatus === 'pass') passed.push(c)
    else normal.push(c)
  }
  return passed.length ? normal.concat(passed) : list
}

// 卡片判定状态变化（合格 / 重听）：写回卡片数据并立即重排，
// 判定完一关闭弹窗，合格的那张卡就落到列表后面，无需手动刷新
function onCardCheckStatus(card, status) {
  if (!card) return
  const next = status || ''
  if (card.checkStatus === next) return
  card.checkStatus = next
  applyGradeFilter()
}

// 切换年级分类或输入搜索词时实时过滤（排序规则与编辑模式无关，进出编辑模式顺序不变）
watch([activeGrade, searchText], applyGradeFilter)

// 语文/英语共用本组件（vue-router 会复用实例，onMounted 不重跑），
// 切换科目时必须主动重新加载，否则会残留上一科目的卡片。
// 这里刻意「不」提前清空 activeGrade / cards：置空会让列表先塌陷成空态，
// 紧接着 loading 又把骨架屏画出来（浅色骨架条一闪而过），
// 所以改为静默加载——旧卡片保持到新数据返回，由 loadCards 内部校验年级归属并重算列表。
watch(subject, async () => {
  searchText.value = ''
  editMode.value = false
  selectedKeys.value = []
  silentLoading.value = true
  try {
    await loadCards()
  } catch (e) {
    // 兜住异常：否则会变成未捕获的 Promise 拒绝（控制台红字 + 静默无提示）
    ElMessage.error('加载失败：' + apiErrorText(e))
  } finally {
    silentLoading.value = false
    // 兜底：加载失败时旧卡片可能还属于上一科目，清掉避免与当前菜单不一致
    if (cards.value.some((c) => c.subject !== subject.value)) cards.value = []
  }
})

// ---------------- 词库导出（语文） ----------------
// 「导出全部」= 当前菜单（语文）所有年级下所有卡片，不受当前筛选 / 搜索影响
const exportAllUnits = computed(() =>
  allCards.value
    .filter((c) => c.subject === subject.value)
    .map((c) => ({ grade: c.grade, unit: c.unit })),
)

// 当前菜单名（语文 / 英语），用于导出文件名，避免两个菜单的文件混在一起
const menuLabel = computed(() => (subject.value === 'english' ? '英语' : '语文'))

function stamp() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}`
}

function exportFileName() {
  // 纯文本格式（年级 / 单元 / 词语行），所以用 .txt
  return `SLHub-${menuLabel.value}词库-${stamp()}.txt`
}

// 导出接口用 responseType:'text'，出错时 response.data 是 JSON 字符串，这里统一取出 detail
function apiErrorText(e, fallback = '请稍后再试') {
  const data = e?.response?.data
  if (typeof data === 'string' && data) {
    try {
      const parsed = JSON.parse(data)
      if (parsed?.detail) return String(parsed.detail)
    } catch {
      return data.slice(0, 120)
    }
  }
  if (data?.detail) return String(data.detail)
  return e?.message || fallback
}

async function onExportAll() {
  const units = exportAllUnits.value
  if (!units.length) return
  exporting.value = true
  try {
    const text = await dictationApi.exportWordBank({ subject: subject.value, units })
    // 防御：旧版后端会把 JSON 当文本返回，这里拦一下，避免下载到格式不对的文件
    if (/^\s*[{[]/.test(text)) {
      throw new Error('后端版本较旧（导出的是 JSON），请更新后端后重试')
    }
    exportVisible.value = false
    // APK 内弹原生「保存到」对话框；浏览器（Chrome/Edge）弹「另存为」对话框，都能选文件夹
    const saved = await downloadText(exportFileName(), text, 'text/plain;charset=utf-8')
    // APK 内保存结果由原生 Toast 提示，这里不重复弹
    if (saved && !hasNativeFileBridge()) {
      ElMessage.success(`已导出 ${units.length} 个卡片的全部词语`)
    }
  } catch (e) {
    ElMessage.error('导出失败：' + apiErrorText(e))
  } finally {
    exporting.value = false
  }
}

// 导出模板：只下载格式示例，用来让 AI 按同样格式生成（文件名带当前菜单，英语用英文模板）
async function onExportTemplate() {
  exportVisible.value = false
  const tpl = subject.value === 'english' ? WORD_BANK_TEMPLATE_EN : WORD_BANK_TEMPLATE
  const saved = await downloadText(
    `SLHub-${menuLabel.value}词库模板.txt`,
    tpl,
    'text/plain;charset=utf-8',
  )
  if (saved && !hasNativeFileBridge()) {
    ElMessage.success(`已导出「${menuLabel.value}」词库模板，可交给 AI 按此格式生成`)
  }
}

// ---------------- 词库导入（语文） ----------------
// 文件格式与导出完全一致（单元数组，年级 / 卡片名都写在文件里），科目跟随当前菜单；
// 若文件只是纯词语数组，则落到「当前年级的第一个卡片」上（兜底）。
const importFallbackGrade = computed(() => activeGrade.value || gradeList.value[0]?.id || '')
const importFallbackUnit = computed(() => {
  const grade = importFallbackGrade.value
  const card = allCards.value.find((c) => c.subject === subject.value && c.grade === grade)
  return card?.title || '未命名单元'
})

async function onImportConfirm(payload) {
  const units = payload?.units || []
  if (!units.length) return
  importing.value = true
  try {
    const res = await dictationApi.importWordBank({ subject: subject.value, units })
    const added = res?.added || 0
    const skipped = res?.skipped || 0
    const created = res?.created_units || 0
    ElMessage.success(
      `导入完成：新增 ${added} 个词语`
        + (created ? `，新建 ${created} 个卡片` : '')
        + (skipped ? `，跳过重复 ${skipped} 个` : ''),
    )
    importVisible.value = false
    await loadCards()
    // 定位到导入的年级，方便立刻看到新卡片
    const targetGrade = res?.grades?.[0] || units[0]?.grade || ''
    if (targetGrade && gradeList.value.some((g) => g.id === targetGrade)) {
      activeGrade.value = targetGrade
    }
  } catch (e) {
    ElMessage.error('导入失败：' + apiErrorText(e))
  } finally {
    importing.value = false
  }
}

async function openBoard(card) {
  active.grade = card.grade
  active.unit = card.unit
  active.subject = card.subject
  active.key = card.key
  active.mode = 'dictation'
  // 默认听写整个单元的词；若在重听弹窗选"只听错误词语"，
  // 会由 onRelistenChoice 重新设置 boardFilterIds，否则保持全部。
  boardFilterIds.value = null

  // 状态从后端读取，跨设备一致（不再依赖 localStorage）
  let remoteStatus = ''
  try {
    const res = await dictationApi.getCheckStatus(card.subject, card.grade, card.unit)
    remoteStatus = res?.check_status || ''
  } catch {}

  // 三态处理：
  //  - 已合格(pass) / 已不合格(fail)：已检查过，点击听写必须直接清空重新听，不弹窗。
  //  - 有听写记录但尚未检查（待检/中途退出）：弹窗让用户选择「继续听写 / 重新听写」。
  //  - 全新（无记录）：直接开始。
  const isChecked = remoteStatus === 'pass' || remoteStatus === 'fail'
  const isPending = !isChecked && card.listenCount > 0

  // 有听写记录（待检或已检查）：先读取逐词听写结果，判断是否听错过词。
  // 若存在错误词，弹出「重听选项」让用户选择"只听错误词语"或"重新听全部"；
  // 没有错误词则按原逻辑（待检→续听弹窗，其余→直接重新听写）。
  if (isPending || isChecked) {
    const wrongIds = await getWrongIds(card)
    if (wrongIds.length) {
      relistenCard.value = card
      relistenWrongIds.value = wrongIds
      relistenMode.value = 'dictation'
      relistenDialogVisible.value = true
      return
    }
  }

  if (isPending) {
    // 待检：弹出自定义双按钮对话框，等用户选择后续听或重新听写
    pendingCard.value = card
    resumeDialogVisible.value = true
    return
  }
  // 非待检（合格/不合格/全新）：直接按"重新听写"处理并打开
  await applyChoice(card, 'restart')
}

// 读取该单元听写记录中标记为"错误"(false) 的词 id 列表
async function getWrongIds(card) {
  try {
    const r = await dictationApi.getWordResults(card.subject, card.grade, card.unit)
    const results = (r && r.results) || r || {}
    return Object.keys(results)
      .filter((k) => results[k] === false)
      .map((k) => Number(k))
  } catch {
    return []
  }
}

// 根据选择执行：resume=续听（保留记录+读断点），restart=重新听写（清空）
async function applyChoice(card, choice) {
  // 默认听全部；若为"只听错误词"，由 onRelistenChoice 在调用前设置 boardFilterIds
  if (choice !== 'restart') boardFilterIds.value = null
  if (choice === 'resume') {
    // 续听：保留数据库记录，读取已播放的词 id 作为断点
    let resumeIds = []
    try {
      const r = await dictationApi.getPlayedOrder(card.subject, card.grade, card.unit)
      resumeIds = r?.words || []
    } catch {}
    // 兜底：若边播边写未写入（极端情况），用卡片上一次整批记录的 playedOrder（id 列表）
    if (!resumeIds.length && card.lastDictationWords?.length) {
      resumeIds = card.lastDictationWords
    }
    boardResumeIds.value = resumeIds
  } else {
    // 重新听写：清空旧记录、逐词结果(word_results)与 check 状态（写回后端）
    boardResumeIds.value = []
    // 先清空逐词听写结果（✔/✖），避免旧标记残留导致 check_status 被误判
    await dictationApi
      .saveWordResults({ subject: card.subject, grade: card.grade, unit: card.unit, results: {} })
      .catch(() => {})
    await dictationApi
      .setCheckStatus({
        subject: card.subject,
        grade: card.grade,
        unit: card.unit,
        status: '',
      })
      .catch(() => {})
    window.dispatchEvent(new CustomEvent('slhub:check-changed', { detail: {} }))
    await dictationApi
      .resetDictation({
        subject: card.subject,
        grade: card.grade,
        unit: card.unit,
      })
      .catch(() => {})
    // 重新听写：旧听写照片立即删除，避免与新一轮听写记录对不上
    await dictationApi
      .deleteRecordImage(card.subject, card.grade, card.unit)
      .catch(() => {})
  }
  await loadCards()

  boardTitle.value = `${card.subtitle} · ${card.title} ${active.mode === 'study' ? '学习' : '听写'}`
  boardVisible.value = true
  // 在用户点击手势的同步链内预激活音频上下文，
  // 避免后续异步播放被浏览器自动播放策略拦截（否则会弹出"点击开始听写"）。
  try {
    const unlock = new Audio()
    unlock.volume = 0
    unlock.play().catch(() => {})
  } catch {
    /* 忽略：仅用于解锁自动播放 */
  }
}

function onResumeChoice(choice) {
  resumeDialogVisible.value = false
  const card = pendingCard.value
  pendingCard.value = null
  if (!card) return
  applyChoice(card, choice)
}

// 重听/重学选项弹窗选择：两条完全独立的链路，互不影响对方按钮
//  - 重听（dictation）：清空旧听写记录后重新听写（'wrong' 仅听错误词，'all' 全听）
//  - 重学（study）：直接打开学习界面学习，严禁触碰听写记录，
//                  因此"重听"按钮与"重学"红色按钮状态都保持不变
function onRelistenChoice(choice) {
  const card = relistenCard.value
  relistenDialogVisible.value = false
  relistenCard.value = null
  if (!card) return
  if (relistenMode.value === 'study') {
    active.grade = card.grade
    active.unit = card.unit
    active.subject = card.subject
    active.key = card.key
    active.mode = 'study'
    // 只学错误词：传入错误词 id 作为过滤；重新学全部则过滤为空
    boardFilterIds.value = choice === 'wrong' ? relistenWrongIds.value.slice() : null
    relistenWrongIds.value = []
    boardTitle.value = `${card.subtitle} · ${card.title} 学习`
    boardVisible.value = true
  } else {
    boardFilterIds.value = choice === 'wrong' ? relistenWrongIds.value.slice() : null
    relistenWrongIds.value = []
    applyChoice(card, 'restart')
  }
}

// 弹窗被关闭（点遮罩空白 / ESC 等）且未做选择：关闭弹窗并清空待处理卡片，不打开听写
function onResumeClose() {
  resumeDialogVisible.value = false
  pendingCard.value = null
}

// 重听选项弹窗关闭（未做选择）：关闭弹窗，不打开听写
function onRelistenClose() {
  relistenDialogVisible.value = false
  relistenCard.value = null
  relistenWrongIds.value = []
  boardFilterIds.value = null
}

function onBoardOpened() {
  boardRef.value?.load()
}

// 学习界面顶部「上一组 / 下一组」：同年级下的单元卡片顺序列表与相邻可用性
const unitSiblings = computed(() => {
  const list = allCards.value.filter(
    (c) => c.subject === active.subject && c.grade === active.grade,
  )
  return { list, idx: list.findIndex((c) => c.unit === active.unit) }
})
const hasPrevUnit = computed(() => unitSiblings.value.idx > 0)
const hasNextUnit = computed(() => {
  const { list, idx } = unitSiblings.value
  return idx >= 0 && idx < list.length - 1
})

// 切到相邻单元卡片：更新 active 后让播放器重新加载该单元的词
async function onSwitchUnit(delta) {
  const { list, idx } = unitSiblings.value
  const next = list[idx + delta]
  if (idx < 0 || !next) return
  active.grade = next.grade
  active.unit = next.unit
  active.subject = next.subject
  active.key = next.key
  boardResumeIds.value = []
  boardFilterIds.value = null
  boardTitle.value = `${next.subtitle} · ${next.title} ${active.mode === 'study' ? '学习' : '听写'}`
  await nextTick()
  boardRef.value?.load?.()
}

// ---------------- 编辑模式：卡片拖动排序（Pointer Events） ----------------
// 唯一入口是卡片左上角的拖动手柄（UnitCard 内部 @pointerdown 后 emit('drag-start')），
// 鼠标与触屏行为一致：按卡片其余位置既不拖动也不选中，避免和多选手势互相抢。
// 拖动中源卡片跟随指针位移，落点用 elementsFromPoint 命中目标卡片，松手整表保存顺序。
const dragState = reactive({
  active: false,
  key: '',
  overKey: '',
  // 落点是在目标卡片之后（true）还是之前（false）
  overAfter: false,
  sx: 0,
  sy: 0,
  dx: 0,
  dy: 0,
  pointerId: null,
})

// 源卡片跟随指针的位移（拖动中才有）
// pointer-events: none 很关键：源卡片跟着指针走，若不穿透，elementFromPoint
// 永远命中源卡片自己，落点算不出来，松手就不重排（表现为「拖了没反应」）
function cardDragStyle(card) {
  if (!dragState.active || dragState.key !== card.key) return null
  return {
    transform: `translate(${dragState.dx}px, ${dragState.dy}px) scale(0.97)`,
    zIndex: 6,
    cursor: 'grabbing',
    pointerEvents: 'none',
  }
}

// 拖动期间的指针监听：挂在 document 捕获阶段。
// 不依赖 setPointerCapture（个别内核在元素 pointer-events:none 后会丢捕获事件），
// 也不怕卡片内任何元素 stopPropagation —— 捕获阶段最先经过 document，必然收得到。
const DRAG_LISTEN_OPTS = { passive: false, capture: true }

// 摘掉拖动期间挂在 document 上的三个监听（必须与 add 时的 options 完全一致）
function stopDragListeners() {
  document.removeEventListener('pointermove', onDragMove, DRAG_LISTEN_OPTS)
  document.removeEventListener('pointerup', onDragEnd, DRAG_LISTEN_OPTS)
  document.removeEventListener('pointercancel', onDragEnd, DRAG_LISTEN_OPTS)
}

// 兜底入口：UnitCard 的手柄 emit 万一没生效，卡片根的 pointerdown 仍能兜住。
// 只有按在 .drag-handle 上才继续，卡片其余位置直接返回（不拖动、也不选中）。
function onCardFallbackPointerDown(card, ev) {
  if (!editMode.value) return
  const target = ev.target
  if (!target || !target.closest || !target.closest('.drag-handle')) return
  onCardPointerDown(card, ev)
}

// 由 UnitCard 的拖动手柄 emit('drag-start') 调用：能走到这里就说明是从手柄按下的
function onCardPointerDown(card, ev) {
  if (!editMode.value) return
  if (ev.pointerType === 'mouse' && ev.button !== 0) return

  dragState.key = card.key
  dragState.overKey = ''
  dragState.overAfter = false
  dragState.active = false
  dragState.sx = ev.clientX
  dragState.sy = ev.clientY
  dragState.dx = 0
  dragState.dy = 0
  dragState.pointerId = ev.pointerId
  document.addEventListener('pointermove', onDragMove, DRAG_LISTEN_OPTS)
  document.addEventListener('pointerup', onDragEnd, DRAG_LISTEN_OPTS)
  document.addEventListener('pointercancel', onDragEnd, DRAG_LISTEN_OPTS)
}

// 卸载时摘掉可能还挂着的拖动监听（例如拖到一半切走页面），避免回调泄漏
onBeforeUnmount(stopDragListeners)

function onDragMove(ev) {
  if (dragState.pointerId != null && ev.pointerId !== dragState.pointerId) return
  const dx = ev.clientX - dragState.sx
  const dy = ev.clientY - dragState.sy
  if (!dragState.active) {
    // 超过 6px 才算拖动，避免按下手柄时的一点点抖动就整卡位移
    if (Math.hypot(dx, dy) < 6) return
    dragState.active = true
    document.body.classList.add('sorting-active')
  }
  ev.preventDefault()
  dragState.dx = dx
  dragState.dy = dy
  // 拖到视口上下边缘时自动滚动，长列表也能拖到屏幕外的位置。
  // 首页的滚动发生在 .main-inner（overflow-y:auto）里而不是 window 上，
  // 只滚 window 的话拖到边缘毫无反应，所以优先滚内容区容器。
  const edge = 90
  const scroller = document.querySelector('.main-inner')
  const scrollTarget =
    scroller && scroller.scrollHeight > scroller.clientHeight ? scroller : window
  if (ev.clientY < edge) scrollTarget.scrollBy(0, -14)
  else if (ev.clientY > window.innerHeight - edge) scrollTarget.scrollBy(0, 14)
  // 命中目标卡片（逐层穿透，排除源卡片自身；源卡片已 pointer-events:none）
  const stack =
    typeof document.elementsFromPoint === 'function'
      ? document.elementsFromPoint(ev.clientX, ev.clientY)
      : [document.elementFromPoint(ev.clientX, ev.clientY)]
  let holder = null
  for (const node of stack) {
    const candidate = node && node.closest ? node.closest('[data-drag-type]') : null
    if (
      candidate &&
      candidate.dataset.dragType === 'unit' &&
      candidate.dataset.dragKey !== dragState.key
    ) {
      holder = candidate
      break
    }
  }
  if (holder) {
    dragState.overKey = holder.dataset.dragKey
    // 落点在目标卡片的前半还是后半：同排看左右，不同排看上下
    const rect = holder.getBoundingClientRect()
    const midY = rect.top + rect.height / 2
    const sameRow = Math.abs(ev.clientY - midY) < rect.height / 4
    dragState.overAfter = sameRow
      ? ev.clientX > rect.left + rect.width / 2
      : ev.clientY > midY
  } else {
    dragState.overKey = ''
  }
}

async function onDragEnd(ev) {
  stopDragListeners()
  const { active, key, overKey, overAfter, pointerId } = dragState
  // 先无条件复位状态：多指场景下不匹配的 pointerup 也不能留下「半拖动」
  // （active 卡在 true、body 停在 grabbing 光标），否则下一次拖动会带着旧位移
  dragState.active = false
  dragState.overKey = ''
  dragState.overAfter = false
  dragState.key = ''
  dragState.dx = 0
  dragState.dy = 0
  dragState.pointerId = null
  document.body.classList.remove('sorting-active')
  if (ev && pointerId != null && ev.pointerId !== pointerId) return
  if (!active || !overKey || overKey === key) return
  await reorderUnits(key, overKey, overAfter)
}

// 年级排序（箭头）：把第 index 个年级前移 / 后移一位后保存
async function moveGrade(index, delta) {
  const ids = gradeList.value.map((g) => g.id)
  const to = index + delta
  if (index < 0 || to < 0 || to >= ids.length) return
  ids.splice(to, 0, ids.splice(index, 1)[0])
  try {
    await dictationApi.reorderGrades({ subject: subject.value, order: ids })
    await loadCards()
  } catch (e) {
    ElMessage.error('年级排序失败：' + apiErrorText(e))
  }
}

// 单元排序：把源卡片插到目标卡片之前 / 之后（after=true 表示之后），只存当前年级
async function reorderUnits(fromKey, toKey, after = false) {
  // 搜索态是跨年级的混合列表，顺序无意义
  if ((searchText.value || '').trim()) {
    ElMessage.info('搜索状态下不能调整顺序，请先清空搜索')
    return
  }
  if (!activeGrade.value) return
  const fromCard = cards.value.find((c) => c.key === fromKey)
  const toCard = cards.value.find((c) => c.key === toKey)
  if (!fromCard || !toCard || fromCard.unit === toCard.unit) return
  const units = cards.value.map((c) => c.unit)
  units.splice(units.indexOf(fromCard.unit), 1)
  let to = units.indexOf(toCard.unit)
  if (to < 0) return
  if (after) to += 1
  units.splice(to, 0, fromCard.unit)
  try {
    await dictationApi.reorderUnits({
      subject: subject.value,
      grade: activeGrade.value,
      order: units,
    })
    await loadCards()
  } catch (e) {
    ElMessage.error('单元排序失败：' + apiErrorText(e))
  }
}

// 编辑模式卡片按钮：清除学习次数（只把计数清零，不动掌握词语）
async function clearStudyCount(card) {
  try {
    await ElMessageBox.confirm(
      `确定将「${card.title}」的学习次数清零？已掌握的词语不会被清除。`,
      '清除学习次数',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await dictationApi.clearStudy({
      subject: card.subject,
      grade: card.grade,
      unit: card.unit,
    })
    // 通知卡片刷新「已学习」按钮状态（掌握记录已清空）
    window.dispatchEvent(new CustomEvent('slhub:mastered-changed'))
    ElMessage.success('已清除学习次数')
    await loadCards()
  } catch (e) {
    ElMessage.error('清除失败：' + apiErrorText(e))
  }
}

// 编辑模式卡片按钮：清除听写次数（次数归零 + 清空最近听写记录 / 检查状态）
async function clearListenCount(card) {
  try {
    await ElMessageBox.confirm(
      `确定清除「${card.title}」的听写次数？最近听写时间与记录会一并清除。`,
      '清除听写次数',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await dictationApi.resetDictation({
      subject: card.subject,
      grade: card.grade,
      unit: card.unit,
    })
    window.dispatchEvent(new CustomEvent('slhub:check-changed', { detail: {} }))
    ElMessage.success('已清除听写次数')
    await loadCards()
  } catch (e) {
    ElMessage.error('清除失败：' + apiErrorText(e))
  }
}

// 后端判定「全部掌握」并把学习次数 +1 后，直接更新对应单元卡片
function onStudyCount(times) {
  const item = allCards.value.find((c) => c.key === active.key)
  if (item) item.studyCount = Number(times) || 0
}

// 关闭播放界面瞬间停掉音频/朗读/计时：播放弹窗不是 destroy-on-close，组件不会卸载，
// 不在关闭时主动暂停的话，退出后音乐会一直在后台播放
function onBoardCloseStop() {
  boardRef.value?.pause?.()
}

// 学习模式：弹出听写界面，但词语常显、不自动报、需手动点读
async function openStudy(card) {
  active.grade = card.grade
  active.unit = card.unit
  active.subject = card.subject
  active.key = card.key
  active.mode = 'study'
  // 默认学习整个单元的词；若在下方重学弹窗选"只学错误词语"，
  // 会由 onRelistenChoice 重新设置 boardFilterIds，否则保持全部。
  boardFilterIds.value = null

  // 若已有听写记录且存在错误词，弹出「重学选项」让用户选择"只学错误词语"或"重新学全部"；
  // 没有错误词则直接打开学习界面。
  if (card.listenCount > 0) {
    const wrongIds = await getWrongIds(card)
    if (wrongIds.length) {
      relistenCard.value = card
      relistenWrongIds.value = wrongIds
      relistenMode.value = 'study'
      relistenDialogVisible.value = true
      return
    }
  }
  boardTitle.value = `${card.subtitle} · ${card.title} 学习`
  boardVisible.value = true
}

// 首次播放即记录一次（+1 次数）：仅听写模式记录，使听写按钮变"待检"。
// 学习/重学（study）与 edit（词语管理）模式不记录听写次数，按钮状态不受影响。
// 注意：这里不传词序。词序由「关闭弹窗时的播放顺序回写」统一维护，
// 若在这里传单个词 id，会把 words 列覆盖成只有 1 个词，
// 导致「已听写过的词语排到后面」判定用的 heard 列表严重不全。
async function recordOnce() {
  if (active.mode === 'study' || active.mode === 'edit') return
  const card = cards.value.find((c) => c.key === active.key)
  if (!card) return
  try {
    const res = await dictationApi.recordDictation({
      subject: card.subject,
      grade: card.grade,
      unit: card.unit,
    })
    if (res && res.times != null) {
      card.listenCount = res.times
      card.lastDictationTime = res.lastDictationTime || card.lastDictationTime || ''
      if (res.words) card.lastDictationWords = res.words
    } else {
      card.listenCount = (card.listenCount || 0) + 1
    }
  } catch {
    card.listenCount = (card.listenCount || 0) + 1
  }
}

// 整轮听完时由组件触发（记录已在首次播放时完成，这里无需重复）
function onBoardFinished() {}

// 首次真正播放一个词时触发。两种模式的播放各自只控制各自的按钮（写死分离）：
//  - 听写模式：记一次听写次数，仅听写按钮变"待检"（recordOnce 内部仅 dictation 记录）
//  - 学习/重学模式：派发 study-started 事件，仅学习按钮进入"学习中"，绝不碰听写按钮
function onBoardStarted() {
  if (active.mode === 'study') {
    const card = cards.value.find((c) => c.key === active.key)
    if (card) {
      window.dispatchEvent(
        new CustomEvent('slhub:study-started', {
          detail: { subject: card.subject, grade: card.grade, unit: card.unit },
        })
      )
    }
  } else {
    recordOnce()
  }
}

function onBoardClosed() {
  // 学习/重学模式：不触碰任何听写数据（不写词序、不记次数），仅刷新"已学习"状态。
  // 学习按钮的"已学习"态在进入学习播放时（study-started）即置位并保持，无需在此清除。
  if (active.mode === 'study') {
    if (active.key && cardRefs[active.key]) {
      cardRefs[active.key].refresh?.()
    }
    return
  }
  // 听写模式：次数已在首次播放（onBoardStarted -> recordOnce）时 +1，这里不再重复记录。
  // 仅兜底同步本次实际播放过的词顺序，用于"听写记录"展示与续听断点。
  const played = boardRef.value?.getPlayedOrder?.()
  if (played && played.length) {
    const card = cards.value.find((c) => c.key === active.key)
    if (card) {
      dictationApi
        .savePlayedOrder({
          subject: card.subject,
          grade: card.grade,
          unit: card.unit,
          words: played,
        })
        .catch(() => {})
      card.lastDictationWords = played
    }
  }
  // 学习弹窗里标记"已掌握"后，关闭时刷新对应卡片的"已学习"状态
  if (active.key && cardRefs[active.key]) {
    cardRefs[active.key].refresh?.()
  }
  active.grade = ''
  active.unit = ''
  active.subject = ''
  active.key = ''
  active.mode = 'dictation'
}

function openEdit(card) {
  editTarget.grade = card.grade
  editTarget.unit = card.unit
  editTarget.subject = card.subject
  editTarget.name = card.title
  editVisible.value = true
}

// 预览：只读展示该单元全部词语（与「词语管理」同一张表格，无操作栏）
function openPreview(card) {
  previewTarget.grade = card.grade
  previewTarget.unit = card.unit
  previewTarget.subject = card.subject
  previewTarget.name = card.title
  previewVisible.value = true
}

function openOrder(card) {
  orderTarget.grade = card.grade
  orderTarget.unit = card.unit
  orderTarget.subject = card.subject
  orderTarget.name = card.title
  orderTarget.lastDictationTime = card.lastDictationTime || ''
  orderTarget.lastDictationWords = card.lastDictationWords || []
  orderVisible.value = true
}

function onOrderCleared() {
  // 清除听写记录后，重新加载数据以刷新 listenCount
  loadCards()
}

async function removeCard(card) {
  try {
    await ElMessageBox.confirm(`确定删除「${card.title}」？该单元下所有词语将一并删除。`, '删除', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await dictationApi.deleteUnit({
      subject: card.subject,
      grade: card.grade,
      unit: card.unit,
    })
    ElMessage.success('已删除')
    loadCards()
  } catch (e) {
    ElMessage.error('删除失败：' + (e?.message || '请稍后再试'))
  }
}

function onEditChanged(payload) {
  // 若携带新名称，立即同步到对应卡片标题（避免整页 reload 闪烁）。
  // 用全部数据 allCards 查找，避免被搜索/年级过滤后找不到。
  if (payload && payload.name && editTarget.unit) {
    const card = allCards.value.find((c) => c.subject === editTarget.subject && c.grade === editTarget.grade && c.unit === editTarget.unit)
    if (card) card.title = payload.name
    // 当前可见列表若含该卡片也同步更新
    const visible = cards.value.find((c) => c.subject === editTarget.subject && c.grade === editTarget.grade && c.unit === editTarget.unit)
    if (visible) visible.title = payload.name
  }
  loadCards()
}

// 后台生成进度（元数据补全 + 音频生成）轮询展示
const genTasks = ref([])
let genTimer = null

async function pollProgress() {
  try {
    const list = await dictationApi.getGenerateProgress()
    genTasks.value = Array.isArray(list) ? list : []
  } catch {
    genTasks.value = []
  }
  // 将进行中任务的实时进度同步到对应卡片（覆盖 audioCount，使卡片进度条实时推进）
  if (genTasks.value.length) {
    for (const t of genTasks.value) {
      const card = cards.value.find((c) => c.grade === t.grade && c.unit === t.unit)
      if (card) card.audioCount = Math.min(t.total, t.done)
    }
  } else if (genTimer) {
    // 所有任务完成，刷新一次以获取真实 audioCount
    loadCards()
  }
  // 有进行中的任务才继续轮询，否则停止计时器（省请求）
  if (genTasks.value.length > 0) {
    genTimer = setTimeout(pollProgress, 1000)
  } else {
    genTimer = null
  }
}

function startProgressPolling() {
  if (genTimer) return
  pollProgress()
}

function stopProgressPolling() {
  if (genTimer) {
    clearTimeout(genTimer)
    genTimer = null
  }
}

// 添加词语后启动进度轮询（任务结束会自动停止）
function onAdded() {
  loadCards()
  startProgressPolling()
}

onMounted(async () => {
  await loadCards()
  handleRecordDeepLink()
  startProgressPolling()
})

// 企业微信通知 deep-link：访问 /r/{payload}（或旧式 /?subject=&grade=&unit&record=1）时自动打开对应单元的记录弹窗
function handleRecordDeepLink() {
  // 优先从 path 编码 payload 解析（企业微信不会清洗 path）
  let s, g, u, mode
  if (deepLinkPayload.value) {
    s = deepLinkPayload.value.subject
    g = deepLinkPayload.value.grade
    u = deepLinkPayload.value.unit
    mode = deepLinkPayload.value.mode
  } else {
    // 兼容旧式 query 形式
    const q = route.query
    if (q.record !== '1') return
    s = q.subject
    g = q.grade
    u = q.unit
    mode = q.mode || ''
  }
  if (!s || !u) return
  console.info('[deep-link] 解析到参数 subject=%s grade=%s unit=%s mode=%s', s, g, u, mode || '')
  // 优先精确匹配（含 grade），失败则退化为 subject+unit 匹配（提高鲁棒性）
  let card = allCards.value.find(
    (c) => c.subject === s && c.grade === g && c.unit === u,
  )
  if (!card) {
    card = allCards.value.find((c) => c.subject === s && c.unit === u)
  }
  if (!card) {
    console.warn('[deep-link] 未找到匹配卡片 subject=%s grade=%s unit=%s', s, g, u)
    ElMessage.warning(`未找到对应听写内容（${s} / ${u}），请确认单元是否存在。`)
    return
  }
  // 确保该单元所属年级在视图中可见，便于用户关闭弹窗后定位
  if (card.grade) activeGrade.value = card.grade
  // mode=words → 词语管理弹窗；其余（含空 mode、查看听写、批改听写）→ 听写批改界面
  if (mode === 'words') {
    openEdit(card)
  } else {
    openOrder(card)
  }
}
// 监听路由变化（覆盖首屏时序 / 应用内跳转场景）
watch(
  () => route.fullPath,
  () => handleRecordDeepLink(),
)

onBeforeUnmount(() => {
  stopProgressPolling?.()
})
</script>

<style scoped>
.dictation-page {
  position: relative;
  z-index: 1;
  padding: 28px 32px;
  min-height: 100%;
}

.page-header {
  margin-bottom: 20px;
}
.header-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}
.search-input {
  flex: 1 1 auto;
  width: auto;
  min-width: 0;
  max-width: 480px;
}
/* iOS 控制中心式玻璃搜索框：更透明、更模糊，透出底层彩色背景 */
.search-input :deep(.el-input__wrapper) {
  background: rgba(255, 255, 255, 0.2);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.45);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.6),
    0 2px 10px rgba(80, 70, 160, 0.12),
    0 0 0 1px rgba(255, 255, 255, 0.35);
}
.search-input :deep(.el-input__wrapper:hover) {
  background: rgba(255, 255, 255, 0.28);
}
.search-input :deep(.el-input__wrapper.is-focus) {
  background: rgba(255, 255, 255, 0.32);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.7),
    0 2px 14px rgba(80, 70, 160, 0.18),
    0 0 0 1px rgba(255, 255, 255, 0.55);
}
.search-input :deep(.el-input__inner) {
  color: #111827;
}
.search-input :deep(.el-input__inner::placeholder) {
  color: rgba(55, 65, 81, 0.75);
}
/* 搜索图标（前缀）在深色背景上加深，保证可见 */
.search-input :deep(.el-input__icon) {
  color: rgba(17, 24, 39, 0.7);
}
.header-top .el-button {
  flex: none;
}
/* 顶栏右侧动作区：导入 / 导出 / 添加 统一尺寸、间距与圆角 */
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  margin-left: auto;
}
.header-actions .el-button {
  margin-left: 0;
  height: 40px;
  border-radius: 12px;
}
/* 手机端专用的搜索图标按钮（透明玻璃圆形），桌面隐藏 */
.search-toggle {
  display: none;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 34px;
  height: 34px;
  padding: 0;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.55);
  background: rgba(255, 255, 255, 0.22);
  -webkit-backdrop-filter: blur(16px) saturate(180%);
  backdrop-filter: blur(16px) saturate(180%);
  color: rgba(17, 24, 39, 0.78);
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.08);
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: background 0.2s ease, transform 0.15s ease;
}
.search-toggle:active {
  background: rgba(255, 255, 255, 0.38);
  transform: scale(0.94);
}
.search-toggle svg {
  display: block;
}

.page-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: #1f2329;
  white-space: nowrap;
}
.page-desc {
  margin: 0;
  font-size: 13px;
  color: #909399;
}
/* 年级分类标签：一行放不下就换行（不横向挤压/溢出） */
.grade-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  width: 100%;
  min-width: 0;
  overflow: visible;
}
.grade-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  /* 允许收缩但不能撑破容器：放不下时由 flex-wrap 换行 */
  flex: 0 1 auto;
  min-width: 0;
  max-width: 100%;
  padding: 7px 18px;
  border: none;
  border-radius: 20px;
  background: linear-gradient(180deg, #ffffff 0%, #f2f4f7 100%);
  color: #5a6573;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: 0 2px 5px rgba(0, 0, 0, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.9);
  transition: all 0.18s ease;
}
.grade-tab:hover {
  color: var(--primary-color, #409eff);
  box-shadow: 0 4px 10px rgba(64, 158, 255, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.9);
  transform: translateY(-1px);
}
.grade-tab:active {
  transform: translateY(1px);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12), inset 0 1px 2px rgba(0, 0, 0, 0.08);
}
.grade-tab.active {
  color: #fff;
  background: linear-gradient(180deg, #5db1ff 0%, #3a8ee6 100%);
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.4), inset 0 1px 0 rgba(255, 255, 255, 0.35);
}
/* 编辑模式：年级用 ◀ ▶ 箭头排序，单元卡片仍可拖动排序 */
.grade-tab-label {
  white-space: nowrap;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.grade-tab-move {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: 2px;
}
.grade-move-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.08);
  color: inherit;
  cursor: pointer;
  transition: background 0.15s ease;
}
.grade-move-btn:hover {
  background: rgba(0, 0, 0, 0.18);
}
/* 选中态是蓝底白字，箭头底色反相才看得清 */
.grade-tab.active .grade-move-btn {
  background: rgba(255, 255, 255, 0.24);
}
.grade-tab.active .grade-move-btn:hover {
  background: rgba(255, 255, 255, 0.4);
}
.grade-move-btn.is-disabled {
  opacity: 0.3;
  cursor: default;
}
.grade-move-btn.is-disabled:hover {
  background: rgba(0, 0, 0, 0.08);
}
.grade-tab.active .grade-move-btn.is-disabled:hover {
  background: rgba(255, 255, 255, 0.24);
}

/* 单元卡片拖动排序的视觉反馈：拖动中的卡片跟随指针（内联 transform），
   这里关掉过渡，避免跟随有延迟 */
.unit-card.drag-source {
  opacity: 0.92;
  transition: none;
  box-shadow: 0 18px 40px rgba(59, 108, 255, 0.28), 0 0 0 2px rgba(99, 102, 241, 0.45);
  cursor: grabbing;
}
.unit-card.drag-over {
  outline: 2px dashed #6366f1;
  outline-offset: 3px;
}
/* 插入位置提示线：插到目标卡片之前 / 之后 */
.unit-card.drag-over-before::after,
.unit-card.drag-over-after::after {
  content: '';
  position: absolute;
  left: 10px;
  right: 10px;
  height: 3px;
  border-radius: 2px;
  background: #6366f1;
}
.unit-card.drag-over-before::after {
  top: 3px;
}
.unit-card.drag-over-after::after {
  bottom: 3px;
}
:global(body.sorting-active) {
  cursor: grabbing;
  -webkit-user-select: none;
  user-select: none;
}
.loading-wrap {
  padding: 20px;
}
/* 编辑模式工具栏：全选 / 已选数量 / 批量与年级操作 */
.edit-toolbar {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 16px;
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.55);
  -webkit-backdrop-filter: blur(18px) saturate(180%);
  backdrop-filter: blur(18px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 8px 22px rgba(80, 70, 160, 0.14);
}
.edit-toolbar .edit-select-all {
  flex: none;
  height: 24px;
}
.edit-toolbar .edit-selected {
  flex: none;
  font-size: 13px;
  color: var(--text-secondary, #6b7280);
}
.edit-toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-left: auto;
}
.edit-toolbar-actions .el-button {
  margin-left: 0;
  border-radius: 10px;
}
.card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 20px;
}
:deep(.dictation-dialog) .el-dialog {
  display: flex;
  flex-direction: column;
  max-height: none;
  padding: 0;
}
:deep(.dictation-dialog) .el-dialog__body {
  /* 桌面端：高度约束在弹窗剩余空间内，由 board 的 height:100% 生效，
     卡片 stretch 不溢出，避免产生上下滚动条 */
  overflow: hidden;
  flex: 1 1 auto;
  min-height: 0;
}

/* ===== 手机端：页面级适配（卡片/页头，scoped 内生效） ===== */
@media (max-width: 768px) {
  .page-header {
    align-items: center;
    margin-bottom: 16px;
  }
  .header-top {
    flex-direction: row;
    align-items: center;
    gap: 10px;
  }
  /* 手机端：搜索框收起为图标，点击弹出录入框 */
  .search-input {
    display: none;
  }
  .search-toggle {
    display: inline-flex;
  }
  /* 手机端：搜索与顶栏按钮都只用图标（导入 / 导出 / 添加 / 刷新 / 编辑 隐藏文字） */
  .header-actions {
    /* 占满搜索图标右侧的剩余宽度，按钮随屏宽自适应 */
    flex: 1 1 auto;
    gap: 6px;
    margin-left: auto;
    min-width: 0;
  }
  .header-actions .el-button {
    /* 图标按钮等分可用宽度：窄屏不挤、宽屏自动变宽 */
    flex: 1 1 0;
    width: auto;
    min-width: 34px;
    height: 34px;
    padding: 0;
    margin-left: 0;
    border-radius: 10px;
    font-size: 16px;
    justify-content: center;
  }
  /* 隐藏按钮文字，只留图标（slot 内的按钮文案） */
  .header-actions .btn-text {
    display: none;
  }
  /* 顶栏图标按钮与搜索按钮统一样式：同圆角、同玻璃质感、同按下反馈 */
  .header-actions .el-button,
  .search-toggle {
    border: 1px solid rgba(255, 255, 255, 0.55);
    background: rgba(255, 255, 255, 0.22);
    -webkit-backdrop-filter: blur(16px) saturate(180%);
    backdrop-filter: blur(16px) saturate(180%);
    color: rgba(17, 24, 39, 0.78);
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.08);
    transition: background 0.2s ease, transform 0.15s ease;
  }
  .header-actions .el-button:hover,
  .search-toggle:hover {
    background: rgba(255, 255, 255, 0.32);
    color: rgba(17, 24, 39, 0.92);
  }
  .header-actions .el-button:active,
  .search-toggle:active {
    background: rgba(255, 255, 255, 0.38);
    transform: scale(0.94);
  }
  /* 编辑模式激活：图标用主色，便于一眼看出当前处于编辑态 */
  .header-actions .el-button.is-on {
    color: #2563eb;
    background: rgba(255, 255, 255, 0.42);
  }
  /* 文字隐藏后图标居中，去掉图标与文字的间距 */
  .header-actions .el-button :deep(span) {
    margin-left: 0;
  }
  /* 搜索按钮与右侧图标按钮同排等宽（同在 header-actions 内按 flex 等分） */
  .search-toggle {
    flex: 1 1 0;
    width: auto;
    height: 34px;
    min-width: 34px;
    padding: 0;
    margin-left: 0;
    border-radius: 10px;
    justify-content: center;
  }
  .page-title {
    font-size: 19px;
  }
  /* 手机端：年级标签一行放不下就换行，尺寸收紧，避免挤压/溢出 */
  .grade-tabs {
    gap: 8px;
    row-gap: 8px;
  }
  .grade-tab {
    padding: 6px 14px;
    font-size: 13px;
    gap: 5px;
    max-width: 100%;
  }
  /* 编辑模式的排序箭头在手机上缩小，避免单个 tab 占满整行 */
  .grade-move-btn {
    width: 16px;
    height: 16px;
  }
  .card-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  /* 手机端：工具栏两行布局（全选 + 已选 一行，操作按钮占满下一行） */
  .edit-toolbar {
    gap: 10px;
    padding: 10px 12px;
    margin-bottom: 12px;
  }
  .edit-toolbar-actions {
    width: 100%;
    margin-left: 0;
    gap: 6px;
  }
  .edit-toolbar-actions .el-button {
    flex: 1 1 0;
    min-width: 0;
    padding: 0 8px;
    font-size: 13px;
  }
  .unit-card {
    text-align: center;
  }
  /* 卡片头（科目 · 年级 / 单元名）与电脑端一致左对齐
     （card-top 在 UnitCard 子组件内部，scoped 样式必须 :deep 才能命中） */
  .unit-card :deep(.card-top) {
    text-align: left;
  }
  .unit-card .card-progress {
    justify-content: center;
  }
  .unit-card .actions {
    justify-content: center;
  }
  .dictation-page {
    /* 沉浸式：本页 .el-main 的 padding 被清成 0（背景光斑要铺满），
       安全区改在这里让位：顶部让出状态栏（--sat），底部让出「底部导航 + 手势条」 */
    padding: calc(var(--sat, 0px) + 16px) 10px calc(76px + var(--sab, 0px));
  }
  /* 手机端：灰色背景块紧贴弹窗外框，消除间距 */
  :deep(.dictation-dialog) .el-dialog__body {
    padding: 2px 0 0;
  }
}
</style>

<!-- 弹窗全局样式：el-dialog 用 append-to-body 挂到 body 下，
     scoped 样式无法命中 teleport 内容，故此处用非 scoped 全局样式 -->
<style>
/* 桌面端：弹窗内部紧凑布局，固定各元素位置 */
.dictation-dialog .el-dialog__header {
  padding: 0;
  margin-right: 0;
  border-bottom: none;
  height: 80px;
  flex: 0 0 80px;
}
.dictation-dialog .el-dialog__header .dict-header {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 0;
  box-sizing: border-box;
}
.dictation-dialog .el-dialog__header .dict-back-row {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  /* 两端对齐，无额外缩进（端点贴弹窗左右边缘） */
  justify-content: space-between;
  height: 44px;
  padding: 0;
  box-sizing: border-box;
}
.dictation-dialog .el-dialog__header .dict-back-btn,
.dictation-dialog .el-dialog__header .dict-volume-btn {
  position: relative;
  width: 40px;
  height: 40px;
  font-size: 20px;
  color: #3a3f4a;
  background: transparent;
  border: none;
  box-shadow:
    0 0 0 1.5px rgba(255, 255, 255, 0.95),
    0 0 12px rgba(255, 255, 255, 0.7),
    0 0 24px rgba(255, 255, 255, 0.4),
    0 0 16px rgba(190, 155, 255, 0.5);
  transition: box-shadow 0.2s, transform 0.1s;
}
/* 中间白色实心圆 */
.dictation-dialog .el-dialog__header .dict-back-btn::before,
.dictation-dialog .el-dialog__header .dict-volume-btn::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 1), 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 0;
}
.dictation-dialog .el-dialog__header .dict-back-btn:hover,
.dictation-dialog .el-dialog__header .dict-volume-btn:hover {
  box-shadow:
    0 0 0 1.5px rgba(255, 255, 255, 1),
    0 0 16px rgba(255, 255, 255, 0.8),
    0 0 28px rgba(255, 255, 255, 0.5),
    0 0 20px rgba(190, 155, 255, 0.65);
}
.dictation-dialog .el-dialog__header .dict-back-btn:active,
.dictation-dialog .el-dialog__header .dict-volume-btn:active {
  transform: scale(0.92);
}
/* 图标置于白心之上 */
.dictation-dialog .el-dialog__header .dict-back-btn :deep(.el-icon),
.dictation-dialog .el-dialog__header .dict-volume-btn :deep(.el-icon) {
  position: relative;
  z-index: 2;
  color: #3a3f4a;
}
.dictation-dialog .el-dialog__header .dict-header-title {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 600;
  color: #1f2329;
  padding: 0 48px 6px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* 遮罩层：默认透明，背景由媒体查询内的渐变提供（避免盖住渐变） */
.el-overlay.dictation-overlay {
  background: transparent !important;
  animation: overlayFadeIn 0.3s ease both;
}
@keyframes overlayFadeIn {
  from { opacity: 0; }
  to   { opacity: 1; }
}
.dictation-dialog .el-dialog__body {
  padding: 20px 0 0;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}
@media (max-width: 1023px) {
  /* 手机/竖屏平板（≤1023px）：听写播放弹窗全屏显示；iPad 横屏（≥1024px）走电脑端布局 */
  /* 内容区顶部不再额外留白：单词卡片 / 播放面板整体贴近上方（原 2vh 会把两张卡片往下推） */
  .dictation-dialog .el-dialog__body { padding-top: 0; }
  .dictation-dialog {
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    margin: 0 !important;
    width: 100vw !important;
    max-width: 100vw !important;
    height: 100vh !important;
    height: 100dvh !important;
    max-height: 100vh !important;
    max-height: 100dvh !important;
    border-radius: 0 !important;
    border: none;
    /* 手机端：渐变背景铺满全屏，底色随词变化；叠加彩色光斑作为磨砂纹理 */
    background:
      radial-gradient(circle at 14% 24%, rgba(120, 110, 255, 0.42), transparent 46%),
      radial-gradient(circle at 86% 30%, rgba(255, 130, 200, 0.34), transparent 48%),
      radial-gradient(circle at 28% 86%, rgba(90, 200, 255, 0.32), transparent 50%),
      radial-gradient(circle at 72% 68%, rgba(255, 200, 120, 0.24), transparent 50%),
      linear-gradient(135deg, var(--bg-a, #8e9cf6) 0%, var(--bg-b, #a9c8ff) 50%, var(--bg-c, #e3b8f0) 100%) !important;
    /* 背景底色随词变化时平滑过渡（@property 已注册 --bg-a/b/c 为 color，可插值） */
    transition: background 0.5s ease;
    display: flex;
    flex-direction: column;
    /* 顶部留白收紧：两张卡片（单词卡片 + 播放面板）整体上移，不再被 32px 额外留白往下推 */
    padding-top: calc(var(--sat, 0px) + 12px);
    padding-bottom: var(--sab, 0px);
  }
  .dictation-dialog .el-dialog__header {
    padding: 0;
    margin-right: 0;
    flex: 0 0 76px;
    height: 76px;
    border-bottom: none;
  }
  .dictation-dialog .el-dialog__header .dict-back-row {
    height: 48px;
    padding: 0;
    justify-content: space-between;
  }
  /* 手机端：返回 / 音量按钮在补偿值基础上再上移一点（更贴近状态栏） */
  .dictation-dialog .el-dialog__header .dict-back-btn,
  .dictation-dialog .el-dialog__header .dict-volume-btn {
    top: -8px;
  }
  .dictation-dialog .el-dialog__header .dict-back-btn {
    width: 40px;
    height: 40px;
    font-size: 20px;
    color: #3a3f4a;
    background: transparent;
    border: none;
    box-shadow:
      0 0 0 1.5px rgba(255, 255, 255, 0.95),
      0 0 12px rgba(255, 255, 255, 0.7),
      0 0 24px rgba(255, 255, 255, 0.4),
      0 0 16px rgba(190, 155, 255, 0.5);
    transition: box-shadow 0.2s, transform 0.1s;
  }
  .dictation-dialog .el-dialog__header .dict-back-btn::before,
  .dictation-dialog .el-dialog__header .dict-volume-btn::before {
    content: '';
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: 30px;
    height: 30px;
    border-radius: 50%;
    background: #ffffff;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 1), 0 2px 8px rgba(0, 0, 0, 0.1);
    z-index: 0;
  }
  .dictation-dialog .el-dialog__header .dict-back-btn:hover,
  .dictation-dialog .el-dialog__header .dict-volume-btn:hover {
    box-shadow:
      0 0 0 1.5px rgba(255, 255, 255, 1),
      0 0 16px rgba(255, 255, 255, 0.8),
      0 0 28px rgba(255, 255, 255, 0.5),
      0 0 20px rgba(190, 155, 255, 0.65);
  }
  .dictation-dialog .el-dialog__header .dict-back-btn:active,
  .dictation-dialog .el-dialog__header .dict-volume-btn:active {
    transform: scale(0.92);
  }
  .dictation-dialog .el-dialog__header .dict-volume-btn {
    width: 40px;
    height: 40px;
    font-size: 20px;
    color: #3a3f4a;
    background: transparent;
    border: none;
    box-shadow:
      0 0 0 1.5px rgba(255, 255, 255, 0.95),
      0 0 12px rgba(255, 255, 255, 0.7),
      0 0 24px rgba(255, 255, 255, 0.4),
      0 0 16px rgba(190, 155, 255, 0.5);
  }
  .dictation-dialog .el-dialog__header .dict-back-btn :deep(.el-icon),
  .dictation-dialog .el-dialog__header .dict-volume-btn :deep(.el-icon) {
    position: relative;
    z-index: 2;
    color: #3a3f4a;
  }
  .dictation-dialog .el-dialog__header .dict-header-title {
    font-size: 15px;
    padding: 0 48px 4px;
  }
  .dictation-dialog .el-dialog__body {
    flex: 1 1 auto;
    min-height: 0;
    padding: 20px 0 0;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    overflow-y: auto;
  }
}

/* 续听选择弹窗：极淡遮罩让白卡片凸显（非大灰背景），接收点空白关闭 */
.resume-mask {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(17, 24, 39, 0.35);
}
.resume-card {
  position: relative;
  width: 320px;
  max-width: 88vw;
  background: #fff;
  border: 1px solid #e8ebf2;
  border-radius: 16px;
  box-shadow: 0 16px 48px rgba(0, 0, 0, 0.28);
  padding: 48px 28px 44px;
}
/* 右上角关闭 X */
.resume-close {
  position: absolute;
  top: 8px;
  right: 10px;
  width: 28px;
  height: 28px;
  border: none;
  background: transparent;
  color: #9aa3b2;
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
  border-radius: 50%;
  transition: background 0.12s ease, color 0.12s ease;
}
.resume-close:hover {
  background: #f1f3f8;
  color: #4a5160;
}
.resume-actions {
  display: flex;
  gap: 14px;
  justify-content: center;
  align-items: center;
  margin-top: 8px;
}
.resume-btn {
  flex: 1 1 0;
  max-width: 130px;
  height: 46px;
  border-radius: 12px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: transform 0.12s ease, box-shadow 0.12s ease, background 0.12s ease;
}
.resume-btn:active {
  transform: translateY(1px) scale(0.98);
}
.resume-btn--primary {
  background: linear-gradient(135deg, #4f8cff, #3b6fe0);
  color: #fff;
  box-shadow: 0 6px 16px rgba(79, 140, 255, 0.35);
}
.resume-btn--primary:hover {
  box-shadow: 0 8px 20px rgba(79, 140, 255, 0.45);
}
.resume-btn--ghost {
  background: #f4f6fb;
  color: #4a5160;
  border-color: #e3e7f0;
}
.resume-btn--ghost:hover {
  background: #eef1f8;
  color: #2c3340;
}
/* 重听选项弹窗提示文字 */
.relisten-tip {
  text-align: center;
  font-size: 14px;
  color: #6b7280;
  margin-bottom: 18px;
  line-height: 1.5;
}

/* ===== 桌面端（min-width 1024px）：固定宽高弹窗卡片，居中显示，含 iPad 横屏 ===== */
@media (min-width: 1024px) {
  /* 背景全屏：渐变铺满整个视口 */
  .el-overlay.dictation-overlay {
    background:
      radial-gradient(circle at 18% 16%, rgba(160, 140, 255, 0.35), transparent 40%),
      radial-gradient(circle at 84% 20%, rgba(120, 180, 255, 0.3), transparent 42%),
      radial-gradient(circle at 70% 80%, rgba(200, 120, 240, 0.3), transparent 44%),
      linear-gradient(135deg, #aebcff 0%, #cfd8ff 46%, #e3d4f6 100%) !important;
    /* 弹窗本身占满 100vw/100vh，遮罩层禁止滚动，避免产生上下滚动条 */
    overflow: hidden !important;
  }
  .el-overlay.dictation-overlay .el-overlay-dialog {
    display: block !important;
  }
  /* 卡片容器：全屏，渐变背景直接挂在 dialog 自身（可靠命中，不依赖 modal-class） */
  .el-overlay.dictation-overlay .el-dialog.dictation-dialog {
    width: 100vw !important;
    height: 100vh !important;
    max-width: 100vw !important;
    max-height: 100vh !important;
    margin: 0 !important;
    border-radius: 0 !important;
    border: none !important;
    /* 桌面端：渐变背景铺满全屏，底色随词变化；叠加彩色光斑作为磨砂纹理 */
    background:
      radial-gradient(circle at 14% 24%, rgba(120, 110, 255, 0.42), transparent 46%),
      radial-gradient(circle at 86% 30%, rgba(255, 130, 200, 0.34), transparent 48%),
      radial-gradient(circle at 28% 86%, rgba(90, 200, 255, 0.32), transparent 50%),
      radial-gradient(circle at 72% 68%, rgba(255, 200, 120, 0.24), transparent 50%),
      linear-gradient(135deg, var(--bg-a, #aebcff) 0%, var(--bg-b, #cfd8ff) 50%, var(--bg-c, #e3d4f6) 100%) !important;
    box-shadow: none !important;
    /* 背景底色随词变化时平滑过渡（@property 已注册 --bg-a/b/c 为 color，可插值） */
    transition: background 0.5s ease;
    display: flex !important;
    flex-direction: column !important;
    padding: 32px !important;
  }
}

/* 播放器音量滑块弹层（popover 渲染到 body，需全局样式） */
.dict-volume-popover.el-popover {
  padding: 10px 8px;
  min-width: 0;
  border: none;
  box-shadow: none;
  background: transparent;
}
.dict-volume-popover.el-popover .el-popover__arrow {
  display: none;
}
.dict-volume-popover .dict-volume-panel {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 160px;
}
.dict-volume-popover .el-slider {
  margin: 0;
}
.dict-volume-popover .el-slider__runway {
  margin: 0;
}

/* 首页毛玻璃背景：铺满整个内容区（.el-main），与听写/学习面板风格一致。
   背景必须放在 .el-main 上，因为 .dictation-page 被 .main-inner 的
   max-width 限制宽度，无法铺满左右两侧。 */
/* 首页毛玻璃背景铺在视口级：App.vue 给 html/body/#app 都设了不透明浅灰背景，
   其中 #app 作为<router-view>根节点包裹整个 Layout 会盖住 body 渐变，
   因此必须把渐变同时应用到 #app（覆盖其浅灰），topbar 与内容区才能统一透出 */
body.home-glass,
body.home-glass #app {
  background:
    radial-gradient(circle at 14% 22%, rgba(120, 110, 255, 0.30), transparent 46%),
    radial-gradient(circle at 86% 28%, rgba(255, 130, 200, 0.24), transparent 48%),
    radial-gradient(circle at 26% 84%, rgba(90, 200, 255, 0.22), transparent 50%),
    radial-gradient(circle at 74% 70%, rgba(255, 200, 120, 0.18), transparent 50%),
    linear-gradient(135deg, var(--bg-a, #8e9cf6) 0%, var(--bg-b, #a9c8ff) 50%, var(--bg-c, #e3b8f0) 100%);
}
/* 顶部菜单：磨砂玻璃（frosted glass）效果，与听写面板按钮质感一致。
   sticky 吸顶，backdrop-filter 会磨到其下方滚动经过的渐变/卡片，玻璃感随滚动增强 */
body.home-glass .topbar {
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  backdrop-filter: blur(24px) saturate(180%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.6);
  /* 顶部内高光 + 底部柔光晕，强化玻璃厚度感 */
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 6px 20px rgba(80, 70, 160, 0.14);
}
body.home-glass .el-main {
  position: relative;
  overflow: hidden;
  /* 渐变已铺在 body 上，这里透明，卡片毛玻璃磨到的是 body 渐变 + 下方光斑层 */
  background: transparent;
  padding: 0 !important;
}
/* 背景光斑缓慢浮动，与听写面板 meshFloat 同款动效 */
body.home-glass .el-main::before {
  content: '';
  position: absolute;
  inset: -15%;
  z-index: 0;
  pointer-events: none;
  background:
    radial-gradient(circle at 30% 40%, rgba(255, 255, 255, 0.25), transparent 40%),
    radial-gradient(circle at 70% 60%, rgba(190, 155, 255, 0.22), transparent 45%);
  animation: homeMeshFloat 16s ease-in-out infinite alternate;
}
/* 内容浮于背景之上；滚动交由 .main-inner 内部处理，避免背景层光斑(inset:-15%)
   把 .el-main 的 scrollWidth/scrollHeight 撑大而产生多余横/纵滚动条 */
body.home-glass .el-main > .main-inner {
  position: relative;
  z-index: 1;
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  /* 禁止浏览器滚动锚定：卡片异步加载 / 路由切换时浏览器会按锚点自动调 scrollTop，
     会把首页内容顶到吸顶菜单下面（看上去与菜单重叠），刷新才恢复 */
  overflow-anchor: none;
}
@keyframes homeMeshFloat {
  0%   { transform: translate3d(0, 0, 0) scale(1); }
  50%  { transform: translate3d(4%, -3%, 0) scale(1.08); }
  100% { transform: translate3d(-3%, 4%, 0) scale(1.03); }
}

</style>

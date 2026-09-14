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
        <el-button
          type="primary"
          :icon="Plus"
          @click="addVisible = true"
        >
          {{ subject === 'english' ? '添加单词' : '添加词语 / 句子' }}
        </el-button>
      </div>
      <!-- 年级分类筛选（直接分类，无"全部"，默认选中第一个年级） -->
      <div class="grade-tabs">
        <button
          v-for="g in gradeList"
          :key="g.id"
          class="grade-tab"
          :class="{ active: activeGrade === g.id }"
          type="button"
          @click="activeGrade = g.id"
        >{{ g.name }}</button>
      </div>
    </div>

    <div v-if="loading" class="loading-wrap">
      <el-skeleton :rows="3" animated />
    </div>

    <el-empty v-else-if="!cards.length" description="暂无内容，点击右上角添加" />

    <div v-else class="card-grid">
      <unit-card
        v-for="card in cards"
        :key="card.key"
        :ref="(el) => setCardRef(el, card.key)"
        :title="card.title"
        :subtitle="card.subtitle"
        :count="card.count"
        :audio-count="card.audioCount"
        :listen-count="card.listenCount"
        :subject="card.subject"
        :grade="card.grade"
        :unit="card.unit"
        @listen="openBoard(card)"
        @study="openStudy(card)"
        @edit="openEdit(card)"
        @delete="removeCard(card)"
        @order="openOrder(card)"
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
        @finished="onBoardFinished"
        @started="onBoardStarted"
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
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Search, ArrowLeft, Mute, Bell } from '@element-plus/icons-vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import UnitCard from '@/components/UnitCard.vue'
import DictationBoard from '@/components/DictationBoard.vue'
import AddWordDialog from '@/components/AddWordDialog.vue'
import WordTableDialog from '@/components/WordTableDialog.vue'
import WordOrderDialog from '@/components/WordOrderDialog.vue'
import dictationApi from '@/api/dictation'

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

const orderVisible = ref(false)
const orderTarget = reactive({ grade: '', unit: '', subject: '', name: '', lastDictationTime: '', lastDictationWords: [] })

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
            lastDictationTime: u.lastDictationTime || '',
            lastDictationWords: u.lastDictationWords || [],
          })
        }
      }
    }
    // 严格按文件夹（单元 id，如 Y0001）排序，不按名称排
    list.sort((a, b) => {
      if (a.grade !== b.grade) return a.grade.localeCompare(b.grade)
      return a.unit.localeCompare(b.unit)
    })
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
  cards.value = list
}

// 切换年级分类或输入搜索词时实时过滤
watch([activeGrade, searchText], applyGradeFilter)

// 语文/英语共用本组件（vue-router 会复用实例，onMounted 不重跑），
// 切换科目时必须主动重置筛选态并重新加载，否则会残留上一科目的卡片。
watch(subject, async () => {
  activeGrade.value = ''
  searchText.value = ''
  await loadCards()
})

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

// 首次播放即记录一次（+1 次数 + 存词序）：仅听写模式记录，使听写按钮变"待检"。
// 学习/重学（study）与 edit（词语管理）模式不记录听写次数，按钮状态不受影响。
async function recordOnce(words) {
  if (active.mode === 'study' || active.mode === 'edit') return
  const card = cards.value.find((c) => c.key === active.key)
  if (!card) return
  const payload = Array.isArray(words) ? words : null
  try {
    const res = await dictationApi.recordDictation({
      subject: card.subject,
      grade: card.grade,
      unit: card.unit,
      words: payload,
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
function onBoardStarted(firstWordId) {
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
    recordOnce(firstWordId != null ? [firstWordId] : [])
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
/* 年级分类标签 */
.grade-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.grade-tab {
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
.loading-wrap {
  padding: 20px;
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
  .search-input {
    flex: 1;
    width: auto;
    max-width: none;
    margin: 0;
  }
  .header-top .el-button {
    flex: none;
  }
  .page-title {
    font-size: 19px;
  }
  .card-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .unit-card {
    text-align: center;
  }
  .unit-card .card-top {
    justify-items: center;
  }
  .unit-card .card-progress {
    justify-content: center;
  }
  .unit-card .actions {
    justify-content: center;
  }
  .dictation-page {
    padding: 16px 10px 4px;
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
  .dictation-dialog {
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
    padding-top: calc(env(safe-area-inset-top, 0) + 32px);
    padding-bottom: env(safe-area-inset-bottom, 0);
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
}
@keyframes homeMeshFloat {
  0%   { transform: translate3d(0, 0, 0) scale(1); }
  50%  { transform: translate3d(4%, -3%, 0) scale(1.08); }
  100% { transform: translate3d(-3%, 4%, 0) scale(1.03); }
}

</style>

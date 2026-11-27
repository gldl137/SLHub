<template>
  <div
    class="unit-card"
    :class="{ 'is-editing': editing, 'is-selected': selected }"
  >
    <!-- 编辑模式：拖动排序手柄（左上角）。
         只有按在手柄上才开始拖动，卡片其余区域不参与拖动也不参与多选；
         手柄 touch-action: none，触屏按住拖动时不会被页面滚动抢走手势 -->
    <span
      v-if="editing"
      class="drag-handle"
      title="拖动排序"
      @pointerdown="onHandlePointerDown"
    >
      <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
        <circle cx="7" cy="5" r="1.5" fill="currentColor" />
        <circle cx="13" cy="5" r="1.5" fill="currentColor" />
        <circle cx="7" cy="10" r="1.5" fill="currentColor" />
        <circle cx="13" cy="10" r="1.5" fill="currentColor" />
        <circle cx="7" cy="15" r="1.5" fill="currentColor" />
        <circle cx="13" cy="15" r="1.5" fill="currentColor" />
      </svg>
    </span>

    <div class="card-ops">
      <!-- 听写批改 / 词语预览：常驻右上角（编辑模式下多选勾选框占据同位置，这里隐藏避免重叠） -->
      <template v-if="!editing">
        <el-button
          class="op-btn order-op"
          type="info"
          :icon="List"
          circle
          plain
          title="听写批改"
          @click.stop="emit('order')"
        />
        <el-button
          class="op-btn preview-op"
          type="info"
          :icon="View"
          circle
          plain
          title="预览词语"
          @click.stop="emit('preview')"
        />
      </template>
      <!-- 编辑模式：右上角勾选框——多选的唯一入口（点卡片其余位置不改变选中） -->
      <el-checkbox
        v-else
        class="card-check"
        :model-value="selected"
        @click.stop
        @change="emit('toggle-select')"
      />
    </div>
    <!-- 卡片顶部只留单元名：科目 / 年级 那行不再显示（subtitle 仍给听写弹窗标题用） -->
    <div class="card-top">
      <h3 class="title">{{ title }}</h3>
    </div>

    <div class="card-progress">
      <span class="audio-count">
        <span v-if="!count">暂无词语</span>
        <span v-else>音频 {{ audioCount }} / {{ count }}</span>
      </span>
      <span class="count-right">
        <!-- 编辑模式：统计文字的位置换成清除按钮（清除学习次数 = 清除掌握词语 + 次数归零） -->
        <template v-if="editing">
          <el-button class="stat-btn stat-btn--study" size="small" @click.stop="emit('clear-study')">
            清除学习次数
          </el-button>
          <el-button class="stat-btn stat-btn--listen" size="small" @click.stop="emit('clear-listen')">
            清除听写次数
          </el-button>
        </template>
        <template v-else>
          <span class="study-count">已学习 {{ studyCount }} 次</span>
          <span class="listen-count-center">已听写 {{ listenCount }} 次</span>
        </template>
      </span>
    </div>

    <div class="actions">
      <!-- 编辑模式：「编辑 / 删除」直接替换「学习 / 听写」的位置（不新起一行） -->
      <template v-if="editing">
        <el-button class="edit-op-btn" :icon="Edit" @click.stop="emit('edit')">
          编辑
        </el-button>
        <el-button class="delete-op-btn" :icon="Delete" @click.stop="emit('delete')">
          删除
        </el-button>
      </template>
      <template v-else>
        <el-button
          class="study-btn"
          :class="studyBtnClass"
          :type="studyBtnType"
          :icon="studyBtnIcon"
          :disabled="!count"
          @click.stop="emit('study')"
        >
          {{ studyBtnText }}
        </el-button>
        <el-button
          class="listen-btn"
          :class="listenBtnClass"
          :type="listenBtnType"
          :icon="listenBtnIcon"
          :disabled="!count"
          @click.stop="emit('listen')"
        >
          {{ listenBtnText }}
        </el-button>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { VideoPlay, Edit, Delete, Reading, Select, List, View, RefreshRight, RefreshLeft, Clock, Warning } from '@element-plus/icons-vue'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  count: { type: Number, default: 0 },
  audioCount: { type: Number, default: 0 },
  listenCount: { type: Number, default: 0 },
  // 已学习次数（口径：该单元词语全部掌握算一次，存后端，跨设备一致）
  studyCount: { type: Number, default: 0 },
  subject: { type: String, default: '' },
  grade: { type: [String, Number], default: '' },
  unit: { type: String, default: '' },
  // 编辑模式：卡片底部出现「编辑 / 删除」，右上角显示多选勾选框
  editing: { type: Boolean, default: false },
  selected: { type: Boolean, default: false },
})
const emit = defineEmits([
  'listen',
  'study',
  'edit',
  'delete',
  'order',
  'preview',
  'toggle-select',
  'clear-study',
  'clear-listen',
  // 只在拖动排序手柄上按下时触发（父组件据此启动拖动）
  'drag-start',
  // 听写判定状态变化（'' / 'pass' / 'fail'），父组件据此把「合格」卡片排到后面
  'check-status',
])

// 已掌握数量：与学习弹窗（DictationBoard）共用后端数据库（dictation_stats 表），
// 跨设备一致，不再依赖浏览器 localStorage
import dictationApi from '../api/dictation'

const masteredCount = ref(0)
const allMastered = ref(false)
// 学习侧错误标记(study_fail)：只在"听写记录判定"时由后端更新（有错→'fail'，全对→''）。
// 重听(reset)不清它，因此"重听不改变学习按钮状态，只有判定(对勾/叉)才能改变"。
const studyFail = ref('')
async function loadMasteredCount() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.getProgress(props.subject, props.grade, props.unit)
    if (!res) return
    // 只有响应明确含对应字段时才更新，避免后端某次响应缺字段(如 study_fail)时
    // 把已读到的状态误清空，导致学习按钮"重学"闪一下变"学习"又闪回。
    if (res.mastered != null) {
      const arr = Array.isArray(res.mastered) ? res.mastered : []
      masteredCount.value = arr.length
      // 必须严格相等（如 24/24、1/1）才算全部掌握，多一个或少一个都不算
      allMastered.value = props.count > 0 && masteredCount.value === props.count
    }
    if (res.study_fail != null) {
      studyFail.value = res.study_fail || ''
    }
  } catch (e) {
    masteredCount.value = 0
    allMastered.value = false
    studyFail.value = ''
  }
}
onMounted(loadMasteredCount)
// 学习弹窗标记已掌握后，关闭弹窗时父组件会更新 count 等 props，
// 这里监听 props 变化并重新读取，确保"已学习"状态即时刷新
watch(
  () => [props.subject, props.grade, props.unit, props.count],
  () => loadMasteredCount(),
)
// 拖动排序手柄按下：只有这里能把拖动事件交给父组件。
// 卡片本体不再绑 click/pointerdown —— 否则「点卡片任意处选中」会和「按住拖动」抢手势，
// 拖动怎么也起不来。多选只走右上角勾选框。
function onHandlePointerDown(ev) {
  if (!props.editing) return
  // 防止手柄上的按下冒泡出去被其它组件当成点击
  ev.stopPropagation()
  emit('drag-start', ev)
}
// 学习弹窗内点"已掌握"时，立即刷新本卡片"已学习"状态（无需关闭弹窗/刷新页面）。
// 若事件携带"当前界面(plan)全部掌握"(planAllMastered)且匹配本卡片，说明本次重学
// （含"只学错误词"）已完成，卡片学习按钮应变为"已学习"（覆盖"重学"红）。
const redoMastered = ref(false)
function onMasteredChanged(e) {
  const d = e?.detail
  if (d && d.subject === props.subject && d.grade === props.grade && d.unit === props.unit) {
    // 当前界面全部掌握 → 重学完成(已学习)；取消掌握导致不再全掌握 → 撤销该标记，重新评估
    redoMastered.value = !!d.planAllMastered
  }
  loadMasteredCount()
}
// 其他组件（听写记录弹窗判定、重置等）修改状态后，通过事件刷新本卡片。
// 学习按钮状态跟随 study_fail（判定时更新）；重听后 study_fail 不清，故学习按钮状态保持。
function onCheckChanged() {
  // 新的听写记录判定会重新评估学习按钮状态，清除"本次重学完成"标记
  redoMastered.value = false
  loadCheckStatus()
  loadMasteredCount()
}
// 暴露给父组件：学习弹窗关闭后主动刷新"已学习"状态
defineExpose({ refresh: loadMasteredCount })

// 检查状态（合格/待检/重听）：从后端读取，跨设备一致
// 不再依赖浏览器 localStorage —— 否则不同设备/浏览器状态各不相同
const checkStatus = ref('')
async function loadCheckStatus() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.getCheckStatus(props.subject, props.grade, props.unit)
    const next = res?.check_status || ''
    const changed = next !== checkStatus.value
    checkStatus.value = next
    // 把状态同步给父组件（卡片列表据此把「合格」的卡片排到后面），值变了才通知
    if (changed) emit('check-status', next)
  } catch {
    // 请求失败也要把「已不是合格」告诉父组件，否则父组件仍按旧的 pass 把卡片排在后面
    const changed = checkStatus.value !== ''
    checkStatus.value = ''
    if (changed) emit('check-status', '')
  }
}
onMounted(loadCheckStatus)
watch(() => [props.subject, props.grade, props.unit], loadCheckStatus)

// 统一注册/移除所有全局事件监听，避免卡片反复挂载卸载导致监听器累积泄漏
onMounted(() => {
  window.addEventListener('slhub:mastered-changed', onMasteredChanged)
  window.addEventListener('slhub:check-changed', onCheckChanged)
})
onBeforeUnmount(() => {
  window.removeEventListener('slhub:mastered-changed', onMasteredChanged)
  window.removeEventListener('slhub:check-changed', onCheckChanged)
})

// 听写按钮：听写记录有数据 = 待检，pass/fail 由用户手动标记
const hasData = computed(() => props.listenCount > 0)
// 学习按钮状态（写死分离，只由学习相关逻辑控制）：
//   本次重学当前界面全掌握(redoMastered) → 已学习（绿，最高优先：重学"只学错误词"
//   掌握所有错误词后，学习按钮变为"已学习"）
//   有学习侧错误标记(studyFail='fail') → 重学（红：有判定错误词需重新学习）
//   听写记录判定全对(studyFail='pass') → 已学习（绿）
//   全部掌握 → 已学习（绿）
//   studyFail 只在听写记录判定时更新，重听不清它，因此重听不改变学习按钮状态
//   其余（无判定标记且未全部掌握）→ 学习（蓝）
const studyBtnText = computed(() => {
  if (redoMastered.value) return '已学习'
  if (studyFail.value === 'fail') return '重学'
  if (studyFail.value === 'pass') return '已学习'
  if (allMastered.value) return '已学习'
  return '学习'
})
const studyBtnType = computed(() => {
  if (redoMastered.value) return 'success'
  if (studyFail.value === 'fail') return 'danger'
  if (studyFail.value === 'pass') return 'success'
  if (allMastered.value) return 'success'
  // "学习"态：不给 type，避免 Element Plus 注入绿色默认样式，使自定义蓝色样式生效
  return ''
})
const studyBtnIcon = computed(() => {
  if (redoMastered.value) return Select
  if (studyFail.value === 'fail') return RefreshLeft
  if (studyFail.value === 'pass') return Select
  if (allMastered.value) return Select
  return Reading
})
const studyBtnClass = computed(() => ({
  'studied': redoMastered.value || (studyFail.value !== 'fail' && (allMastered.value || studyFail.value === 'pass')),
  'need-redo': !redoMastered.value && studyFail.value === 'fail',
}))

const listenBtnText = computed(() => {
  if (checkStatus.value === 'pass') return '合格'
  if (checkStatus.value === 'fail') return '重听'
  if (hasData.value) return '待查'
  return '听写'
})
const listenBtnType = computed(() => {
  if (checkStatus.value === 'pass') return 'warning'
  if (checkStatus.value === 'fail') return 'danger'
  if (hasData.value) return 'info'
  return 'warning'
})
const listenBtnClass = computed(() => ({
  'check-pending': hasData.value && !checkStatus.value,
  'check-pass': checkStatus.value === 'pass',
  'check-fail': checkStatus.value === 'fail',
}))
const listenBtnIcon = computed(() => {
  if (checkStatus.value === 'pass') return Select
  if (checkStatus.value === 'fail') return Warning
  if (hasData.value) return Clock
  return VideoPlay
})
</script>

<style scoped>
.unit-card {
  position: relative;
  border-radius: 20px;
  height: 100%;
  padding: 18px 20px;
  /* 毛玻璃卡片：与听写/学习面板一致的半透明白磨砂质感 */
  background: rgba(255, 255, 255, 0.55);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.6);
  /* 顶部内高光 + 柔和外投影 + 浅紫晕染，玻璃感而不笨重 */
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 10px 30px rgba(80, 70, 160, 0.18),
    0 4px 12px rgba(120, 110, 255, 0.10);
  transition: transform 0.16s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.16s ease;
  /* 拖动排序时避免浏览器选中卡片文字 */
  -webkit-user-select: none;
  user-select: none;
}
.card-ops {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  display: flex;
  gap: 8px;
  opacity: 1;
  visibility: visible;
}
.op-btn {
  flex: none;
}
/* 右上角圆形按钮：玻璃质感（半透明 + 模糊 + 内高光），覆盖 Element Plus 实色 */
.op-btn.el-button.is-circle {
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(10px) saturate(160%);
  backdrop-filter: blur(10px) saturate(160%);
  border: 1px solid rgba(255, 255, 255, 0.7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 4px 10px rgba(80, 70, 160, 0.18);
  color: #4b5563;
}
.op-btn.el-button.is-circle:hover {
  background: rgba(255, 255, 255, 0.62);
}
/* 保留类型色（记录灰）的图标色 */
.op-btn.order-op.el-button { color: #6b7280; }

/* ===== 编辑模式 ===== */
/* 卡片本体不再整体可点（多选只走右上角勾选框、拖动只走左上角手柄） */
.unit-card.is-editing {
  cursor: default;
}
/* 多选勾选框：与右上角圆形按钮同尺寸（32×32）、同圆角、同玻璃底 */
.card-check {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 4px 10px rgba(80, 70, 160, 0.18);
}
.card-check :deep(.el-checkbox__label) {
  display: none;
}
/* 选中态：蓝色描边 + 轻微上浮 */
.unit-card.is-selected {
  border-color: rgba(59, 108, 255, 0.85);
  background: rgba(255, 255, 255, 0.7);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 1),
    0 0 0 2px rgba(59, 108, 255, 0.35),
    0 16px 34px rgba(59, 108, 255, 0.22);
}
/* 编辑模式：「编辑 / 删除」占位与「学习 / 听写」完全一致（同一行、等宽、同厚度） */
.edit-op-btn,
.delete-op-btn {
  flex: 1;
  height: 32px;
  margin-left: 0 !important;
  padding: 0 12px;
  border-radius: 14px;
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 1px;
  border: none;
  transition: transform 0.06s ease, box-shadow 0.06s ease, filter 0.15s ease;
}
/* 编辑：中性玻璃白，弱化存在感 */
.edit-op-btn {
  color: #3a3f4a;
  background: rgba(255, 255, 255, 0.72);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.9),
    0 4px 0 rgba(150, 158, 175, 0.55),
    0 8px 12px rgba(80, 70, 160, 0.16);
}
.edit-op-btn:hover {
  color: #1f2329;
  background: rgba(255, 255, 255, 0.86);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 1),
    0 4px 0 rgba(150, 158, 175, 0.6),
    0 8px 12px rgba(80, 70, 160, 0.2);
}
.edit-op-btn:active {
  transform: translateY(3px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.8),
    0 1px 0 rgba(150, 158, 175, 0.55),
    0 3px 6px rgba(80, 70, 160, 0.16);
}
/* 删除：红色 3D，突出危险操作 */
.delete-op-btn {
  color: #fff;
  background: linear-gradient(180deg, #f87171 0%, #ef4444 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.5),
    0 4px 0 #b91c1c,
    0 8px 12px rgba(185, 28, 28, 0.3);
}
.delete-op-btn:hover {
  color: #fff;
  filter: brightness(1.07);
}
.delete-op-btn:active {
  transform: translateY(3px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.4),
    0 1px 0 #b91c1c,
    0 3px 6px rgba(185, 28, 28, 0.3);
}
.unit-card:hover {
  transform: translateY(-6px) scale(1.015);
  border-color: rgba(255, 255, 255, 0.85);
  background: rgba(255, 255, 255, 0.62);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 1),
    0 18px 38px rgba(80, 70, 160, 0.26),
    0 6px 16px rgba(120, 110, 255, 0.16);
}
.card-top {
  display: flex;
  align-items: center;
  margin-bottom: 14px;
  /* 右上角有两个圆形操作按钮（听写批改 + 预览，32px + 8px 间距 + 12px 边距），
     标题让出这段空间，避免长标题被按钮压住 */
  padding-right: 88px;
}
/* 编辑模式右上角只有一个勾选框，留白收回；左上角让出拖动排序手柄（同为 32px） */
.unit-card.is-editing .card-top {
  padding-right: 44px;
  padding-left: 44px;
}

/* 编辑模式：拖动排序手柄（左上角，尺寸/圆角/底色与右上角勾选框完全一致） */
.drag-handle {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  color: #6b7280;
  background: rgba(255, 255, 255, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 4px 10px rgba(80, 70, 160, 0.18);
  cursor: grab;
  /* 触屏按住手柄拖动时不滚动页面 */
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}
/* 手柄内的图标不单独接收指针事件，pointerdown 的 target 恒为手柄本身 */
.drag-handle svg {
  pointer-events: none;
}
.drag-handle:active {
  cursor: grabbing;
  background: rgba(255, 255, 255, 0.62);
}
.card-top .title {
  min-width: 0;
}
.card-progress {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
  margin-bottom: 14px;
}
.audio-count {
  flex: none;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  white-space: nowrap;
  text-align: left;
}
.title {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: 18px;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* 右侧计数组：已听写 N 次 · 已学习 N 次（并排显示） */
.card-progress .count-right {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.card-progress .listen-count-center {
  text-align: right;
  font-size: 13px;
  font-weight: 400;
  color: var(--text-secondary, #909399);
}
.card-progress .study-count {
  font-size: 13px;
  font-weight: 400;
  color: var(--text-secondary, #909399);
  white-space: nowrap;
}
/* 编辑模式：统计文字换成「清除学习次数 / 清除听写次数」小按钮 */
.card-progress {
  flex-wrap: wrap;
  row-gap: 8px;
}
.card-progress .count-right {
  align-items: center;
  flex-wrap: wrap;
}
.stat-btn {
  height: 24px;
  padding: 0 8px;
  margin-left: 0 !important;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 500;
  background: rgba(255, 255, 255, 0.72);
}
/* 学习相关：蓝色（与页面主色一致） */
.stat-btn--study {
  color: #3a8ee6;
  border: 1px solid rgba(58, 142, 230, 0.4);
}
.stat-btn--study:hover,
.stat-btn--study:focus {
  color: #2b7bd1;
  background: #fff;
  border-color: rgba(43, 123, 209, 0.7);
}
/* 听写相关：红色（清除听写记录） */
.stat-btn--listen {
  color: #e05252;
  border: 1px solid rgba(224, 82, 82, 0.4);
}
.stat-btn--listen:hover,
.stat-btn--listen:focus {
  color: #c0392b;
  background: #fff;
  border-color: rgba(192, 57, 43, 0.7);
}
.actions {
  display: flex;
  gap: 10px;
}
/* ===== 3D 游戏按钮：明显厚度 + 点击下沉 ===== */
/* 学习（品牌蓝） */
.study-btn {
  flex: 1;
  color: #fff;
  font-weight: 800;
  letter-spacing: 1px;
  font-size: 15px;
  border: none;
  border-radius: 14px;
  background: linear-gradient(180deg, #5b8def 0%, #3b6cff 100%);
  /* 顶部高光 + 厚底色（下沉量）+ 落地投影 */
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #2f5be0,
    0 10px 14px rgba(59, 108, 255, 0.35);
  transition: transform 0.06s ease, box-shadow 0.06s ease, filter 0.15s ease;
}
.study-btn:hover {
  color: #fff;
  filter: brightness(1.07);
}
.study-btn:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #2f5be0,
    0 3px 6px rgba(59, 108, 255, 0.35);
}
/* 听写（黄） */
.listen-btn {
  flex: 1;
  color: #fff;
  font-weight: 800;
  letter-spacing: 1px;
  font-size: 15px;
  border: none;
  border-radius: 14px;
  background: linear-gradient(180deg, #fcd34d 0%, #f5a623 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #c97d0a,
    0 10px 14px rgba(201, 125, 10, 0.35);
  transition: transform 0.06s ease, box-shadow 0.06s ease, filter 0.15s ease;
}
.listen-btn:hover {
  color: #fff;
  filter: brightness(1.07);
}
.listen-btn:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #c97d0a,
    0 3px 6px rgba(201, 125, 10, 0.35);
}
/* 全部掌握：学习按钮变绿 */
.study-btn.studied {
  background: linear-gradient(180deg, #34d399 0%, #10b981 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #0a8f63,
    0 10px 14px rgba(10, 143, 99, 0.35);
}
.study-btn.studied:hover {
  color: #fff;
  filter: brightness(1.07);
}
.study-btn.studied:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #0a8f63,
    0 3px 6px rgba(10, 143, 99, 0.35);
}
/* 重学（红）：单元存在听写错误词，提示需重新学习 */
.study-btn.need-redo {
  background: linear-gradient(180deg, #f87171 0%, #ef4444 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.5),
    0 6px 0 #b91c1c,
    0 10px 14px rgba(185, 28, 28, 0.35);
}
.study-btn.need-redo:hover {
  color: #fff;
  filter: brightness(1.07);
}
.study-btn.need-redo:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.4),
    0 1px 0 #b91c1c,
    0 3px 6px rgba(185, 28, 28, 0.35);
}
/* 已听（绿）：覆盖默认黄，使用绿色 + 深绿厚底 */
.listen-btn.listened {
  background: linear-gradient(180deg, #34d399 0%, #10b981 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #0a8f63,
    0 10px 14px rgba(10, 143, 99, 0.35);
}
.listen-btn.listened:hover {
  color: #fff;
  filter: brightness(1.07);
}
.listen-btn.listened:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #0a8f63,
    0 3px 6px rgba(10, 143, 99, 0.35);
}
/* 待检（玫红） */
.listen-btn.check-pending {
  background: linear-gradient(180deg, #f472b6 0%, #ec4899 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #be185d,
    0 10px 14px rgba(236, 72, 153, 0.35);
}
.listen-btn.check-pending:hover { filter: brightness(1.07); }
.listen-btn.check-pending:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #be185d,
    0 3px 6px rgba(236, 72, 153, 0.35);
}
/* 合格（绿色） */
.listen-btn.check-pass {
  background: linear-gradient(180deg, #34d399 0%, #10b981 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #0a8f63,
    0 10px 14px rgba(10, 143, 99, 0.35);
}
.listen-btn.check-pass:hover { filter: brightness(1.07); }
.listen-btn.check-pass:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #0a8f63,
    0 3px 6px rgba(10, 143, 99, 0.35);
}
/* 重听（红色） */
.listen-btn.check-fail {
  background: linear-gradient(180deg, #ff7875 0%, #f5222d 100%);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.55),
    0 6px 0 #a8071a,
    0 10px 14px rgba(245, 34, 45, 0.35);
}
.listen-btn.check-fail:hover { filter: brightness(1.07); }
.listen-btn.check-fail:active {
  transform: translateY(5px);
  box-shadow:
    inset 0 2px 2px rgba(255, 255, 255, 0.45),
    0 1px 0 #a8071a,
    0 3px 6px rgba(245, 34, 45, 0.35);
}
/* 禁用态：压平、去厚度、变灰 */
.study-btn.is-disabled,
.listen-btn.is-disabled {
  filter: grayscale(0.5) opacity(0.55);
  box-shadow: inset 0 2px 2px rgba(255, 255, 255, 0.3), 0 2px 0 rgba(0, 0, 0, 0.15) !important;
  transform: none !important;
  cursor: not-allowed;
}
</style>

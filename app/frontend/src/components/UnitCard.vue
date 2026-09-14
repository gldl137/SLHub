<template>
  <div class="unit-card" ref="rootEl" :class="{ 'card-active': opsActive }" @click="toggleOps">
    <div class="card-ops">
      <el-button
        class="op-btn edit-op"
        type="primary"
        :icon="Edit"
        circle
        plain
        title="编辑"
        @click.stop="emit('edit')"
      />
      <el-button
        class="op-btn del-btn"
        type="danger"
        :icon="Delete"
        circle
        plain
        title="删除"
        @click.stop="emit('delete')"
      />
      <el-button
        class="op-btn order-op"
        type="info"
        :icon="List"
        circle
        plain
        title="听写批改"
        @click.stop="emit('order')"
      />
    </div>
    <div class="card-top">
      <div class="module">{{ subtitle }}</div>
      <h3 class="title">{{ title }}</h3>
    </div>

    <div class="card-progress">
      <span class="audio-count">
        <span v-if="!count">暂无词语</span>
        <span v-else>音频 {{ audioCount }} / {{ count }}</span>
      </span>
      <span class="listen-count-center">已听写 {{ listenCount }} 次</span>
    </div>

    <div class="actions">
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
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { VideoPlay, Edit, Delete, Reading, Select, List, RefreshRight, RefreshLeft, Clock, Warning } from '@element-plus/icons-vue'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  count: { type: Number, default: 0 },
  audioCount: { type: Number, default: 0 },
  listenCount: { type: Number, default: 0 },
  subject: { type: String, default: '' },
  grade: { type: [String, Number], default: '' },
  unit: { type: String, default: '' },
})
const emit = defineEmits(['listen', 'study', 'edit', 'delete', 'order'])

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
// 点击卡片切换编辑/删除图标显隐（替代 hover 显示）
const opsActive = ref(false)
const rootEl = ref(null)
function toggleOps() {
  opsActive.value = !opsActive.value
}
// 点击卡片外部时自动隐藏图标
function onDocClick(e) {
  if (!opsActive.value) return
  if (rootEl.value && !rootEl.value.contains(e.target)) {
    opsActive.value = false
  }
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
    checkStatus.value = res?.check_status || ''
  } catch {
    checkStatus.value = ''
  }
}
onMounted(loadCheckStatus)
watch(() => [props.subject, props.grade, props.unit], loadCheckStatus)

// 统一注册/移除所有全局事件监听，避免卡片反复挂载卸载导致监听器累积泄漏
onMounted(() => {
  document.addEventListener('click', onDocClick)
  window.addEventListener('slhub:mastered-changed', onMasteredChanged)
  window.addEventListener('slhub:check-changed', onCheckChanged)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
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
/* 保留类型色（编辑蓝/删除红/记录灰）的图标色 */
.op-btn.edit-op.el-button { color: #3b6cff; }
.op-btn.del-btn.el-button { color: #ef4444; }
.op-btn.order-op.el-button { color: #6b7280; }
/* 编辑/删除默认隐藏，点击卡片展开后显示；听写记录常显 */
.edit-op,
.del-btn {
  opacity: 0;
  visibility: hidden;
  transition: opacity 0.18s ease, visibility 0.18s ease;
}
.unit-card.card-active .edit-op,
.unit-card.card-active .del-btn {
  opacity: 1;
  visibility: visible;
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
  display: grid;
  grid-template-columns: 1fr auto;
  column-gap: 10px;
  row-gap: 2px;
  align-items: center;
  margin-bottom: 14px;
  padding-right: 8px;
}
.card-top .module {
  grid-column: 1 / -1;
}
.card-top .title {
  grid-column: 1;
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
.module {
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 2px;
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
.card-progress .listen-count-center {
  text-align: right;
  font-size: 13px;
  font-weight: 400;
  color: var(--text-secondary, #909399);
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

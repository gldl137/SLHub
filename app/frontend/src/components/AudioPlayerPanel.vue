<template>
  <div v-if="visible && currentItem" class="player-card">
    <div class="ios-main">
      <div class="player-info">
        <div class="player-word">{{ currentItem.word || '（未命名）' }}</div>
        <div class="player-sub">
          {{ currentItem.translation || currentItem.phonetic || currentItem.pinyin || '' }}
        </div>
      </div>
      <div class="player-ctrl">
        <el-button
          class="player-skip"
          circle
          :icon="DArrowLeft"
          :disabled="items.length <= 1"
          title="上一个"
          @click="prev"
        />
        <el-button
          class="player-main"
          circle
          :icon="playing ? VideoPause : VideoPlay"
          :title="playing ? '暂停' : '播放'"
          @click="toggle"
        />
        <el-button
          class="player-skip"
          circle
          :icon="DArrowRight"
          :disabled="items.length <= 1"
          title="下一个"
          @click="next"
        />
        <el-button
          class="player-skip"
          circle
          :icon="List"
          :disabled="items.length <= 1"
          :title="listOpen ? '收起播放列表' : '展开播放列表'"
          @click="listOpen = !listOpen"
        />
      </div>
      <div
        class="interval-ctrl"
        :class="{ 'is-waiting': countdown > 0 }"
        title="播放全部时每首之间的间隔"
      >
        <span>间隔</span>
        <button type="button" :disabled="interval <= 0 || countdown > 0" @click="changeInterval(-1)">−</button>
        <span class="interval-val">{{ (countdown > 0 ? countdown : interval) + 's' }}</span>
        <button type="button" :disabled="interval >= 10 || countdown > 0" @click="changeInterval(1)">+</button>
      </div>
      <div class="player-progress">
        <div class="player-count">{{ queueIndex + 1 }} / {{ items.length }}</div>
        <div class="ios-track" title="点击跳转进度" @click="seek">
          <div class="ios-fill" :style="{ width: progressPercent + '%' }"></div>
          <div class="ios-thumb" :style="{ left: progressPercent + '%' }"></div>
        </div>
        <div class="player-times">
          <span>{{ formatTime(currentTime) }}</span>
          <span>{{ formatTime(duration) }}</span>
        </div>
      </div>
      <el-button class="player-close" text :icon="Close" title="关闭播放器" @click="close" />
    </div>

    <div v-if="listOpen && items.length > 1" class="ios-playlist">
      <div class="playlist-title">播放列表<span>{{ items.length }} 项</span></div>
      <div ref="listRef" class="playlist-track">
        <button
          v-for="(q, i) in items"
          :key="itemKey(q)"
          type="button"
          class="pl-item"
          :class="{ 'is-current': i === queueIndex }"
          @click="playInternal(i, loopQueue)"
        >
          <span class="pl-num">{{ i + 1 }}</span>
          <span class="pl-word">{{ q.word }}</span>
          <span class="pl-sub">{{ q.translation || q.pinyin || q.phonetic || '' }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import {
  VideoPlay,
  VideoPause,
  DArrowLeft,
  DArrowRight,
  Close,
  List,
} from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'

const props = defineProps({
  items: { type: Array, default: () => [] },
  visible: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'update:visible'])

const queueIndex = ref(0)
const playing = ref(false)
const currentTime = ref(0)
const duration = ref(0)
const interval = ref(6)
const countdown = ref(0)
const listOpen = ref(false)
const listRef = ref(null)
let audio = null
let waitTimer = null
let loopQueue = true
const fallbackTried = new Set()

const currentItem = computed(() => props.items[queueIndex.value] || null)
const progressPercent = computed(() =>
  duration.value > 0 ? Math.min(100, (currentTime.value / duration.value) * 100) : 0
)

function itemKey(item) {
  if (!item) return ''
  return `${item.subject}|${item.grade}|${item.unit}|${item.id}`
}
function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function ensureAudio() {
  if (audio) return audio
  audio = new Audio()
  audio.addEventListener('loadedmetadata', () => { duration.value = Number(audio.duration) || 0 })
  audio.addEventListener('timeupdate', () => { currentTime.value = Number(audio.currentTime) || 0 })
  audio.addEventListener('play', () => { playing.value = true })
  audio.addEventListener('pause', () => { playing.value = false })
  audio.addEventListener('ended', onEnded)
  audio.addEventListener('error', onAudioError)
  return audio
}
function clearWait() {
  if (waitTimer) {
    clearInterval(waitTimer)
    waitTimer = null
  }
  countdown.value = 0
}
function changeInterval(delta) {
  interval.value = Math.max(0, Math.min(10, interval.value + delta))
}
function isPlayingItem(item) {
  return !!currentItem.value && itemKey(currentItem.value) === itemKey(item)
}

async function regenerateAndPlay(item) {
  const key = itemKey(item)
  if (fallbackTried.has(key)) {
    close()
    ElMessage.error('音频加载失败')
    return
  }
  fallbackTried.add(key)
  if (!item || item.id == null || !item.subject || !item.grade || !item.unit) {
    close()
    ElMessage.error('音频播放失败')
    return
  }
  try {
    const res = await dictationApi.generateAudio({
      subject: item.subject,
      grade: item.grade,
      unit: item.unit,
      id: item.id,
    })
    if (res?.status === 'ok' && res.audio) {
      item.audio = res.audio
      playInternal(queueIndex.value, loopQueue, true)
      return
    }
  } catch (e) {
    // 下方统一提示
  }
  close()
  ElMessage.error('音频加载失败')
}

function playInternal(index, loop, reload = true) {
  const item = props.items[index]
  if (!item) return
  clearWait()
  loopQueue = loop
  queueIndex.value = index
  currentTime.value = 0
  duration.value = 0
  fallbackTried.delete(itemKey(item))
  const el = ensureAudio()
  if (reload || el.src !== item.audio) {
    el.src = item.audio
    el.load()
  }
  el.play().catch(() => regenerateAndPlay(item))
}

/** 外部调用：播放指定下标。show=false 时只出声、不显示面板（收藏页单曲播放） */
function playIndex(index, loop = true, show = true) {
  if (show) emit('update:visible', true)
  playInternal(index, loop)
}
function toggle() {
  if (!currentItem.value) return
  const el = ensureAudio()
  if (playing.value) {
    el.pause()
  } else if (el.src) {
    el.play().catch(() => regenerateAndPlay(currentItem.value))
  } else {
    playInternal(queueIndex.value, loopQueue)
  }
}
function prev() {
  if (props.items.length <= 1) return
  playInternal((queueIndex.value - 1 + props.items.length) % props.items.length, loopQueue)
}
function next() {
  if (props.items.length <= 1) return
  playInternal((queueIndex.value + 1) % props.items.length, loopQueue)
}
function seek(e) {
  if (!audio || !duration.value) return
  const rect = e.currentTarget.getBoundingClientRect()
  const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width))
  audio.currentTime = ratio * duration.value
  currentTime.value = audio.currentTime
}
function onEnded() {
  if (loopQueue && queueIndex.value + 1 < props.items.length) {
    const nextIndex = queueIndex.value + 1
    if (interval.value > 0) {
      clearWait()
      countdown.value = interval.value
      waitTimer = setInterval(() => {
        countdown.value -= 1
        if (countdown.value <= 0) {
          clearWait()
          playInternal(nextIndex, loopQueue)
        }
      }, 1000)
    } else {
      playInternal(nextIndex, loopQueue)
    }
  } else {
    close()
  }
}
function onAudioError() {
  const item = currentItem.value
  if (!item) return
  if (loopQueue && queueIndex.value + 1 < props.items.length) {
    playInternal(queueIndex.value + 1, loopQueue)
  } else {
    regenerateAndPlay(item)
  }
}
function stop() {
  clearWait()
  if (audio) audio.pause()
  queueIndex.value = 0
  currentTime.value = 0
  duration.value = 0
  playing.value = false
  loopQueue = true
  listOpen.value = false
  emit('update:visible', false)
}
function close() {
  stop()
  emit('close')
}

watch(queueIndex, async () => {
  await nextTick()
  listRef.value?.querySelector('.pl-item.is-current')?.scrollIntoView({
    behavior: 'smooth', inline: 'center', block: 'nearest',
  })
})
watch(() => props.visible, (visible) => {
  window.dispatchEvent(new CustomEvent(visible ? 'slhub:player-show' : 'slhub:player-hide'))
})
onBeforeUnmount(() => {
  stop()
  window.dispatchEvent(new CustomEvent('slhub:player-hide'))
})

defineExpose({ playIndex, stop, toggle, isPlayingItem, currentItem, playing })
</script>

<style scoped>
.player-card {
  position: relative;
  margin-top: auto;
  padding: 14px 18px 12px;
  border-radius: 22px;
  background-color: rgba(255, 255, 255, 0.9);
  background-color: color-mix(in srgb, var(--surface) 90%, transparent);
  background-image: radial-gradient(rgba(255, 255, 255, 0.5) 0.5px, transparent 0.5px);
  background-size: 3px 3px;
  -webkit-backdrop-filter: blur(24px) saturate(180%) brightness(1.04);
  backdrop-filter: blur(24px) saturate(180%) brightness(1.04);
  border: 1px solid var(--glass-border, rgba(255, 255, 255, 0.7));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 10px 30px rgba(31, 41, 55, 0.14);
  color: var(--text);
}
.ios-main {
  display: flex;
  align-items: center;
  gap: 18px;
}
.player-info {
  min-width: 130px;
  max-width: 220px;
}
.player-word {
  font-size: 17px;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.player-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.player-ctrl {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
}
.player-skip {
  color: var(--text-secondary);
  background: transparent;
  border: none;
}
.player-main {
  width: 44px;
  height: 44px;
  color: #fff;
  background: var(--brand);
  border: none;
  box-shadow: 0 4px 14px rgba(59, 108, 255, 0.28);
}
.interval-ctrl {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: none;
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
}
.interval-ctrl button {
  width: 20px;
  height: 20px;
  padding: 0;
  line-height: 18px;
  border: 1px solid var(--border);
  border-radius: 50%;
  background: var(--surface);
  color: var(--brand);
  cursor: pointer;
}
.interval-ctrl button:disabled {
  opacity: 0.4;
  cursor: default;
}
.interval-val {
  min-width: 24px;
  text-align: center;
  color: var(--brand);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.interval-ctrl.is-waiting {
  color: var(--brand);
}
.interval-ctrl.is-waiting .interval-val {
  font-size: 14px;
  animation: countdownPulse 1s ease-in-out infinite;
}
@keyframes countdownPulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
.player-progress {
  flex: 1;
  min-width: 120px;
}
.player-count {
  font-size: 11px;
  color: var(--text-secondary);
  margin-bottom: 5px;
  font-variant-numeric: tabular-nums;
}
.ios-track {
  position: relative;
  height: 4px;
  border-radius: 2px;
  background: var(--border);
  cursor: pointer;
}
.ios-fill {
  position: absolute;
  left: 0;
  top: 0;
  height: 100%;
  border-radius: 2px;
  background: var(--brand);
}
.ios-thumb {
  position: absolute;
  top: 50%;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--surface);
  box-shadow: var(--shadow-card);
  transform: translate(-50%, -50%);
}
.player-times {
  display: flex;
  justify-content: space-between;
  margin-top: 5px;
  font-size: 11px;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}
.player-close {
  align-self: flex-start;
  flex: none;
  color: var(--text-secondary);
}
.ios-playlist {
  position: absolute;
  left: 0;
  right: 0;
  bottom: calc(100% + 10px);
  z-index: 5;
  padding: 12px 14px;
  border-radius: 18px;
  background-color: rgba(255, 255, 255, 0.9);
  background-color: color-mix(in srgb, var(--surface) 90%, transparent);
  background-image: radial-gradient(rgba(255, 255, 255, 0.5) 0.5px, transparent 0.5px);
  background-size: 3px 3px;
  -webkit-backdrop-filter: blur(24px) saturate(180%) brightness(1.04);
  backdrop-filter: blur(24px) saturate(180%) brightness(1.04);
  border: 1px solid var(--glass-border, rgba(255, 255, 255, 0.7));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 10px 30px rgba(31, 41, 55, 0.14);
}
.playlist-title {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text);
}
.playlist-title span {
  color: var(--text-secondary);
  font-weight: 400;
}
.playlist-track {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 240px;
  overflow-y: auto;
}
.pl-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  border-radius: 12px;
  background: transparent;
  color: var(--text);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease;
}
.pl-item:hover {
  background: var(--brand-soft);
}
.pl-item.is-current {
  background: var(--brand);
  color: #fff;
}
.pl-num {
  flex: none;
  font-size: 11px;
  opacity: 0.7;
  font-variant-numeric: tabular-nums;
}
.pl-word {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pl-sub {
  flex: none;
  max-width: 45%;
  font-size: 11px;
  opacity: 0.7;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 768px) {
  .player-card {
    position: sticky;
    bottom: var(--sab, 0px);
    z-index: 15;
    padding: 12px 14px;
    border-radius: 22px 22px 0 0;
  }
  .ios-main {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas:
      'info close'
      'ctrl interval'
      'progress progress';
    align-items: center;
    gap: 10px 8px;
  }
  .player-info {
    grid-area: info;
    min-width: 0;
    max-width: none;
  }
  .player-ctrl {
    grid-area: ctrl;
    gap: 6px;
  }
  .player-ctrl .el-button {
    flex: 0 0 auto;
    padding: 0;
    margin: 0;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border-radius: 50% !important;
  }
  .player-skip {
    width: 34px !important;
    height: 34px !important;
    min-width: 34px;
  }
  .player-main {
    width: 40px !important;
    height: 40px !important;
    min-width: 40px;
  }
  .interval-ctrl {
    grid-area: interval;
    justify-self: end;
  }
  .interval-ctrl button {
    width: 26px;
    height: 26px;
    line-height: 24px;
  }
  .player-progress {
    grid-area: progress;
    min-width: 0;
  }
  .player-close {
    grid-area: close;
    justify-self: end;
    align-self: start;
  }
  .ios-playlist {
    padding: 10px 12px;
  }
  .playlist-track {
    max-height: 45vh;
  }
  .pl-item {
    padding: 10px;
  }
}
</style>

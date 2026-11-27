<template>
  <div class="favorites-page" :class="{ 'has-player': playerVisible }">
    <div class="page-header">
      <div>
        <h2 class="page-title">我的收藏</h2>
        <p class="page-desc">收藏的音频会在这里逐条展示，点击卡片即可播放。</p>
      </div>
      <div class="page-actions">
        <el-button v-if="items.length" type="primary" :icon="VideoPlay" @click="playAll">
          播放全部
        </el-button>
        <el-button v-if="items.length" plain :icon="Refresh" @click="load">
          刷新
        </el-button>
      </div>
    </div>

    <div v-loading="loading" class="fav-wrap">
      <div v-if="!loading && !items.length" class="fav-empty">
        <el-empty description="还没有收藏的音频，去播放界面点一下星星吧" />
        <el-button type="primary" plain @click="router.push('/english/dictation')">
          去听写
        </el-button>
      </div>

      <ul v-else class="fav-grid">
        <li
          v-for="(item, idx) in items"
          :key="itemKey(item)"
          class="fav-card"
          :class="{ 'is-playing': itemKey(playerItem || {}) === itemKey(item) }"
          @click="playItem(item)"
        >
          <div class="fav-card-top">
            <span class="fav-index">{{ idx + 1 }}</span>
            <span class="fav-tag" :class="item.subject === 'english' ? 'tag-en' : 'tag-zh'">
              {{ item.subject === 'english' ? '英语' : '语文' }}
            </span>
            <div class="fav-card-actions">
              <el-button
                class="fav-wordbook"
                :class="{ 'is-in-wordbook': isWordInWordbooks(item) }"
                circle
                text
                :icon="Collection"
                title="加入单词本"
                @click.stop="openWordbookPicker(item)"
              />
              <el-button
                class="fav-remove"
                circle
                text
                :icon="Delete"
                title="取消收藏"
                @click.stop="removeItem(item)"
              />
            </div>
          </div>
          <div class="fav-word">{{ item.word || '（未命名）' }}</div>
          <div class="fav-pron">{{ item.phonetic || item.pinyin || '　' }}</div>
          <div class="fav-trans">{{ item.translation || '暂无释义' }}</div>
          <div class="fav-source">{{ item.grade }} · {{ item.unit }}</div>
        </li>
      </ul>
    </div>

    <!-- 与单词本共用的底部播放器 -->
    <AudioPlayerPanel
      ref="playerRef"
      :items="queue"
      :visible="playerVisible"
      @update:visible="playerVisible = $event"
      @close="clearQueue"
    />
    <WordbookPicker v-model="wordbookPickerOpen" :word="wordbookPickerWord" />
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { VideoPlay, Delete, Refresh, Collection } from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'
import { favoritesRevision, setFavorite } from '@/utils/favorites-store'
import { isWordInWordbooks, syncWordbookMembers } from '@/utils/wordbook-store'
import WordbookPicker from '@/components/WordbookPicker.vue'
import AudioPlayerPanel from '@/components/AudioPlayerPanel.vue'

const router = useRouter()
const items = ref([])
const loading = ref(false)

// 播放器状态：播放逻辑统一在 AudioPlayerPanel
const queue = ref([])
// 只有「播放全部」才展示底部播放器；点卡片单曲播放时保持隐藏
const playerVisible = ref(false)
const playerRef = ref(null)
const playerItem = computed(() => playerRef.value?.currentItem || null)

function itemKey(item) {
  if (!item) return ''
  return `${item.subject}|${item.grade}|${item.unit}|${item.id}`
}

async function load() {
  loading.value = true
  try {
    const res = await dictationApi.listFavorites()
    items.value = Array.isArray(res?.items) ? res.items : []
    const units = new Map()
    for (const it of items.value) {
      units.set(`${it.subject}|${it.grade}|${it.unit}`, [it.subject, it.grade, it.unit])
    }
    await Promise.all([...units.values()].map((u) => syncWordbookMembers(...u)))
  } catch (e) {
    items.value = []
    ElMessage.error('加载收藏失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

function clearQueue() {
  queue.value = []
  playerVisible.value = false
}
function stop() {
  playerRef.value?.stop()
  clearQueue()
}

function playItem(item) {
  // 点当前正在播放的卡片：暂停 / 继续
  if (playerRef.value?.isPlayingItem(item)) {
    playerRef.value.toggle()
    return
  }
  if (!item.audio) {
    ElMessage.warning('该词语暂无音频')
    return
  }
  playerVisible.value = false
  queue.value = [item]
  nextTick(() => playerRef.value?.playIndex(0, false, false))
}

function playAll() {
  const playable = items.value.filter((i) => !!i.audio)
  if (!playable.length) {
    ElMessage.warning('收藏项暂无可播放音频')
    return
  }
  queue.value = playable
  nextTick(() => playerRef.value?.playIndex(0, true, true))
}

async function removeItem(item) {
  try {
    await setFavorite(
      {
        subject: item.subject,
        grade: item.grade,
        unit: item.unit,
        word_id: item.id,
      },
      false
    )
    if (playerItem.value && itemKey(playerItem.value) === itemKey(item)) stop()
    items.value = items.value.filter((i) => itemKey(i) !== itemKey(item))
    ElMessage.success('已取消收藏')
  } catch (e) {
    ElMessage.error('取消收藏失败')
  }
}

// 单词本：收藏卡片上直接打开选择弹窗
const wordbookPickerOpen = ref(false)
const wordbookPickerWord = ref(null)
function openWordbookPicker(item) {
  if (!item || item.id == null) return
  wordbookPickerWord.value = {
    subject: item.subject,
    grade: item.grade,
    unit: item.unit,
    id: item.id,
    word: item.word || '',
    pinyin: item.pinyin || '',
    phonetic: item.phonetic || '',
    translation: item.translation || '',
    audio: item.audio || '',
  }
  wordbookPickerOpen.value = true
}

// 其他入口（播放器/批改表格）增删收藏后，自动刷新本页列表
watch(favoritesRevision, () => load())

// 与听写首页共用同一套主题渐变背景（--bg-a/b/c + 毛玻璃顶栏）
onMounted(() => {
  document.body.classList.add('home-glass')
  load()
})
onBeforeUnmount(() => {
  document.body.classList.remove('home-glass')
  stop()
})
</script>

<style scoped>
.favorites-page {
  /* home-glass 下 .el-main 的 padding 被置 0，这里自行补齐 */
  padding: 28px;
  /* 撑满内容区：播放器始终落在页面底部（卡片少时也不会紧跟卡片） */
  display: flex;
  flex-direction: column;
  min-height: calc(100vh - 108px);
  min-height: 100%;
}
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}
.page-actions {
  display: flex;
  gap: 8px;
  flex: none;
}
.page-title {
  margin: 0 0 6px;
  font-size: 22px;
  font-weight: 700;
  color: var(--text);
}
.page-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
}

/* ===== 小卡片网格 ===== */
.fav-wrap {
  min-height: 220px;
}
.fav-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 32px 0 12px;
  border-radius: var(--radius);
  background-color: rgba(255, 255, 255, 0.82);
  background-color: color-mix(in srgb, var(--surface) 82%, transparent);
  background-image: radial-gradient(rgba(255, 255, 255, 0.35) 0.5px, transparent 0.5px);
  background-size: 4px 4px;
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid var(--glass-border, var(--border));
  box-shadow: var(--glass-shadow, var(--shadow-card));
}
.fav-grid {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 14px;
}
.fav-card {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 160px;
  padding: 16px 18px;
  border-radius: 24px;
  background-color: color-mix(in srgb, var(--surface) 88%, transparent);
  background-image: linear-gradient(135deg, rgba(255, 255, 255, 0.82) 0%, rgba(228, 249, 245, 0.68) 55%, rgba(220, 236, 255, 0.6) 100%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.78);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.95),
    0 12px 30px rgba(45, 130, 140, 0.16);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
/* 收藏卡片：青绿环形装饰，与单词本的紫蓝光斑区分 */
.fav-card::before {
  content: '';
  position: absolute;
  top: -54px;
  right: -38px;
  width: 156px;
  height: 156px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 35%, rgba(45, 196, 182, 0.36), rgba(59, 130, 246, 0.12) 58%, transparent 72%);
  box-shadow:
    0 0 0 16px rgba(255, 255, 255, 0.12),
    0 0 0 34px rgba(255, 255, 255, 0.08);
}
.fav-card::after {
  content: '';
  position: absolute;
  left: -32px;
  bottom: -50px;
  width: 120px;
  height: 120px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(255, 170, 120, 0.2), transparent 70%);
}
.fav-card > * {
  position: relative;
  z-index: 1;
}
.fav-card:hover {
  transform: translateY(-4px);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.95),
    0 18px 38px rgba(45, 150, 150, 0.24);
}
.fav-card.is-playing {
  border-color: var(--brand);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.95),
    0 14px 32px rgba(59, 108, 255, 0.28);
}
.fav-card-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.fav-index {
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: linear-gradient(135deg, #6c5ce7, #3b6cff);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  flex: none;
  box-shadow: 0 6px 14px rgba(59, 108, 255, 0.28);
}
.fav-tag {
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.66);
  border: 1px solid rgba(255, 255, 255, 0.76);
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
  flex: none;
}
.tag-zh {
  color: var(--brand);
}
.tag-en {
  color: var(--accent);
}
.fav-card-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  flex: none;
}
/* Element Plus 相邻按钮默认有 margin-left，这里贴紧 */
.fav-card-actions .el-button + .el-button {
  margin-left: 0 !important;
}
.fav-remove {
  color: var(--text-secondary);
}
.fav-remove.el-button.is-circle,
.fav-wordbook.el-button.is-circle {
  width: 30px;
  height: 30px;
  min-width: 30px;
  padding: 0;
  background: rgba(255, 255, 255, 0.56);
  -webkit-backdrop-filter: blur(10px) saturate(160%);
  backdrop-filter: blur(10px) saturate(160%);
  border: 1px solid rgba(255, 255, 255, 0.75);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 4px 10px rgba(80, 70, 160, 0.16);
  color: var(--text-secondary);
}
.fav-wordbook.el-button.is-circle {
  color: var(--brand);
}
.fav-wordbook.el-button.is-circle.is-in-wordbook {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.fav-word {
  margin-top: 14px;
  font-size: 20px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: 0.2px;
  color: var(--text);
  word-break: break-word;
}
.fav-pron {
  margin-top: 4px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.35;
  letter-spacing: 0.2px;
  color: var(--brand);
}
.fav-trans {
  margin-top: 8px;
  font-size: 14px;
  line-height: 1.6;
  letter-spacing: 0.1px;
  color: var(--text);
  flex: 1;
}
.fav-source {
  align-self: flex-start;
  margin-top: 10px;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.72);
  font-size: 11px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (max-width: 768px) {
  /* home-glass 下补齐手机端原来的 el-main 内边距（顶部安全区 + 底部导航） */
  .favorites-page {
    padding: calc(var(--sat, 0px) + 12px) 14px calc(84px + var(--sab, 0px));
    min-height: 100%;
  }
  .favorites-page.has-player {
    padding-bottom: var(--sab, 0px);
  }
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }
  .page-actions {
    justify-content: flex-start;
  }
  .fav-grid {
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 12px;
  }
  .fav-card {
    padding: 15px 16px;
  }
  /* 窄卡片头部允许换行，按钮放大触摸区 */
  .fav-card-top {
    flex-wrap: wrap;
    row-gap: 6px;
  }
  .fav-card-top .fav-remove.el-button.is-circle,
  .fav-card-top .fav-wordbook.el-button.is-circle {
    width: 32px;
    height: 32px;
    min-width: 32px;
  }
}
</style>

<!--
  直接刷新 /favorites 时，Dictation.vue 的懒加载 chunk 还没加载，
  它里面的 body.home-glass 全局样式也不存在 -> 背景退回 App.vue 的白色 --bg。
  这里自带一份同款规则，保证收藏页独立打开也有主题渐变背景。
-->
<style>
body.home-glass,
body.home-glass #app {
  background:
    radial-gradient(circle at 14% 22%, rgba(120, 110, 255, 0.3), transparent 46%),
    radial-gradient(circle at 86% 28%, rgba(255, 130, 200, 0.24), transparent 48%),
    radial-gradient(circle at 26% 84%, rgba(90, 200, 255, 0.22), transparent 50%),
    radial-gradient(circle at 74% 70%, rgba(255, 200, 120, 0.18), transparent 50%),
    linear-gradient(135deg, var(--bg-a, #8e9cf6) 0%, var(--bg-b, #a9c8ff) 50%, var(--bg-c, #e3b8f0) 100%);
}
body.home-glass .topbar {
  background: rgba(255, 255, 255, 0.45);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  backdrop-filter: blur(24px) saturate(180%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 6px 20px rgba(80, 70, 160, 0.14);
}
body.home-glass .el-main {
  position: relative;
  overflow: hidden;
  background: transparent;
  padding: 0 !important;
}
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
body.home-glass .el-main > .main-inner {
  position: relative;
  z-index: 1;
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  overflow-anchor: none;
}
@keyframes homeMeshFloat {
  0% { transform: translate3d(0, 0, 0) scale(1); }
  50% { transform: translate3d(4%, -3%, 0) scale(1.08); }
  100% { transform: translate3d(-3%, 4%, 0) scale(1.03); }
}
</style>

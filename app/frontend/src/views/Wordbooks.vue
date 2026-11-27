<template>
  <div class="wordbooks-page" :class="{ 'has-player': playerVisible }">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ currentBook ? currentBook.name : '单词本' }}</h2>
        <p class="page-desc">
          {{ currentBook ? `共 ${detailItems.length} 个词语，点击卡片播放` : '把词语收集成册，像歌单一样逐条播放。' }}
        </p>
      </div>
      <div class="page-actions">
        <el-button v-if="currentBook" plain :icon="DArrowLeft" @click="backToList">返回</el-button>
        <el-button
          v-if="currentBook && playableItems.length"
          type="primary"
          :icon="VideoPlay"
          @click="playAll"
        >
          播放全部
        </el-button>
        <el-button v-if="!currentBook" type="primary" :icon="Plus" @click="openCreate">新建单词本</el-button>
      </div>
    </div>

    <!-- 单词本列表 -->
    <div v-if="!currentBook" v-loading="loading" class="wb-list-wrap">
      <div v-if="!wordbooks.length && !loading" class="wb-empty">
        <el-empty description="还没有单词本，点「新建单词本」开始收集词语" />
      </div>
      <ul v-else class="wb-grid">
        <li v-for="book in wordbooks" :key="book.id" class="wb-card" @click="openBook(book)">
          <div class="wb-card-top">
            <div class="wb-card-name">{{ book.name }}</div>
            <div class="wb-card-actions" @click.stop>
              <el-dropdown trigger="click" :teleported="false" @command="(cmd) => onBookCommand(cmd, book)">
                <el-button text circle :icon="MoreFilled" title="更多" />
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="rename">重命名</el-dropdown-item>
                    <el-dropdown-item command="delete" divided>删除</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </div>
          <div class="wb-card-bottom">
            <span class="wb-card-meta">{{ book.item_count || 0 }} 个词语</span>
            <el-button
              class="wb-play-btn"
              text
              circle
              :icon="VideoPlay"
              title="播放该单词本"
              @click.stop="playBook(book)"
            />
          </div>
        </li>
      </ul>
    </div>

    <!-- 单词本详情：与「词语预览」同款玻璃表格 -->
    <div v-else v-loading="detailLoading" class="wb-detail-wrap">
      <div v-if="!detailItems.length && !detailLoading" class="wb-empty">
        <el-empty description="这个单词本还没有词语，去播放界面或批改表格点「单词本」加入" />
      </div>
      <div v-else class="wb-table-panel">
        <el-table
          v-show="!isCardMode"
          :data="detailItems"
          border
          stripe
          empty-text="暂无词语"
          style="width: 100%"
          :row-class-name="tableRowClass"
        >
          <el-table-column type="index" label="#" width="44" align="center" />
          <el-table-column label="词语" width="150">
            <template #default="{ row }">
              <span class="wb-word" :title="row.audio ? '点击播放' : '暂无音频'" @click="playItem(row)">
                {{ row.word }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="音标/拼音" width="130" align="center">
            <template #default="{ row }">
              <span class="wb-phonetic">{{ row.phonetic || row.pinyin || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="translation" label="注释" min-width="240" header-align="center">
            <template #default="{ row }">
              <div class="wb-trans">{{ row.translation || '—' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="收藏" width="60" align="center" header-align="center">
            <template #default="{ row }">
              <button
                type="button"
                class="wb-fav-btn"
                :class="{ 'is-fav': isWordFav(row) }"
                :title="isWordFav(row) ? '取消收藏' : '收藏该词语'"
                @click="toggleFav(row)"
              >
                <el-icon><component :is="isWordFav(row) ? StarFilled : Star" /></el-icon>
              </button>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="80" align="center">
            <template #default="{ row }">
              <el-button
                text
                circle
                size="small"
                :icon="Delete"
                title="从单词本移除"
                @click="removeItem(row)"
              />
            </template>
          </el-table-column>
        </el-table>

        <ul v-if="isCardMode" class="wb-cards">
          <li
            v-for="(row, idx) in detailItems"
            :key="itemKey(row)"
            class="wb-card-item"
            :class="{ 'is-playing': isRowPlaying(row) }"
          >
            <div class="wb-card-head">
              <span class="wb-card-index">{{ idx + 1 }}</span>
              <span class="wb-card-word" :title="row.audio ? '点击播放' : '暂无音频'" @click="playItem(row)">
                {{ row.word }}
              </span>
              <span class="wb-card-phonetic">{{ row.phonetic || row.pinyin }}</span>
            </div>
            <div class="wb-card-trans">{{ row.translation || '—' }}</div>
            <div class="wb-card-actions">
              <button
                type="button"
                class="wb-fav-btn wb-play-btn"
                :class="{ 'is-playing': isRowPlaying(row) }"
                :title="isRowPlaying(row) && playing ? '暂停' : '播放该词语'"
                @click="playItem(row)"
              >
                <el-icon>
                  <component :is="isRowPlaying(row) && playing ? VideoPause : VideoPlay" />
                </el-icon>
              </button>
              <button
                type="button"
                class="wb-fav-btn"
                :class="{ 'is-fav': isWordFav(row) }"
                :title="isWordFav(row) ? '取消收藏' : '收藏该词语'"
                @click="toggleFav(row)"
              >
                <el-icon><component :is="isWordFav(row) ? StarFilled : Star" /></el-icon>
              </button>
              <el-button
                text
                circle
                size="small"
                :icon="Delete"
                title="从单词本移除"
                @click="removeItem(row)"
              />
            </div>
          </li>
        </ul>
      </div>
    </div>

    <!-- 与收藏页共用的底部播放器 -->
    <AudioPlayerPanel
      ref="playerRef"
      :items="playableItems"
      :visible="playerVisible"
      @update:visible="playerVisible = $event"
      @close="stop"
    />

    <!-- 新建 / 重命名弹窗 -->
    <el-dialog
      v-model="editorVisible"
      :title="editorMode === 'create' ? '新建单词本' : '重命名单词本'"
      width="420px"
      align-center
      append-to-body
      :show-close="false"
      class="glass-dialog wb-editor-dialog"
      modal-class="glass-overlay"
    >
      <el-input v-model="editorName" placeholder="请输入单词本名称" maxlength="40" @keyup.enter="saveEditor" />
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button type="primary" @click="saveEditor">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, MoreFilled, Delete, DArrowLeft, VideoPlay, Star, StarFilled } from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'
import { favoriteIdsFor, syncFavorites, setFavorite } from '@/utils/favorites-store'
import { syncWordbookMembers } from '@/utils/wordbook-store'
import {
  wordbooks,
  wordbooksRevision,
  refreshWordbooks,
  createWordbook,
  renameWordbook,
  deleteWordbook,
} from '@/utils/wordbook-store'
import AudioPlayerPanel from '@/components/AudioPlayerPanel.vue'

const loading = ref(false)
const detailLoading = ref(false)
const currentBook = ref(null)
const detailItems = ref([])
const isCardMode = ref(false)
function updateCardMode() {
  isCardMode.value = window.innerWidth <= 768
}

const editorVisible = ref(false)
const editorMode = ref('create')
const editorName = ref('')
const editingId = ref(null)

const playableItems = computed(() => detailItems.value.filter((i) => !!i.audio))
// 播放逻辑统一在 AudioPlayerPanel
const playerVisible = ref(false)
const playerRef = ref(null)
const playing = computed(() => !!playerRef.value?.playing)

function itemKey(item) {
  if (!item) return ''
  return `${item.subject}|${item.grade}|${item.unit}|${item.id}`
}

// 词条行里的收藏按钮
function tableRowClass({ row }) {
  return isRowPlaying(row) ? 'wb-row-playing' : ''
}
function isRowPlaying(row) {
  return !!(playerVisible.value && playerRef.value?.isPlayingItem(row))
}
function isWordFav(row) {
  return row?.id != null && favoriteIdsFor(row.subject, row.grade, row.unit).has(Number(row.id))
}
function wordPayload(row) {
  return {
    subject: row.subject,
    grade: row.grade,
    unit: row.unit,
    word_id: row.id,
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
  const set = favoriteIdsFor(row.subject, row.grade, row.unit)
  const key = Number(row.id)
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
async function load() {
  loading.value = true
  await refreshWordbooks()
  loading.value = false
}

watch(wordbooksRevision, async () => {
  await refreshWordbooks()
  if (currentBook.value) {
    const fresh = wordbooks.value.find((b) => b.id === currentBook.value.id)
    if (fresh) currentBook.value = fresh
    // 其他入口（播放器/批改/词语预览）刚加入的词，当前详情里也要立即出现
    await loadItems()
  }
})

function openCreate() {
  editorMode.value = 'create'
  editorName.value = ''
  editorVisible.value = true
}
function openRename(book) {
  editorMode.value = 'rename'
  editingId.value = book.id
  editorName.value = book.name
  editorVisible.value = true
}
function onBookCommand(command, book) {
  if (command === 'rename') openRename(book)
  else if (command === 'delete') removeBook(book)
}
async function saveEditor() {
  const name = editorName.value.trim()
  if (!name) {
    ElMessage.warning('请输入名称')
    return
  }
  try {
    if (editorMode.value === 'create') await createWordbook(name)
    else await renameWordbook(editingId.value, name)
    editorVisible.value = false
    ElMessage.success(editorMode.value === 'create' ? '单词本已创建' : '已重命名')
  } catch (e) {
    ElMessage.error('保存失败')
  }
}
async function removeBook(book) {
  try {
    await ElMessageBox.confirm(`确定删除「${book.name}」吗？其中的词语也会被移除。`, '提示', {
      type: 'warning',
    })
    await deleteWordbook(book.id)
    if (currentBook.value?.id === book.id) backToList()
    ElMessage.success('已删除')
  } catch (e) {
    // 取消删除
  }
}

async function openBook(book) {
  stop()
  currentBook.value = book
  await loadItems(book.id)
}
async function playBook(book) {
  stop()
  currentBook.value = book
  await loadItems(book.id)
  if (!playableItems.value.length) {
    ElMessage.warning('该单词本暂无可播放音频')
    return
  }
  playAll()
}
function backToList() {
  stop()
  currentBook.value = null
  detailItems.value = []
}
async function loadItems(bookId = currentBook.value?.id) {
  if (bookId == null) return
  detailLoading.value = true
  try {
    const res = await dictationApi.listWordbookItems(bookId)
    detailItems.value = Array.isArray(res?.items) ? res.items : []
    const units = new Map()
    for (const it of detailItems.value) {
      units.set(`${it.subject}|${it.grade}|${it.unit}`, [it.subject, it.grade, it.unit])
    }
    await Promise.all([
      ...[...units.values()].map((u) => syncFavorites(...u)),
      ...[...units.values()].map((u) => syncWordbookMembers(...u)),
    ])
  } catch (e) {
    // 不在这里清空 detailItems：列表已拿到的数据优先保留，方便排查接口错误
    ElMessage.error(`加载词语失败：${e?.response?.status || e?.message || '请检查后端日志'}`)
  } finally {
    detailLoading.value = false
  }
}
async function removeItem(item) {
  try {
    await dictationApi.removeWordbookItem({
      book_id: currentBook.value.id,
      subject: item.subject,
      grade: item.grade,
      unit: item.unit,
      word_id: item.id,
    })
    if (isRowPlaying(item)) stop()
    detailItems.value = detailItems.value.filter((i) => itemKey(i) !== itemKey(item))
    await refreshWordbooks()
    ElMessage.success('已移除')
  } catch (e) {
    ElMessage.error('移除失败')
  }
}

function stop() {
  playerRef.value?.stop()
  playerVisible.value = false
}
function playItem(item) {
  const idx = playableItems.value.findIndex((i) => itemKey(i) === itemKey(item))
  if (idx < 0) {
    ElMessage.warning('该词语暂无音频')
    return
  }
  if (playerRef.value?.isPlayingItem(item)) {
    playerRef.value.toggle()
    return
  }
  playerVisible.value = true
  nextTick(() => playerRef.value?.playIndex(idx, true, true))
}
function playAll() {
  if (!playableItems.value.length) return
  playerVisible.value = true
  nextTick(() => playerRef.value?.playIndex(0, true, true))
}

onMounted(() => {
  document.body.classList.add('home-glass')
  updateCardMode()
  window.addEventListener('resize', updateCardMode)
  load()
})
onBeforeUnmount(() => {
  document.body.classList.remove('home-glass')
  window.removeEventListener('resize', updateCardMode)
  stop()
})
</script>

<style scoped>
.wordbooks-page {
  padding: 28px;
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
.wb-list-wrap,
.wb-detail-wrap {
  min-height: 220px;
}
/* 与「词语预览」同款玻璃表格 */
.wb-table-panel {
  padding: 12px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.5);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.65);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 8px 24px rgba(80, 70, 160, 0.14);
}
.wb-table-panel :deep(.el-table) {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  --el-table-header-bg-color: rgba(255, 255, 255, 0.35);
  --el-table-border-color: rgba(120, 120, 160, 0.18);
  --el-table-text-color: var(--text);
  --el-table-header-text-color: var(--text-secondary);
  --el-table-row-hover-bg-color: rgba(255, 255, 255, 0.5);
  background: transparent;
}
.wb-table-panel :deep(.el-table__body tr.wb-row-playing > td.el-table__cell) {
  background: var(--brand-soft) !important;
}
.wb-table-panel :deep(.el-table .el-table__cell .cell) {
  white-space: nowrap;
}
.wb-word {
  color: #18a058;
  font-weight: 600;
  cursor: pointer;
}
.wb-word:hover {
  text-decoration: underline;
}
.wb-phonetic {
  color: #2563eb;
  font-size: 12px;
}
.wb-trans {
  white-space: normal !important;
  word-break: break-word;
  line-height: 1.6;
}
/* 手机端词条卡片（与词语预览的卡片模式一致） */
.wb-cards {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.wb-card-item {
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.55);
}
.wb-card-item.is-playing {
  border-color: var(--brand);
  background: var(--brand-soft, rgba(59, 108, 255, 0.1));
}
.wb-card-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.wb-card-index {
  flex: none;
  min-width: 20px;
  color: var(--text-secondary);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.wb-card-word {
  flex: 1;
  min-width: 0;
  color: #18a058;
  font-weight: 600;
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wb-card-phonetic {
  flex: none;
  max-width: 42%;
  color: #2563eb;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wb-card-trans {
  margin-top: 6px;
  color: var(--text);
  font-size: 13px;
  line-height: 1.5;
  word-break: break-word;
}
.wb-card-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}
.wb-card-actions .wb-fav-btn {
  width: 32px;
  height: 32px;
}
.wb-card-actions .wb-play-btn {
  color: var(--brand);
}
.wb-card-actions .wb-play-btn.is-playing {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.wb-card-actions .el-button {
  width: 32px;
  height: 32px;
  min-width: 32px;
  padding: 0;
}
.wb-fav-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.7);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.5);
  color: #8e8e93;
  cursor: pointer;
}
.wb-fav-btn.is-fav {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.wb-fav-btn .el-icon {
  font-size: 15px;
}
.wb-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 32px 0 12px;
  border-radius: var(--radius);
  background-color: rgba(255, 255, 255, 0.82);
  background-color: color-mix(in srgb, var(--surface) 82%, transparent);
  border: 1px solid var(--glass-border, var(--border));
}
.wb-grid {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 14px;
}
.wb-card {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 124px;
  padding: 18px;
  border-radius: 24px;
  background-color: color-mix(in srgb, var(--surface) 88%, transparent);
  background-image: linear-gradient(135deg, rgba(255, 255, 255, 0.72) 0%, rgba(233, 236, 255, 0.62) 55%, rgba(216, 224, 255, 0.58) 100%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.78);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.95), 0 12px 30px rgba(86, 76, 166, 0.16);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
/* 纯装饰渐变光斑，不占内容、不用图标 */
.wb-card::before {
  content: '';
  position: absolute;
  top: -46px;
  right: -38px;
  width: 150px;
  height: 150px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 35%, rgba(158, 122, 245, 0.42), rgba(59, 108, 255, 0.14) 55%, transparent 72%);
}
.wb-card::after {
  content: '';
  position: absolute;
  left: -30px;
  bottom: -48px;
  width: 120px;
  height: 120px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(59, 108, 255, 0.18), transparent 70%);
}
.wb-card > * {
  position: relative;
  z-index: 1;
}
.wb-card:hover {
  transform: translateY(-4px);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.95), 0 18px 38px rgba(86, 76, 166, 0.24);
}
.wb-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.wb-card-actions {
  display: flex;
  gap: 2px;
}
.wb-card-actions .el-button {
  color: var(--text-secondary);
}
.wb-card-name {
  flex: 1;
  min-width: 0;
  font-size: 20px;
  font-weight: 800;
  line-height: 1.3;
  letter-spacing: 0.2px;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wb-card-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: auto;
  padding-top: 18px;
}
.wb-card-meta {
  display: inline-flex;
  align-items: center;
  padding: 5px 11px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.72);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
}
.wb-card-bottom .el-button.wb-play-btn {
  width: 44px;
  height: 44px;
  min-width: 44px;
  padding: 0;
  border: none;
  font-size: 22px;
  color: #fff;
  background: linear-gradient(135deg, #6c5ce7, #3b6cff);
  box-shadow: 0 8px 18px rgba(59, 108, 255, 0.35);
}
.wb-card-bottom .el-button.wb-play-btn:hover {
  background: linear-gradient(135deg, #7a6bef, #4a78ff);
}

/* 词条小卡片（与收藏页保持一致） */
.fav-grid {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px;
}
.fav-card {
  display: flex;
  flex-direction: column;
  min-height: 110px;
  padding: 10px 12px;
  border-radius: 20px;
  background-color: rgba(255, 255, 255, 0.62);
  background-color: color-mix(in srgb, var(--surface) 68%, transparent);
  background-image: radial-gradient(rgba(255, 255, 255, 0.35) 0.5px, transparent 0.5px);
  background-size: 4px 4px;
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  backdrop-filter: blur(20px) saturate(180%);
  border: 1px solid var(--glass-border, rgba(255, 255, 255, 0.6));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 10px 30px rgba(80, 70, 160, 0.18);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}
.fav-card:hover {
  transform: translateY(-3px);
}
.fav-card.is-playing {
  border-color: var(--brand);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 12px 30px rgba(59, 108, 255, 0.26);
}
.fav-card-top {
  display: flex;
  align-items: center;
  gap: 6px;
}
.fav-index {
  width: 22px;
  height: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12px;
  font-weight: 700;
  flex: none;
}
.fav-tag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 9px;
  font-weight: 600;
}
.tag-zh { color: var(--brand); background: var(--brand-soft); }
.tag-en { color: var(--accent); background: var(--accent-soft); }
.fav-word {
  margin-top: 6px;
  font-size: 16px;
  font-weight: 700;
  color: var(--text);
  word-break: break-word;
}
.fav-pron { margin-top: 1px; font-size: 12px; color: var(--brand); }
.fav-trans { margin-top: 3px; font-size: 12px; color: var(--text); flex: 1; }
.fav-source {
  margin-top: 5px;
  font-size: 10px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.fav-remove {
  margin-left: auto;
  color: var(--text-secondary);
}

@media (max-width: 768px) {
  .wordbooks-page {
    padding: calc(var(--sat, 0px) + 12px) 14px calc(84px + var(--sab, 0px));
    min-height: 100%;
  }
  .wordbooks-page.has-player {
    padding-bottom: var(--sab, 0px);
  }
  .page-header { flex-direction: column; align-items: stretch; }
  .page-actions { justify-content: flex-start; }
  .wb-grid { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .wb-table-panel { padding: 10px; }

}
</style>

<style>
/* 直接刷新 /wordbooks 时，Dictation 的懒加载 chunk 未加载，自带同款主题背景 */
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
@media (max-width: 768px) {
  .wb-editor-dialog {
    width: calc(100% - 24px) !important;
    max-width: 420px;
  }
}
</style>

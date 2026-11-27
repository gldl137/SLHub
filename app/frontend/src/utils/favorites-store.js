import { reactive, ref } from 'vue'
import dictationApi from '@/api/dictation'

// 全局收藏状态：所有收藏按钮（播放器、批改表格、收藏页）共享同一份数据。
// 缓存按 科目/年级/单元 维度存 Set，增删时就地更新并递增 revision，
// 收藏页监听 revision 自动重新拉取列表，其他入口的按钮状态也随之刷新。
export const favoritesRevision = ref(0)
const unitSets = reactive(new Map())

export function favUnitKey(subject, grade, unit) {
  return `${subject}|${grade}|${unit}`
}

export function favoriteIdsFor(subject, grade, unit) {
  const key = favUnitKey(subject, grade, unit)
  // 必须经 Map 的 get 取回：直接操作刚 set 进去的原始 Set 不会触发 Vue 响应式
  if (!unitSets.has(key)) unitSets.set(key, new Set())
  return unitSets.get(key)
}

// 从后端同步某单元的收藏状态（打开播放器/批改弹窗时调用）
export async function syncFavorites(subject, grade, unit) {
  if (!subject || !grade || !unit) return
  try {
    const res = await dictationApi.getFavoriteIds(subject, grade, unit)
    const set = favoriteIdsFor(subject, grade, unit)
    set.clear()
    for (const id of res?.ids || []) set.add(Number(id))
  } catch (e) {
    // 拉取失败保留现有状态，不误清按钮
  }
}

// 统一的收藏入口：成功后更新全局 Set 并广播 revision，所有入口同步变化
export async function setFavorite(payload, favorite) {
  if (favorite) await dictationApi.addFavorite(payload)
  else await dictationApi.removeFavorite(payload)
  const set = favoriteIdsFor(payload.subject, payload.grade, payload.unit)
  const id = Number(payload.word_id)
  if (favorite) set.add(id)
  else set.delete(id)
  favoritesRevision.value += 1
}

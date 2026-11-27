import { reactive, ref } from 'vue'
import dictationApi from '@/api/dictation'

// 单词本全局状态：列表、成员关系与修改版本号；所有入口的「单词本」按钮和页面共享。
export const wordbooksRevision = ref(0)
export const wordbooks = ref([])
// key = 科目|年级|单元 -> Set(词 id)，用于按钮状态（是否已加入任意单词本）
const membersByUnit = reactive(new Map())

function unitKey(subject, grade, unit) {
  return `${subject}|${grade}|${unit}`
}

export async function refreshWordbooks() {
  try {
    const res = await dictationApi.listWordbooks()
    wordbooks.value = Array.isArray(res?.books) ? res.books : []
  } catch (e) {
    wordbooks.value = []
  }
}

// 一次性同步某单元「已加入单词本」的词，避免逐词请求
export async function syncWordbookMembers(subject, grade, unit) {
  if (!subject || !grade || !unit) return
  try {
    const res = await dictationApi.getWordbookMembers(subject, grade, unit)
    const key = unitKey(subject, grade, unit)
    // 必须经 Map 的 get 取回响应式 Set：直接改刚 set 进去的原始 Set 不会触发按钮更新
    if (!membersByUnit.has(key)) membersByUnit.set(key, new Set())
    const set = membersByUnit.get(key)
    set.clear()
    for (const id of res?.word_ids || []) set.add(Number(id))
  } catch (e) {
    // 拉取失败保留现状
  }
}

function wordIdOf(word) {
  return word?.id ?? word?.word_id
}

export function isWordInWordbooks(word, ctx = {}) {
  const id = wordIdOf(word)
  // 词库接口返回的词对象通常不带单元上下文，允许调用方显式传入（如 props）
  const subject = word?.subject || ctx.subject
  const grade = word?.grade || ctx.grade
  const unit = word?.unit || ctx.unit
  if (id == null || !subject || !grade || !unit) return false
  return !!membersByUnit.get(unitKey(subject, grade, unit))?.has(Number(id))
}

// 当前词已加入哪些单词本（打开选择弹窗时调用）
export async function checkWordbooks(word) {
  const id = wordIdOf(word)
  if (id == null || !word?.subject || !word.grade || !word.unit) return []
  try {
    const res = await dictationApi.checkWordInWordbooks(
      word.subject, word.grade, word.unit, id
    )
    return (res?.book_ids || []).map(Number)
  } catch (e) {
    return []
  }
}

export async function createWordbook(name) {
  const res = await dictationApi.createWordbook(name)
  await refreshWordbooks()
  wordbooksRevision.value += 1
  return res?.id
}

export async function renameWordbook(id, name) {
  await dictationApi.renameWordbook(id, name)
  await refreshWordbooks()
  wordbooksRevision.value += 1
}

export async function deleteWordbook(id) {
  await dictationApi.deleteWordbook(id)
  await refreshWordbooks()
  wordbooksRevision.value += 1
}

export async function toggleWordbookItem(bookId, word, add) {
  const payload = {
    book_id: bookId,
    subject: word.subject,
    grade: word.grade,
    unit: word.unit,
    word_id: wordIdOf(word),
    word: word.word || '',
    pinyin: word.pinyin || '',
    phonetic: word.phonetic || '',
    translation: word.translation || '',
    audio: word.audio || '',
  }
  if (add) await dictationApi.addWordbookItem(payload)
  else await dictationApi.removeWordbookItem(payload)
  await syncWordbookMembers(word.subject, word.grade, word.unit)
  wordbooksRevision.value += 1
}

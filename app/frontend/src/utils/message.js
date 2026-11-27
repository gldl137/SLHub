/**
 * 顶部轻提示（ElMessage）统一策略：
 *   1) 显示时长统一 2 秒（调用方传的 duration 一律忽略）；
 *   2) 相同文案在 2 秒内只弹一次，重复的直接丢弃（避免连续点击/轮询刷屏）。
 *
 * 实现方式：在应用入口 patch ElMessage 的静态方法，
 * 业务代码继续写 ElMessage.success('xxx')，无需逐处改写。
 */
import { ElMessage } from 'element-plus'

const DEFAULT_DURATION = 2000
// 同一条提示的去重窗口：与显示时长一致（提示还在屏幕上时，不重复弹）
const DEDUP_WINDOW = DEFAULT_DURATION
// 最近弹出过的提示 key -> 时间戳（仅用于去重，定期清理）
const recent = new Map()
const TYPES = ['success', 'error', 'warning', 'info']

// 取出提示文案（用于去重）：支持 string 与 { message } 两种写法
function textOf(opts) {
  const raw = opts?.message
  if (raw == null) return ''
  return typeof raw === 'string' ? raw : String(raw)
}

// 统一成 options 对象，并强制 2 秒
function normalize(args) {
  const [first, second] = args
  let opts
  if (first && typeof first === 'object' && !(first instanceof Error)) {
    opts = { ...first }
  } else {
    opts = { message: first == null ? '' : first }
    if (second && typeof second === 'object') Object.assign(opts, second)
  }
  opts.duration = DEFAULT_DURATION
  return opts
}

// 是否允许弹出（同类型 + 同文案在窗口期内只弹一次）
function allow(type, opts) {
  const key = `${type}|${textOf(opts)}`
  const now = Date.now()
  const last = recent.get(key)
  if (last && now - last < DEDUP_WINDOW) return false
  recent.set(key, now)
  if (recent.size > 80) {
    for (const [k, t] of recent) {
      if (now - t > DEDUP_WINDOW) recent.delete(k)
    }
  }
  return true
}

/**
 * 安装统一配置（在 app.mount 之前调用一次即可）。
 */
export function setupMessage() {
  for (const type of TYPES) {
    const original = ElMessage[type]
    if (typeof original !== 'function') continue
    ElMessage[type] = (...args) => {
      const opts = normalize(args)
      if (!allow(type, opts)) return
      return original.call(ElMessage, opts)
    }
  }
}

export default setupMessage

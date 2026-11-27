// 文件导出 / 读取小工具（词库导入导出用）
// 说明：项目其余功能只需上传，故此前没有公共实现，这里集中一份避免各页面重复写。

/**
 * 是否在 Android 壳（APK）里运行：壳注入了 window.SLHubAndroid。
 * WebView 不支持 blob: 下载，网页里 a[download].click() 点了没反应，需走原生保存。
 */
export function hasNativeFileBridge() {
  return !!(typeof window !== 'undefined'
    && window.SLHubAndroid
    && typeof window.SLHubAndroid.saveTextFile === 'function')
}

/** 浏览器是否支持「另存为」系统对话框（Chrome/Edge 的 File System Access API） */
export function hasSaveFilePicker() {
  return typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function'
}

function pickerTypes(filename, mime) {
  const pure = String(mime || 'text/plain').split(';')[0]
  const ext = (/\.([a-z0-9]+)$/i.exec(filename || '') || [])[1]
  const accept = { [pure]: ext ? [`.${ext.toLowerCase()}`] : ['.txt'] }
  return [{ description: '文本文件', accept }]
}

/**
 * 把一段文本按指定文件名保存（导出词库时后端已排好版，这里原样保存）。
 *  - APK 内：交给原生弹系统的「保存到」对话框（可选文件夹 + 文件名）；
 *  - 浏览器支持 File System Access：弹「另存为」对话框，同样能选文件夹；
 *  - 其余情况：退回 a[download] 静默下载。
 * @param {string} filename 下载文件名（如 SLHub-语文词库-20261031-1030.txt）
 * @param {string} text 文件内容
 * @param {string} mime MIME 类型
 * @returns {Promise<boolean>} true=已保存/已交给原生；false=用户取消
 */
export async function downloadText(filename, text, mime = 'text/plain;charset=utf-8') {
  if (hasNativeFileBridge()) {
    try {
      const handled = window.SLHubAndroid.saveTextFile(filename, text)
      if (handled !== false) return true
    } catch (e) {
      // 原生保存不可用（旧版 APK 等）：继续走网页下载兜底
    }
  }

  if (hasSaveFilePicker()) {
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: filename,
        types: pickerTypes(filename, mime),
      })
      const writable = await handle.createWritable()
      await writable.write(new Blob([text], { type: mime }))
      await writable.close()
      return true
    } catch (e) {
      // 用户点了取消：不再静默下载
      if (e && (e.name === 'AbortError' || e.name === 'NotAllowedError')) return false
      // 其它异常（非安全上下文等）：退回普通下载
    }
  }

  const blob = new Blob([text], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.style.display = 'none'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  // 延迟释放：Safari 立即 revoke 可能中断下载
  setTimeout(() => URL.revokeObjectURL(url), 2000)
  return true
}

/**
 * 保存二进制文件（备份 zip 等）。
 *  - 浏览器支持 File System Access：弹「另存为」对话框；
 *  - 其余情况：退回 a[download] 静默下载；
 *  - APK 壳不支持 blob 下载（只注入了 saveTextFile），直接返回 false 让调用方提示。
 * @param {string} filename 文件名
 * @param {Blob} blob 文件内容
 * @param {string} mime MIME 类型
 * @returns {Promise<boolean>} true=已保存；false=无法保存（APK / 用户取消）
 */
export async function downloadBlob(filename, blob, mime = 'application/octet-stream') {
  if (!blob) return false
  if (hasNativeFileBridge()) return false

  const saved = blob instanceof Blob ? blob : new Blob([blob], { type: mime })

  if (hasSaveFilePicker()) {
    try {
      const type = String(mime || 'application/octet-stream').split(';')[0]
      const ext = (/\.([a-z0-9]+)$/i.exec(filename || '') || [])[1]
      const handle = await window.showSaveFilePicker({
        suggestedName: filename,
        types: [{ description: '压缩包', accept: { [type]: ext ? [`.${ext.toLowerCase()}`] : ['.zip'] } }],
      })
      const writable = await handle.createWritable()
      await writable.write(saved)
      await writable.close()
      return true
    } catch (e) {
      if (e && (e.name === 'AbortError' || e.name === 'NotAllowedError')) return false
      // 其它异常（非安全上下文等）：退回普通下载
    }
  }

  const url = URL.createObjectURL(saved)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.style.display = 'none'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 2000)
  return true
}

/**
 * 读取用户选择的文件为纯文本（自动去掉 UTF-8 BOM）。
 * @param {File} file
 * @returns {Promise<string>}
 */
export function readTextFile(file) {
  return new Promise((resolve, reject) => {
    if (!file) {
      reject(new Error('未选择文件'))
      return
    }
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || '').replace(/^\uFEFF/, ''))
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsText(file, 'utf-8')
  })
}

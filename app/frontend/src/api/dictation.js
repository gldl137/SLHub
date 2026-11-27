import request from './request'

// 听写业务接口封装（同源同端口，baseURL 留空）
const dictationApi = {
  // 单元列表
  listUnits: () => request.get('/api/dictation/list'),
  // 获取单元词语
  getWords: (subject, grade, unit) =>
    request.get(`/api/dictation/${subject}/${grade}/${unit}`),
  // 添加词语
  addWord: (data) => request.post('/api/dictation/add', data),
  // 批量添加词语
  addWords: (data) => request.post('/api/dictation/add-batch', data),
  // 拼音预览（输入词语自动生成拼音）
  getPinyin: (word) =>
    request.get('/api/dictation/pinyin', { params: { word } }),
  // 中文翻译预览（英语：输入英文返回中文意思）
  getTranslate: (word) =>
    request.get('/api/dictation/translate', { params: { word } }),
  // 音标预览（英语：输入英文返回音标 IPA）
  getPhonetic: (word) =>
    request.get('/api/dictation/phonetic', { params: { word } }),
  // 中文释义预览（中文：输入中文词语返回中文意思）
  getDefinition: (word) =>
    request.get('/api/dictation/definition', { params: { word } }),
  // 批量刷新单元内词语元数据（英语：翻译+音标；中文：拼音）
  refreshMeta: (params) =>
    request.post('/api/dictation/refresh-meta', params),
  // 修改词语
  updateWord: (data) => request.post('/api/dictation/update', data),
  // 删除词语
  deleteWord: (data) => request.post('/api/dictation/delete', data),
  // 删除整个单元
  deleteUnit: (data) => request.post('/api/dictation/delete-unit', data),
  // 修改单元显示名（JSON 的 name 字段）
  renameUnit: (data) => request.post('/api/dictation/rename-unit', data),
  // 修改年级显示名（数据库 grades.name 是唯一真源）
  renameGrade: (data) => request.post('/api/dictation/rename-grade', data),
  // 合并年级：把 from_grade 下的单元全部并入 to_grade（同名年级合并成一个）
  mergeGrade: (data) => request.post('/api/dictation/merge-grade', data),
  // 拖拽排序：年级顺序 / 某年级下的单元顺序
  reorderGrades: (data) => request.post('/api/dictation/reorder-grades', data),
  reorderUnits: (data) => request.post('/api/dictation/reorder-units', data),
  // 导入图片：OCR 识别后返回词语列表（不自动入库，由前端确认后添加）
  // subject 决定识别结果的第二列语义（中文=拼音，英语=音标），默认 chinese
  ocrImport: (file, subject = 'chinese') => {
    const form = new FormData()
    form.append('file', file)
    form.append('subject', subject)
    return request.post('/api/dictation/ocr-import', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  // 删除整个年级
  deleteGrade: (data) => request.post('/api/dictation/delete-grade', data),
  // 词库导出：按所选单元（[{grade, unit}]）合并导出为一个 JSON
  // responseType: 'text' —— 后端已排好版（一个词语一行），拿原文直接下载，避免二次序列化丢格式
  exportWordBank: (data) =>
    request.post('/api/dictation/export', data, { responseType: 'text' }),
  // 词库导入：把导出的 JSON 按年级/单元合并写回（同单元按词语去重）
  importWordBank: (data) => request.post('/api/dictation/import', data),
  // 生成单个词语语音
  generateAudio: (data) => request.post('/api/dictation/generate-audio', data),
  // 批量重新生成单元语音（更换音色后）
  regenerateAudio: (data) => request.post('/api/dictation/regenerate-audio', data),
  // 开始听写
  startDictation: (data) => request.post('/api/dictation/start', data),
  // 获取后台生成任务（元数据补全 + 音频生成）的实时进度
  getGenerateProgress: () => request.get('/api/dictation/generate-progress'),
  // 记录一次完整听写（听写次数 +1）
  recordDictation: (data) => request.post('/api/dictation/record', data),
  // 清除单元听写统计（次数归零，清空最近听写时间/词列表）
  resetDictation: (data) => request.post('/api/dictation/reset', data),
  // 清除单元学习次数与掌握词语（= 卡片上的「清除学习次数」）
  clearStudy: (data) => request.post('/api/dictation/clear-study', data),
  // 读取单元检查状态（合格/待检/重听），跨设备一致
  getCheckStatus: (subject, grade, unit) =>
    request.get('/api/dictation/check-status', { params: { subject, grade, unit } }),
  // 设置单元检查状态（持久化到后端，跨设备一致）
  setCheckStatus: (data) => request.post('/api/dictation/check-status', data),
  // 读取单元完整学习进度（check_status / mastered / heard），来自数据库，跨设备一致
  getProgress: (subject, grade, unit) =>
    request.get('/api/dictation/progress', { params: { subject, grade, unit } }),
  // 更新单元学习进度（持久化到数据库，跨设备一致）
  setProgress: (data) => request.post('/api/dictation/progress', data),
  // 边播边写：每播放一个词后，把累积的完整播放顺序（词 id 列表）覆盖保存到数据库
  savePlayedOrder: (data) => request.post('/api/dictation/played-order', data),
  // 读取当前单元已播放的词 id 列表（续听时判断断点）
  getPlayedOrder: (subject, grade, unit) =>
    request.get('/api/dictation/played-order', { params: { subject, grade, unit } }),
  // 读取单元逐词听写结果：{word_id: true(写对)/false(写错)}
  getWordResults: (subject, grade, unit) =>
    request.get('/api/dictation/word-results', { params: { subject, grade, unit } }),
  // 保存单元逐词听写结果（自动计算 check_status：全对=合格，有错=重听）
  saveWordResults: (data) => request.post('/api/dictation/word-results', data),
  // 查询单元听写照片（拍照上传的听写内容）：返回 {exists, url}
  getRecordImage: (subject, grade, unit) =>
    request.get('/api/dictation/record-image', { params: { subject, grade, unit } }),
  // 上传（覆盖）单元听写照片
  uploadRecordImage: (subject, grade, unit, file) => {
    const form = new FormData()
    form.append('subject', subject)
    form.append('grade', grade)
    form.append('unit', unit)
    form.append('file', file)
    return request.post('/api/dictation/record-image', form)
  },
  // 删除单元听写照片
  deleteRecordImage: (subject, grade, unit) =>
    request.delete('/api/dictation/record-image', { params: { subject, grade, unit } }),
  // ===== 收藏词语（播放界面收藏 → 收藏页逐条播放） =====
  // 全部收藏（最新在前）
  listFavorites: () => request.get('/api/dictation/favorites'),
  // 某单元已收藏的词 id（播放器进入时同步状态）
  getFavoriteIds: (subject, grade, unit) =>
    request.get('/api/dictation/favorite-ids', { params: { subject, grade, unit } }),
  // 收藏 / 取消收藏
  addFavorite: (data) => request.post('/api/dictation/favorite/add', data),
  removeFavorite: (data) => request.post('/api/dictation/favorite/remove', data),
  // ===== 单词本（自建词语集合，逐条播放） =====
  listWordbooks: () => request.get('/api/dictation/wordbooks'),
  createWordbook: (name) => request.post('/api/dictation/wordbooks', { name }),
  renameWordbook: (id, name) =>
    request.put(`/api/dictation/wordbooks/${id}`, { name }),
  deleteWordbook: (id) => request.delete(`/api/dictation/wordbooks/${id}`),
  listWordbookItems: (id) => request.get(`/api/dictation/wordbooks/${id}/items`),
  checkWordInWordbooks: (subject, grade, unit, wordId) =>
    request.get('/api/dictation/wordbooks/check', {
      params: { subject, grade, unit, word_id: wordId },
    }),
  getWordbookMembers: (subject, grade, unit) =>
    request.get('/api/dictation/wordbooks/members', {
      params: { subject, grade, unit },
    }),
  addWordbookItem: (data) => request.post('/api/dictation/wordbooks/items/add', data),
  removeWordbookItem: (data) => request.post('/api/dictation/wordbooks/items/remove', data),
}

// 系统设置接口封装
const systemApi = {
  // 获取系统默认设置
  getSettings: () => request.get('/api/system/settings'),
  getVersion: () => request.get('/api/system/version'),
  // 保存系统默认设置
  saveSettings: (data) => request.post('/api/system/settings', data),
  // 清理已转换的音频缓存
  cleanAudio: () => request.post('/api/system/clean-audio'),
  // 查询音频缓存数量与大小
  getAudioCache: () => request.get('/api/system/audio-cache'),
  // 查询数据库文件大小与各表行数（数据库清理卡片展示）
  getDatabaseInfo: () => request.get('/api/system/database-info'),
  // 安全清理数据库：删除孤儿数据并压缩文件（不清空现有卡片/词语）
  cleanDatabase: () => request.post('/api/system/clean-database'),
  // 试听指定音色
  previewVoice: (data) => request.post('/api/system/preview-voice', data),
  // 测试 AI 服务连接（可临时传入未保存的配置）
  testAi: (data) => request.post('/api/system/test-ai', data),
  // 测试企业微信通知（可临时传入未保存的配置，向 @all 发送一条测试消息）
  testWecom: (data) => request.post('/api/system/test-wecom', data),
  // 测试 MQTT 连接（可临时传入未保存的配置）
  testMqtt: (data) => request.post('/api/system/test-mqtt', data),
  // 立即发布今天的学习汇总到 MQTT
  mqttReportNow: () => request.post('/api/system/mqtt-report-now'),
  // 学习模式播过词语：单元「已学习次数」+1（跨设备一致）
  studyRecord: (data) => request.post('/api/dictation/study-record', data),
  // 清理所有卡片：清空年级/单元/词语/听写记录 + 删除音频与听写照片（保留系统设置）
  clearCards: () => request.post('/api/system/clear-cards'),
  // ===== 数据备份 / 恢复 =====
  // 立即备份（数据库 + 全部音频 → data/backup/*.zip）
  createBackup: () => request.post('/api/system/backup', null, { timeout: 0 }),
  // 服务器备份列表
  listBackups: () => request.get('/api/system/backups'),
  // 下载备份包（返回 Blob）
  downloadBackup: (name) =>
    request.get(`/api/system/backups/${encodeURIComponent(name)}`, {
      responseType: 'blob',
      timeout: 0,
    }),
  // 删除服务器上的备份包
  deleteBackup: (name) => request.delete(`/api/system/backups/${encodeURIComponent(name)}`),
  // 从服务器备份恢复（恢复前后端会自动备份当前数据）
  restoreBackup: (name) => request.post('/api/system/restore', { name }, { timeout: 0 }),
  // 从本地上传的 zip 恢复
  restoreBackupUpload: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request.post('/api/system/restore-upload', form, { timeout: 0 })
  },
}

export { systemApi }

export default dictationApi

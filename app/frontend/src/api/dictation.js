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
  // 导入图片：OCR 识别后返回词语列表（不自动入库，由前端确认后添加）
  ocrImport: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request.post('/api/dictation/ocr-import', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  // 删除整个年级
  deleteGrade: (data) => request.post('/api/dictation/delete-grade', data),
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
  // 试听指定音色
  previewVoice: (data) => request.post('/api/system/preview-voice', data),
  // 测试 AI 服务连接（可临时传入未保存的配置）
  testAi: (data) => request.post('/api/system/test-ai', data),
  // 测试企业微信通知（可临时传入未保存的配置，向 @all 发送一条测试消息）
  testWecom: (data) => request.post('/api/system/test-wecom', data),
  // 重置数据库到初始状态（清空所有表数据）
  resetDatabase: () => request.post('/api/system/reset-database'),
}

export { systemApi }

export default dictationApi

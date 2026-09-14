<template>
  <div class="settings-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">设置</h2>
        <p class="page-desc">调整听写默认参数，管理本地缓存数据。</p>
      </div>
    </div>

    <!-- 听写设置 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">听写设置</span>
        </div>
      </template>
      <div class="setting-grid">
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">语文朗读间隔（秒）</p>
            <p class="setting-tip">语文每个词语朗读后等待的秒数。</p>
          </div>
          <div class="setting-control">
            <el-input-number
              v-model="chineseInterval"
              :min="1"
              :max="30"
              :step="1"
              controls-position="right"
              size="default"
            />
          </div>
        </div>
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">英语朗读间隔（秒）</p>
            <p class="setting-tip">英语每个词语朗读后等待的秒数。</p>
          </div>
          <div class="setting-control">
            <el-input-number
              v-model="englishInterval"
              :min="1"
              :max="30"
              :step="1"
              controls-position="right"
              size="default"
            />
          </div>
        </div>
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">语文默认播放顺序</p>
            <p class="setting-tip">语文听写默认随机还是顺序。</p>
          </div>
          <div class="setting-control">
            <el-switch
              v-model="chineseRandom"
              active-text="随机"
              inactive-text="顺序"
              inline-prompt
            />
          </div>
        </div>
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">英语默认播放顺序</p>
            <p class="setting-tip">英语听写默认随机还是顺序。</p>
          </div>
          <div class="setting-control">
            <el-switch
              v-model="englishRandom"
              active-text="随机"
              inactive-text="顺序"
              inline-prompt
            />
          </div>
        </div>
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">语文默认显示词语</p>
            <p class="setting-tip">语文听写默认显示还是隐藏词语。</p>
          </div>
          <div class="setting-control">
            <el-switch
              v-model="chineseReveal"
              active-text="显示"
              inactive-text="隐藏"
              inline-prompt
            />
          </div>
        </div>
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">英语默认显示词语</p>
            <p class="setting-tip">英语听写默认显示还是隐藏词语。</p>
          </div>
          <div class="setting-control">
            <el-switch
              v-model="englishReveal"
              active-text="显示"
              inactive-text="隐藏"
              inline-prompt
            />
          </div>
        </div>
      </div>
      <div class="card-actions">
        <el-button
          type="primary"
          :icon="Check"
          :loading="saving"
          @click="save"
        >
          保存
        </el-button>
      </div>
    </el-card>

    <!-- 语音音色 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">语音音色</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">中文语音</p>
          <p class="setting-tip">选择中文朗读使用的音色（男生 / 女生 / 多种声音）。</p>
        </div>
        <div class="setting-control voice-control">
          <el-select
            v-model="zhVoice"
            size="large"
            class="voice-select"
            placeholder="选择中文音色"
          >
            <el-option
              v-for="v in zhVoices"
              :key="v.value"
              :label="v.label"
              :value="v.value"
            />
          </el-select>
          <el-button
            :icon="VideoPlay"
            :loading="playingZh"
            class="save-btn"
            @click="previewZh"
          >
            试听
          </el-button>
        </div>
      </div>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">英文语音</p>
          <p class="setting-tip">选择英文朗读使用的音色（男生 / 女生 / 多种声音）。</p>
        </div>
        <div class="setting-control voice-control">
          <el-select
            v-model="enVoice"
            size="large"
            class="voice-select"
            placeholder="选择英文音色"
          >
            <el-option
              v-for="v in enVoices"
              :key="v.value"
              :label="v.label"
              :value="v.value"
            />
          </el-select>
          <el-button
            :icon="VideoPlay"
            :loading="playingEn"
            class="save-btn"
            @click="previewEn"
          >
            试听
          </el-button>
        </div>
      </div>
      <div class="card-actions">
        <el-button
          type="primary"
          :icon="Check"
          :loading="savingVoice"
          @click="saveVoice"
        >
          保存
        </el-button>
      </div>
    </el-card>

    <!-- 词典接口 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">词典接口</span>
        </div>
      </template>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">英文翻译接口</p>
          <p class="setting-tip">英语词语获取中文意思所调用的接口地址（{word} 为占位符）。默认：https://dict.youdao.com/suggest?q={word}&amp;num=1&amp;doctype=json</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="translateUrl"
            size="large"
            placeholder="https://dict.youdao.com/suggest?q={word}&num=1&doctype=json"
          />
        </div>
      </div>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">英文音标接口</p>
          <p class="setting-tip">英语词语获取音标所调用的接口地址（{word} 为占位符）。默认：https://api.dictionaryapi.dev/api/v2/entries/en/{word}</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="phoneticUrl"
            size="large"
            placeholder="https://api.dictionaryapi.dev/api/v2/entries/en/{word}"
          />
        </div>
      </div>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">中文释义方式</p>
          <p class="setting-tip">语文词语的「中文意思」由 AI 生成，相关配置请在下方「AI 服务配置」卡片中填写。配置后，添加或重新生成中文词语时会自动调用 AI 生成释义。留空则不自动生成。</p>
        </div>
      </div>
      <div class="card-actions">
        <el-button
          type="primary"
          :icon="Check"
          :loading="savingDict"
          @click="saveDict"
        >
          保存
        </el-button>
      </div>
    </el-card>

    <!-- OCR 服务（图片识别） -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">OCR 服务（图片识别）</span>
        </div>
      </template>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">OCR 服务地址</p>
          <p class="setting-tip">调用 VisionHub 识别图片中文字的地址，自动拼接 /ocr。默认：http://localhost:1010</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="ocrUrl"
            size="large"
            placeholder="http://localhost:1010"
          />
        </div>
      </div>
      <div class="card-actions">
        <el-button
          type="primary"
          :icon="Check"
          :loading="savingOcr"
          @click="saveOcr"
        >
          保存
        </el-button>
      </div>
    </el-card>

    <!-- AI 服务配置 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">AI 服务配置</span>
        </div>
      </template>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">AI 服务地址</p>
          <p class="setting-tip">OpenAI 兼容的 API 基地址，会自动拼接 /chat/completions。默认：https://api.openai.com/v1</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="aiBaseUrl"
            size="large"
            placeholder="https://api.openai.com/v1"
          />
        </div>
      </div>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">API Key</p>
          <p class="setting-tip">调用 AI 服务所需的密钥（Bearer Token）。</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="aiApiKey"
            size="large"
            type="password"
            show-password
            placeholder="sk-..."
          />
        </div>
      </div>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">模型名称</p>
          <p class="setting-tip">调用的模型 ID。默认：gpt-4o-mini（可改为 deepseek-chat、qwen-turbo 等）。</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="aiModel"
            size="large"
            placeholder="gpt-4o-mini"
          />
        </div>
      </div>
      <div class="card-actions ai-card-actions">
        <el-button
          type="info"
          plain
          :icon="Connection"
          :loading="testingAi"
          @click="testAi"
        >连接测试</el-button>
        <span v-if="aiTestMsg" :class="['ai-test-msg', aiTestOk ? 'ok' : 'fail']">{{ aiTestMsg }}</span>
        <el-button
          type="primary"
          :icon="Check"
          :loading="savingAi"
          @click="saveAi"
        >
          保存
        </el-button>
      </div>
    </el-card>

    <!-- 企业微信应用通知 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">企业微信通知</span>
          <span class="card-sub">听写上传图片后推送应用消息（按钮交互卡片）</span>
        </div>
      </template>
      <div class="setting-grid">
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">对外服务地址</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="publicUrl" placeholder="https://你的域名" clearable />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">企业 ID (corpid)</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="wecomCorpId" placeholder="企业微信 corpid" clearable />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">应用 AgentId</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="wecomAgentId" placeholder="如 1000002" clearable />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">应用 Secret</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="wecomSecret" placeholder="应用 Secret" clearable />
          </div>
        </div>
      </div>
      <div class="card-actions ai-card-actions">
        <el-button
          plain
          :icon="Promotion"
          :loading="testingWecom"
          @click="testWecom"
        >测试</el-button>
        <span v-if="wecomTestMsg" :class="['ai-test-msg', wecomTestOk ? 'ok' : 'fail']">{{ wecomTestMsg }}</span>
        <el-button type="primary" :loading="savingWecom" @click="saveWecom">保存</el-button>
      </div>
    </el-card>

    <!-- 缓存管理 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">缓存管理</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">清理已转换的音频</p>
          <p class="setting-tip">
            当前缓存 {{ cacheCount }} 个音频文件，共 {{ cacheSizeText }}。删除本地已生成的语音缓存文件，下次听写会自动重新生成，不影响词语数据。
          </p>
        </div>
        <div class="setting-control">
          <el-button
            type="danger"
            plain
            :icon="Delete"
            :loading="cleaning"
            @click="cleanAudio"
          >
            清理音频
          </el-button>
        </div>
      </div>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">数据库清理</p>
          <p class="setting-tip">
            清空所有年级、单元、系统设置和听写统计数据，恢复到初始状态。此操作不可逆，请谨慎使用。
          </p>
        </div>
        <div class="setting-control">
          <el-button
            type="danger"
            :icon="Delete"
            :loading="resettingDb"
            @click="resetDatabase"
          >
            重置数据库
          </el-button>
        </div>
      </div>
    </el-card>

    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">关于</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">SLHub 智能学习平台</p>
          <p class="setting-tip">听写 · 批改 · 通知 一体化学习工具</p>
        </div>
        <div class="setting-control">
          <el-tag type="info" effect="plain">版本 {{ appVersion || '1.0.1' }}</el-tag>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { Check, Delete, VideoPlay, Connection, Promotion } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { systemApi } from '@/api/dictation'

const chineseInterval = ref(6)
const englishInterval = ref(6)
const chineseRandom = ref(true)
const englishRandom = ref(true)
const chineseReveal = ref(false)
const englishReveal = ref(false)
const saving = ref(false)
const cleaning = ref(false)
const resettingDb = ref(false)
const appVersion = ref('')

// 语音音色选项（edge-tts）
const zhVoices = [
  { value: 'zh-CN-YunxiNeural', label: '男生 · 云希（清新青年）' },
  { value: 'zh-CN-YunyangNeural', label: '男生 · 云扬（专业播音）' },
  { value: 'zh-CN-YunjianNeural', label: '男生 · 云健（浑厚）' },
  { value: 'zh-CN-XiaoxiaoNeural', label: '女生 · 晓晓（温柔）' },
  { value: 'zh-CN-XiaoyiNeural', label: '女生 · 晓伊（活泼）' },
  { value: 'zh-CN-YunxiaNeural', label: '女生 · 云夏（甜美）' },
  { value: 'zh-CN-XiaochenNeural', label: '女生 · 晓辰（知性）' },
  { value: 'zh-CN-YunfengNeural', label: '男生 · 云枫（沉稳）' },
]
const enVoices = [
  { value: 'en-US-GuyNeural', label: '男生 · Guy（美式）' },
  { value: 'en-US-BrianNeural', label: '男生 · Brian（英式）' },
  { value: 'en-US-RogerNeural', label: '男生 · Roger（美式低沉）' },
  { value: 'en-US-AriaNeural', label: '女生 · Aria（美式）' },
  { value: 'en-GB-SoniaNeural', label: '女生 · Sonia（英式）' },
  { value: 'en-US-JennyNeural', label: '女生 · Jenny（美式自然）' },
  { value: 'en-AU-NatashaNeural', label: '女生 · Natasha（澳式）' },
  { value: 'en-IE-ConnorNeural', label: '男生 · Connor（爱尔兰）' },
]
const zhVoice = ref('')
const enVoice = ref('')
const savingVoice = ref(false)
const playingZh = ref(false)
const playingEn = ref(false)

// 词典接口地址（英语音标 / 翻译）与 AI 配置（中文注释生成）
const translateUrl = ref('')
const phoneticUrl = ref('')
const ocrUrl = ref('')
const savingOcr = ref(false)
const aiBaseUrl = ref('')
const aiApiKey = ref('')
const aiModel = ref('')
const savingDict = ref(false)
const savingAi = ref(false)
// 企业微信通知配置
const publicUrl = ref('')
const wecomCorpId = ref('')
const wecomAgentId = ref('')
const wecomSecret = ref('')
const savingWecom = ref(false)
const testingWecom = ref(false)
const wecomTestMsg = ref('')
const wecomTestOk = ref(false)
const testingAi = ref(false)
const aiTestMsg = ref('')
const aiTestOk = ref(false)

const cacheCount = ref(0)
const cacheSize = ref(0)
const cacheSizeText = ref('0 B')

function formatSize(bytes) {
  if (!bytes || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  let val = bytes
  let i = 0
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024
    i += 1
  }
  return `${val >= 10 || i === 0 ? Math.round(val) : val.toFixed(1)} ${units[i]}`
}

async function load() {
  try {
    const data = await systemApi.getSettings()
    if (data && data.chinese_interval != null) {
      chineseInterval.value = Number(data.chinese_interval) || 6
    }
    if (data && data.english_interval != null) {
      englishInterval.value = Number(data.english_interval) || 6
    }
    if (data && data.chinese_random != null) chineseRandom.value = !!data.chinese_random
    if (data && data.english_random != null) englishRandom.value = !!data.english_random
    if (data && data.chinese_reveal != null) chineseReveal.value = !!data.chinese_reveal
    if (data && data.english_reveal != null) englishReveal.value = !!data.english_reveal
    if (data && data.chinese_voice) zhVoice.value = data.chinese_voice
    if (data && data.english_voice) enVoice.value = data.english_voice
    if (data && data.translate_url) translateUrl.value = data.translate_url
    if (data && data.phonetic_url) phoneticUrl.value = data.phonetic_url
    if (data && data.ai_base_url != null) aiBaseUrl.value = data.ai_base_url
    if (data && data.ai_api_key != null) aiApiKey.value = data.ai_api_key
    if (data && data.ai_model != null) aiModel.value = data.ai_model
    if (data && data.ocr_url != null) ocrUrl.value = data.ocr_url
    if (data && data.public_url != null) publicUrl.value = data.public_url
    if (data && data.wecom_corp_id != null) wecomCorpId.value = data.wecom_corp_id
    if (data && data.wecom_agent_id != null) wecomAgentId.value = data.wecom_agent_id
    if (data && data.wecom_secret != null) wecomSecret.value = data.wecom_secret
  } catch {
    // 忽略加载失败，沿用默认值
  }
}

async function loadCache() {
  try {
    const data = await systemApi.getAudioCache()
    cacheCount.value = data?.count || 0
    cacheSize.value = data?.size || 0
    cacheSizeText.value = formatSize(cacheSize.value)
  } catch {
    cacheCount.value = 0
    cacheSize.value = 0
    cacheSizeText.value = '0 B'
  }
}

async function save() {
  saving.value = true
  try {
    await systemApi.saveSettings({
      chinese_interval: chineseInterval.value,
      english_interval: englishInterval.value,
      chinese_random: chineseRandom.value,
      english_random: englishRandom.value,
      chinese_reveal: chineseReveal.value,
      english_reveal: englishReveal.value,
    })
    ElMessage.success('设置已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    saving.value = false
  }
}

async function saveVoice() {
  savingVoice.value = true
  try {
    await systemApi.saveSettings({
      chinese_voice: zhVoice.value,
      english_voice: enVoice.value,
    })
    ElMessage.success('语音音色已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingVoice.value = false
  }
}

async function saveDict() {
  savingDict.value = true
  try {
    await systemApi.saveSettings({
      translate_url: translateUrl.value,
      phonetic_url: phoneticUrl.value,
    })
    ElMessage.success('词典接口已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingDict.value = false
  }
}

async function saveOcr() {
  savingOcr.value = true
  try {
    await systemApi.saveSettings({
      ocr_url: ocrUrl.value.trim(),
    })
    ElMessage.success('OCR 服务地址已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingOcr.value = false
  }
}

async function saveAi() {
  savingAi.value = true
  try {
    await systemApi.saveSettings({
      ai_base_url: aiBaseUrl.value,
      ai_api_key: aiApiKey.value,
      ai_model: aiModel.value,
    })
    ElMessage.success('AI 服务配置已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingAi.value = false
  }
}

async function saveWecom() {
  savingWecom.value = true
  try {
    await systemApi.saveSettings({
      public_url: publicUrl.value.trim(),
      wecom_corp_id: wecomCorpId.value.trim(),
      wecom_agent_id: wecomAgentId.value.trim(),
      wecom_secret: wecomSecret.value,
    })
    ElMessage.success('企业微信通知配置已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingWecom.value = false
  }
}

async function testAi() {
  testingAi.value = true
  aiTestMsg.value = ''
  try {
    const res = await systemApi.testAi({
      ai_base_url: aiBaseUrl.value,
      ai_api_key: aiApiKey.value,
      ai_model: aiModel.value,
    })
    aiTestOk.value = !!res?.ok
    aiTestMsg.value = res?.message || (res?.ok ? '连接成功' : '连接失败')
  } catch (e) {
    aiTestOk.value = false
    aiTestMsg.value = '请求失败：' + (e?.response?.data?.detail || e?.message || '请检查后端服务')
  } finally {
    testingAi.value = false
  }
}

async function testWecom() {
  testingWecom.value = true
  wecomTestMsg.value = ''
  try {
    const res = await systemApi.testWecom({
      public_url: publicUrl.value.trim(),
      wecom_corp_id: wecomCorpId.value.trim(),
      wecom_agent_id: wecomAgentId.value.trim(),
      wecom_secret: wecomSecret.value,
    })
    wecomTestOk.value = !!res?.ok
    wecomTestMsg.value = res?.message || (res?.ok ? '测试成功' : '测试失败')
  } catch (e) {
    wecomTestOk.value = false
    wecomTestMsg.value = '请求失败：' + (e?.response?.data?.detail || e?.message || '请检查后端服务')
  } finally {
    testingWecom.value = false
  }
}

async function previewZh() {
  if (!zhVoice.value) {
    ElMessage.warning('请先选择中文音色')
    return
  }
  // 在用户手势内预解锁音频播放权限，避免异步请求后浏览器拦截自动播放
  try {
    const unlock = new Audio()
    unlock.volume = 0
    unlock.play().catch(() => {})
  } catch {}
  playingZh.value = true
  try {
    const res = await systemApi.previewVoice({ voice: zhVoice.value })
    if (res?.status === 'ok' && res.url) {
      const audio = new Audio(res.url)
      audio.play().catch(() => {})
    } else {
      ElMessage.warning('试听生成失败，请检查网络或 edge-tts 服务')
    }
  } catch (e) {
    ElMessage.error('试听失败：' + (e?.message || '请稍后再试'))
  } finally {
    playingZh.value = false
  }
}

async function previewEn() {
  if (!enVoice.value) {
    ElMessage.warning('请先选择英文音色')
    return
  }
  try {
    const unlock = new Audio()
    unlock.volume = 0
    unlock.play().catch(() => {})
  } catch {}
  playingEn.value = true
  try {
    const res = await systemApi.previewVoice({ voice: enVoice.value })
    if (res?.status === 'ok' && res.url) {
      const audio = new Audio(res.url)
      audio.play().catch(() => {})
    } else {
      ElMessage.warning('试听生成失败，请检查网络或 edge-tts 服务')
    }
  } catch (e) {
    ElMessage.error('试听失败：' + (e?.message || '请稍后再试'))
  } finally {
    playingEn.value = false
  }
}

async function cleanAudio() {
  cleaning.value = true
  try {
    const res = await systemApi.cleanAudio()
    const deleted = res?.deleted || 0
    cacheCount.value = res?.count || 0
    cacheSize.value = res?.size || 0
    cacheSizeText.value = formatSize(cacheSize.value)
    ElMessage.success(`已清理 ${deleted} 个音频文件`)
  } catch (e) {
    ElMessage.error('清理失败：' + (e?.message || '请稍后再试'))
  } finally {
    cleaning.value = false
  }
}

async function resetDatabase() {
  try {
    await ElMessageBox.confirm(
      '此操作将清空所有年级、单元、系统设置和听写统计数据，恢复到初始状态。\n\n此操作不可逆，确定继续？',
      '数据库重置',
      {
        type: 'warning',
        confirmButtonText: '确认重置',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      }
    )
  } catch {
    return
  }
  resettingDb.value = true
  try {
    await systemApi.resetDatabase()
    ElMessage.success('数据库已重置为初始状态，请刷新页面')
    setTimeout(() => {
      window.location.reload()
    }, 1500)
  } catch (e) {
    ElMessage.error('重置失败：' + (e?.message || '请稍后再试'))
  } finally {
    resettingDb.value = false
  }
}

async function loadVersion() {
  try {
    const res = await systemApi.getVersion()
    appVersion.value = res.version || ''
  } catch (e) {
    appVersion.value = ''
  }
}

onMounted(() => {
  load()
  loadCache()
  loadVersion()
})
</script>

<style scoped>
.settings-page {
  padding: 4px;
}
.page-header {
  margin-bottom: 22px;
}
.page-title {
  margin: 0 0 6px;
  font-size: 22px;
  font-weight: 700;
  color: #1f2329;
}
.page-desc {
  margin: 0;
  font-size: 13px;
  color: #909399;
}
.setting-card {
  margin-bottom: 18px;
  border-radius: var(--radius);
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.card-title {
  font-size: 15px;
  font-weight: 600;
  color: #1f2329;
}
.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 4px 0;
}
/* 默认听写设置：一行两个 */
.setting-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 40px;
  row-gap: 4px;
}
.setting-cell {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 4px 0;
  min-width: 0;
}
.setting-info {
  flex: 0 1 auto;
  min-width: 0;
  margin-right: 12px;
}
.setting-name {
  margin: 0 0 4px;
  font-size: 14px;
  font-weight: 500;
  color: #303133;
}
.setting-tip {
  margin: 0;
  font-size: 12px;
  color: #909399;
  line-height: 1.5;
}
.setting-control {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
}
.setting-control :deep(.el-input-number) {
  width: 90px;
  --el-component-size: 32px;
}
.save-btn {
  flex: 0 0 auto;
}
.voice-control {
  gap: 12px;
}
.voice-select {
  min-width: 240px;
  width: 240px;
}
.voice-control :deep(.el-button) {
  height: 40px;
  padding: 0 20px;
  font-size: 15px;
}
.voice-control :deep(.el-select__wrapper) {
  font-size: 15px;
}
.dict-url-control {
  flex-wrap: wrap;
}
.dict-url-control :deep(.el-input) {
  flex: 1 1 320px;
  min-width: 280px;
}
.dict-url-control .save-btn {
  flex: 0 0 auto;
}
/* AI 连接测试结果提示 */
.ai-test-control {
  display: flex;
  align-items: center;
  gap: 12px;
}
.ai-test-msg {
  font-size: 13px;
  line-height: 1.4;
}
.ai-test-msg.ok {
  color: #18a058;
}
.ai-test-msg.fail {
  color: #d03050;
}
/* 卡片底部统一保存按钮区 */
.card-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
/* 企业微信通知：对外地址等单行占满 */
.setting-control.control-wide {
  flex: 1 1 auto;
  min-width: 240px;
}
.setting-control.control-wide :deep(.el-input) {
  width: 100%;
}
/* 卡片标题右侧说明 */
.card-sub {
  font-size: 12px;
  font-weight: 400;
  color: #909399;
  margin-left: 8px;
}
.card-head {
  display: flex;
  align-items: baseline;
}
/* AI 卡片底部：连接测试 + 提示 + 保存 横向排列 */
.ai-card-actions {
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
}
/* 词典接口：说明文字与输入框上下堆叠，避免长地址与文字挤在一行 */
.setting-row.stacked {
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
}
.setting-row.stacked .setting-info {
  flex: 0 0 auto;
}

@media (max-width: 600px) {
  .setting-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  .setting-grid {
    grid-template-columns: 1fr;
    column-gap: 0;
  }
  .setting-cell {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  .setting-control {
    width: 100%;
  }
  .setting-control :deep(.el-input-number),
  .setting-control .el-button {
    width: 100%;
  }
  .voice-control {
    flex-direction: column;
    align-items: stretch;
  }
  .voice-select {
    width: 100%;
  }
  .voice-control :deep(.el-button) {
    width: 100%;
  }
}
</style>

<template>
  <div class="settings-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">设置</h2>
        <p class="page-desc">调整听写默认参数，管理本地缓存数据。</p>
      </div>
      <!-- 退出登录：固定在页面右上角 -->
      <div class="page-actions">
        <el-button v-if="authEnabled" plain :loading="loggingOut" @click="logout">
          退出登录
        </el-button>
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
        <div class="setting-cell">
          <div class="setting-info">
            <p class="setting-name">已听写过的词语排到后面</p>
            <p class="setting-tip">开启后，听写时优先报还没听写过的词语，已经听写过的放到最后。</p>
          </div>
          <div class="setting-control">
            <el-switch
              v-model="seenLast"
              active-text="置后"
              inactive-text="关闭"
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
          <p class="setting-tip">英语词语获取中文意思所调用的接口地址（{word} 为占位符）。默认：https://dict.youdao.com/suggest?q={word}&amp;num=1&amp;doctype=json（必填，清空后保存会自动恢复默认）</p>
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
          <p class="setting-tip">英语词语获取音标所调用的接口地址（{word} 为占位符）。默认：https://api.dictionaryapi.dev/api/v2/entries/en/{word}（必填，清空后保存会自动恢复默认）</p>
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
          :icon="RefreshLeft"
          :disabled="savingDict"
          @click="resetDictUrls"
        >
          重置默认
        </el-button>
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
          <p class="setting-tip">调用 VisionHub 识别图片中文字的地址，自动拼接 /ocr。留空则使用内置默认：http://localhost:1010</p>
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
          <p class="setting-tip">OpenAI 兼容的 API 基地址，会自动拼接 /chat/completions。留空则使用内置默认：https://api.openai.com/v1</p>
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
          <p class="setting-tip">调用 AI 服务所需的密钥（Bearer Token），明文显示，方便核对。</p>
        </div>
        <div class="setting-control dict-url-control">
          <el-input
            v-model="aiApiKey"
            size="large"
            placeholder="sk-..."
          />
        </div>
      </div>
      <div class="setting-row stacked">
        <div class="setting-info">
          <p class="setting-name">模型名称</p>
          <p class="setting-tip">调用的模型 ID。留空则使用内置默认：gpt-4o-mini（可改为 deepseek-chat、qwen-turbo 等）。</p>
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

    <!-- MQTT 每日学习播报（Home Assistant → 小爱同学） -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">MQTT 语音播报</span>
          <span class="card-sub">每天定时把当天语文 / 英语学习词语数发到 MQTT，由 Home Assistant 让小爱同学播报</span>
        </div>
      </template>
      <div class="setting-grid">
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">启用每日播报</p>
            <p class="setting-tip">关闭后到点不发送；当天没有学习记录也会播报「今天没有学习词语」。</p>
          </div>
          <div class="setting-control control-wide">
            <el-switch v-model="mqttEnabled" />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">MQTT 服务器</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="mqttBroker" placeholder="如 192.168.2.2" clearable />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">端口</p>
          </div>
          <div class="setting-control control-wide">
            <el-input-number v-model="mqttPort" :min="1" :max="65535" controls-position="right" />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">用户名</p>
            <p class="setting-tip">broker 无需认证可留空</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="mqttUser" clearable />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">密码</p>
          </div>
          <div class="setting-control control-wide">
            <el-input v-model="mqttPassword" type="password" show-password clearable placeholder="MQTT 密码" />
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">发布主题</p>
            <p class="setting-tip">HA 自动化需订阅同一个主题。</p>
          </div>
          <div class="setting-control control-wide">
            <el-select v-model="mqttTopic" placeholder="请选择发布主题" style="width: 100%">
              <el-option
                v-for="item in mqttTopicOptions"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </div>
        </div>
        <div class="setting-row">
          <div class="setting-info">
            <p class="setting-name">每日播报时间</p>
            <p class="setting-tip">按服务器本地时间，每天只播报一次。</p>
          </div>
          <div class="setting-control control-wide" style="display: flex; align-items: center; gap: 8px">
            <el-input-number v-model="mqttReportHour" :min="0" :max="23" controls-position="right" />
            <span>时</span>
            <el-input-number v-model="mqttReportMinute" :min="0" :max="59" controls-position="right" />
            <span>分</span>
          </div>
        </div>
      </div>
      <div class="card-actions ai-card-actions">
        <el-button plain :icon="Connection" :loading="testingMqtt" @click="testMqtt">测试</el-button>
        <el-button plain :icon="VideoPlay" :loading="reportingMqtt" @click="reportMqttNow">立即播报</el-button>
        <span v-if="mqttTestMsg" :class="['ai-test-msg', mqttTestOk ? 'ok' : 'fail']">{{ mqttTestMsg }}</span>
        <el-button type="primary" :loading="savingMqtt" @click="saveMqtt">保存</el-button>
      </div>
    </el-card>

    <!-- 数据备份与恢复 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">数据备份与恢复</span>
          <div class="card-head-actions">
            <el-button
              size="small"
              :icon="Upload"
              :loading="uploadingBackup"
              @click="pickRestoreFile"
            >
              从本地恢复
            </el-button>
            <el-button
              size="small"
              type="primary"
              :icon="FolderAdd"
              :loading="backingUp"
              @click="createBackup"
            >
              立即备份
            </el-button>
          </div>
        </div>
      </template>

      <p class="backup-desc">
        备份内容为年级 / 单元 / 词语 / 听写记录 + 全部语音文件，打包成 zip 保存在服务器
        {{ backupDir || 'data/backup' }}；恢复会覆盖当前数据，需要保留请先备份。
      </p>

      <div class="backup-toolbar">
        <span class="backup-count">已有备份 {{ backups.length }} 个</span>
        <el-button size="small" text :icon="Refresh" :loading="loadingBackups" @click="loadBackups">
          刷新
        </el-button>
      </div>

      <div v-if="!backups.length" class="backup-empty">
        暂无备份，点击右上角「立即备份」把当前所有单元与音频打包保存。
      </div>
      <div v-else class="backup-list">
        <div v-for="item in backups" :key="item.name" class="backup-item">
          <div class="backup-item-main">
            <span class="backup-item-name" :title="item.name">{{ item.name }}</span>
            <span class="backup-item-meta">{{ item.sizeText }} · {{ item.timeText }}</span>
          </div>
          <div class="backup-item-actions">
            <el-button
              size="small"
              type="primary"
              plain
              :icon="RefreshLeft"
              :loading="restoringName === item.name"
              @click="restoreFromServer(item)"
            >
              恢复
            </el-button>
            <el-button size="small" :icon="Download" @click="downloadBackupFile(item)">
              下载
            </el-button>
            <el-button
              size="small"
              type="danger"
              text
              :icon="Delete"
              :loading="deletingName === item.name"
              @click="deleteBackupFile(item)"
            >
              删除
            </el-button>
          </div>
        </div>
      </div>
      <input
        ref="restoreFileInput"
        type="file"
        accept=".zip,application/zip"
        hidden
        @change="onRestoreFileChange"
      />
    </el-card>

    <!-- 清理音频 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">清理音频</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">清理本地音频缓存</p>
          <p class="setting-tip">
            当前缓存 {{ cacheCount }} 个音频文件，共 {{ cacheSizeText }}。只删除已生成的语音文件，
            下次播放会自动重新生成。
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
    </el-card>

    <!-- 清理所有卡片 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">清理所有卡片</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">清空全部卡片数据</p>
          <p class="setting-tip">
            当前数据库 {{ dbSizeText }}：词语 {{ dbCounts.words }} 条 / 单元 {{ dbCounts.units }} 个 /
            年级 {{ dbCounts.grades }} 个 / 听写统计 {{ dbCounts.dictation_stats }} 条。
            将删除所有年级、单元、词语与听写记录，同时清理本地音频和听写照片。
            此操作不可逆，请谨慎使用。
          </p>
        </div>
        <div class="setting-control">
          <el-button
            type="danger"
            :icon="Delete"
            :loading="resettingDb"
            @click="clearAllCards"
          >
            清空所有卡片
          </el-button>
        </div>
      </div>
    </el-card>

    <!-- 访问密码 -->
    <el-card class="setting-card" shadow="never">
      <template #header>
        <div class="card-head">
          <span class="card-title">访问密码</span>
        </div>
      </template>
      <div class="setting-row">
        <div class="setting-info">
          <p class="setting-name">修改访问密码</p>
        </div>
      </div>
      <div class="pwd-form">
        <el-input
          v-model="newPassword"
          type="password"
          show-password
          placeholder="新密码（至少 4 位）"
        />
        <el-input
          v-model="confirmPassword"
          type="password"
          show-password
          placeholder="确认新密码"
          @keyup.enter="savePassword"
        />
        <div class="pwd-actions">
          <el-button type="primary" :loading="savingPwd" @click="savePassword">
            修改密码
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
          <el-tag type="info" effect="plain">版本 {{ appVersion || '1.2' }}</el-tag>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import {
  Check,
  Delete,
  VideoPlay,
  Connection,
  Promotion,
  RefreshLeft,
  FolderAdd,
  Refresh,
  Upload,
  Download,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { systemApi } from '@/api/dictation'
import authApi from '@/api/auth'
import { downloadBlob } from '@/utils/download'

const chineseInterval = ref(6)
const englishInterval = ref(6)
const chineseRandom = ref(true)
const englishRandom = ref(true)
const chineseReveal = ref(false)
const englishReveal = ref(false)
// 已听写过的词语排到后面（听写顺序，默认开启）
const seenLast = ref(true)
const saving = ref(false)
const cleaning = ref(false)
const resettingDb = ref(false)
const appVersion = ref('')
// 数据备份 / 恢复
const backups = ref([])
const backupDir = ref('')
const backingUp = ref(false)
const loadingBackups = ref(false)
const uploadingBackup = ref(false)
const restoringName = ref('')
const deletingName = ref('')
const restoreFileInput = ref(null)
// 访问密码
const authEnabled = ref(false)
const newPassword = ref('')
const confirmPassword = ref('')
const savingPwd = ref(false)
const loggingOut = ref(false)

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

// 词典接口的内置默认地址：这两项必填，清空后保存会自动恢复默认，不允许被删除
const DEFAULT_TRANSLATE_URL = 'https://dict.youdao.com/suggest?q={word}&num=1&doctype=json'
const DEFAULT_PHONETIC_URL = 'https://api.dictionaryapi.dev/api/v2/entries/en/{word}'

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
// MQTT 每日学习播报配置
const mqttEnabled = ref(false)
const mqttBroker = ref('')
const mqttPort = ref(1883)
const mqttUser = ref('')
const mqttPassword = ref('')
// 发布主题只允许从预设列表选择；后续新增播报功能时在这里追加即可
const mqttTopicOptions = [
  { value: 'slhub/dictation/daily', label: 'slhub/dictation/daily（每日学习播报）' },
]
const mqttTopic = ref(mqttTopicOptions[0].value)
const mqttReportHour = ref(20)
const mqttReportMinute = ref(0)
const savingMqtt = ref(false)
const testingMqtt = ref(false)
const reportingMqtt = ref(false)
const mqttTestMsg = ref('')
const mqttTestOk = ref(false)
const testingAi = ref(false)
const aiTestMsg = ref('')
const aiTestOk = ref(false)

const cacheCount = ref(0)
const cacheSize = ref(0)
const cacheSizeText = ref('0 B')
// 清理所有卡片卡片：数据库文件大小与各表行数
const dbSize = ref(0)
const dbSizeText = ref('0 B')
const dbCounts = ref({ grades: 0, units: 0, words: 0, dictation_stats: 0 })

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
    if (data && data.seen_last != null) seenLast.value = !!data.seen_last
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
    if (data && data.mqtt_enabled != null) mqttEnabled.value = !!data.mqtt_enabled
    if (data && data.mqtt_broker != null) mqttBroker.value = data.mqtt_broker
    if (data && data.mqtt_port != null) mqttPort.value = Number(data.mqtt_port) || 1883
    if (data && data.mqtt_user != null) mqttUser.value = data.mqtt_user
    if (data && data.mqtt_password != null) mqttPassword.value = data.mqtt_password
    // 主题只允许预设值；老配置里若有自定义主题，回退到第一项，避免下拉框显示空白
    if (data && data.mqtt_topic != null) {
      mqttTopic.value = mqttTopicOptions.some((o) => o.value === data.mqtt_topic)
        ? data.mqtt_topic
        : mqttTopicOptions[0].value
    }
    if (data && data.mqtt_report_hour != null) mqttReportHour.value = Number(data.mqtt_report_hour)
    if (data && data.mqtt_report_minute != null) mqttReportMinute.value = Number(data.mqtt_report_minute)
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

// 数据库文件大小与各表行数（数据库清理卡片）
async function loadDatabaseInfo() {
  try {
    const data = await systemApi.getDatabaseInfo()
    dbSize.value = data?.size || 0
    dbSizeText.value = formatSize(dbSize.value)
    dbCounts.value = { ...dbCounts.value, ...(data?.counts || {}) }
  } catch {
    dbSize.value = 0
    dbSizeText.value = '0 B'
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
      seen_last: seenLast.value,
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
    // 必填项：清空后自动恢复内置默认地址（后端同样有此兜底，双保险）
    if (!translateUrl.value.trim()) translateUrl.value = DEFAULT_TRANSLATE_URL
    if (!phoneticUrl.value.trim()) phoneticUrl.value = DEFAULT_PHONETIC_URL
    await systemApi.saveSettings({
      translate_url: translateUrl.value.trim(),
      phonetic_url: phoneticUrl.value.trim(),
    })
    ElMessage.success('词典接口已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingDict.value = false
  }
}

// 重置词典接口：两个地址一键恢复内置默认并立即保存
async function resetDictUrls() {
  translateUrl.value = DEFAULT_TRANSLATE_URL
  phoneticUrl.value = DEFAULT_PHONETIC_URL
  await saveDict()
  ElMessage.success('已恢复默认词典接口地址')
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

async function saveMqtt() {
  savingMqtt.value = true
  try {
    await systemApi.saveSettings({
      mqtt_enabled: mqttEnabled.value,
      mqtt_broker: mqttBroker.value.trim(),
      mqtt_port: Number(mqttPort.value) || 1883,
      mqtt_user: mqttUser.value.trim(),
      mqtt_password: mqttPassword.value,
      mqtt_topic: mqttTopic.value.trim(),
      mqtt_report_hour: Number(mqttReportHour.value),
      mqtt_report_minute: Number(mqttReportMinute.value),
    })
    ElMessage.success('MQTT 播报配置已保存')
  } catch (e) {
    ElMessage.error('保存失败：' + (e?.message || '请稍后再试'))
  } finally {
    savingMqtt.value = false
  }
}

async function testMqtt() {
  testingMqtt.value = true
  mqttTestMsg.value = ''
  try {
    const res = await systemApi.testMqtt({
      mqtt_broker: mqttBroker.value.trim(),
      mqtt_port: String(mqttPort.value || 1883),
      mqtt_user: mqttUser.value.trim(),
      mqtt_password: mqttPassword.value,
      mqtt_topic: mqttTopic.value.trim(),
    })
    mqttTestOk.value = !!res?.ok
    mqttTestMsg.value = res?.message || (res?.ok ? '测试成功' : '测试失败')
  } catch (e) {
    mqttTestOk.value = false
    mqttTestMsg.value = '请求失败：' + (e?.response?.data?.detail || e?.message || '请检查后端服务')
  } finally {
    testingMqtt.value = false
  }
}

async function reportMqttNow() {
  reportingMqtt.value = true
  try {
    const res = await systemApi.mqttReportNow()
    mqttTestOk.value = !!res?.ok
    mqttTestMsg.value = res?.ok ? ('已播报：' + (res?.payload?.text || '')) : (res?.message || '发送失败')
  } catch (e) {
    mqttTestOk.value = false
    mqttTestMsg.value = '请求失败：' + (e?.response?.data?.detail || e?.message || '请检查后端服务')
  } finally {
    reportingMqtt.value = false
  }
}

// 当前试听音频引用：同一时刻只播一段，连点不叠音；离开页面时停止
let previewAudio = null
function stopPreviewAudio() {
  if (previewAudio) {
    try { previewAudio.pause() } catch (e) { /* noop */ }
    previewAudio = null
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
  stopPreviewAudio()
  playingZh.value = true
  try {
    const res = await systemApi.previewVoice({ voice: zhVoice.value })
    if (res?.status === 'ok' && res.url) {
      const audio = new Audio(res.url)
      previewAudio = audio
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
  stopPreviewAudio()
  playingEn.value = true
  try {
    const res = await systemApi.previewVoice({ voice: enVoice.value })
    if (res?.status === 'ok' && res.url) {
      const audio = new Audio(res.url)
      previewAudio = audio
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

async function clearAllCards() {
  try {
    await ElMessageBox.confirm(
      '将删除所有年级 / 单元 / 词语、听写记录，以及本地音频与听写照片。\n\n此操作不可逆，确定继续？',
      '清空所有卡片',
      {
        type: 'warning',
        confirmButtonText: '确认清空',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      }
    )
  } catch {
    return
  }
  resettingDb.value = true
  try {
    await systemApi.clearCards()
    ElMessage.success('所有卡片数据已清空，请刷新页面')
    setTimeout(() => {
      window.location.reload()
    }, 1500)
  } catch (e) {
    ElMessage.error('清空失败：' + (e?.message || '请稍后再试'))
  } finally {
    resettingDb.value = false
  }
}

// ---------------- 数据备份 / 恢复 ----------------
// 备份包统一存在服务器 data/backup，这里只负责触发与列表展示
function backupErrorText(e, fallback = '请稍后再试') {
  const detail = e?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  return e?.message || fallback
}

function formatBackupTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

async function loadBackups() {
  loadingBackups.value = true
  try {
    const res = await systemApi.listBackups()
    backupDir.value = res?.dir || ''
    backups.value = (res?.items || []).map((item) => ({
      ...item,
      sizeText: formatSize(item.size || 0),
      timeText: formatBackupTime(item.mtime),
    }))
  } catch (e) {
    ElMessage.error('读取备份列表失败：' + backupErrorText(e))
  } finally {
    loadingBackups.value = false
  }
}

async function createBackup() {
  backingUp.value = true
  try {
    const res = await systemApi.createBackup()
    ElMessage.success(
      `备份完成：${res?.file || ''}（${formatSize(res?.size || 0)}，音频 ${res?.audio_count || 0} 个）`,
    )
    await loadBackups()
  } catch (e) {
    ElMessage.error('备份失败：' + backupErrorText(e))
  } finally {
    backingUp.value = false
  }
}

async function confirmRestoreBackup(sourceText) {
  try {
    await ElMessageBox.confirm(
      `将用备份${sourceText}覆盖当前的年级 / 单元 / 词语 / 听写记录，以及本地音频文件。\n\n`
        + '恢复不会保留当前数据，如需回退请先点「立即备份」。确定继续？',
      '恢复备份',
      {
        type: 'warning',
        confirmButtonText: '确认恢复',
        cancelButtonText: '取消',
      },
    )
    return true
  } catch {
    return false
  }
}

function reloadPageSoon() {
  setTimeout(() => {
    window.location.reload()
  }, 1500)
}

async function restoreFromServer(item) {
  if (!(await confirmRestoreBackup(`「${item.name}」`))) return
  restoringName.value = item.name
  try {
    const res = await systemApi.restoreBackup(item.name)
    ElMessage.success(`恢复完成（音频 ${res?.audio_count || 0} 个），页面即将刷新`)
    reloadPageSoon()
  } catch (e) {
    ElMessage.error('恢复失败：' + backupErrorText(e))
  } finally {
    restoringName.value = ''
  }
}

function pickRestoreFile() {
  restoreFileInput.value?.click()
}

async function onRestoreFileChange(event) {
  const input = event?.target
  const file = input?.files?.[0]
  // 清空 value，保证连续选择同一个文件也能触发 change
  if (input) input.value = ''
  if (!file) return
  if (!/\.zip$/i.test(file.name)) {
    ElMessage.warning('请选择 .zip 备份包')
    return
  }
  if (!(await confirmRestoreBackup(`「${file.name}」`))) return
  uploadingBackup.value = true
  try {
    const res = await systemApi.restoreBackupUpload(file)
    ElMessage.success(`恢复完成（音频 ${res?.audio_count || 0} 个），页面即将刷新`)
    reloadPageSoon()
  } catch (e) {
    ElMessage.error('恢复失败：' + backupErrorText(e))
  } finally {
    uploadingBackup.value = false
  }
}

async function downloadBackupFile(item) {
  try {
    const blob = await systemApi.downloadBackup(item.name)
    const saved = await downloadBlob(item.name, blob, 'application/zip')
    if (!saved) ElMessage.warning('当前环境无法直接下载，请在浏览器中打开本页下载')
  } catch (e) {
    ElMessage.error('下载失败：' + backupErrorText(e))
  }
}

async function deleteBackupFile(item) {
  try {
    await ElMessageBox.confirm(
      `确定删除备份「${item.name}」？删除后无法找回。`,
      '删除备份',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  deletingName.value = item.name
  try {
    await systemApi.deleteBackup(item.name)
    ElMessage.success('已删除备份')
    await loadBackups()
  } catch (e) {
    ElMessage.error('删除失败：' + backupErrorText(e))
  } finally {
    deletingName.value = ''
  }
}

// 访问密码：查询当前是否启用
async function loadAuthStatus() {
  try {
    const res = await authApi.status()
    authEnabled.value = !!res?.enabled
  } catch {
    authEnabled.value = false
  }
}

// 访问密码：启用 / 修改
async function savePassword() {
  const pwd = newPassword.value.trim()
  if (pwd.length < 4) {
    ElMessage.warning('新密码至少 4 位')
    return
  }
  if (pwd !== confirmPassword.value.trim()) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  savingPwd.value = true
  try {
    const res = await authApi.changePassword(pwd)
    authEnabled.value = !!res?.enabled
    newPassword.value = ''
    confirmPassword.value = ''
    ElMessage.success('密码已更新')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '保存失败，请稍后再试')
  } finally {
    savingPwd.value = false
  }
}

// 退出登录：清除 Cookie 并回到登录页
// APK：直接跳回原生「连接设置」页（服务器地址 + 访问密码同屏），不显示网页登录引导页
async function logout() {
  loggingOut.value = true
  try {
    await authApi.logout()
    if (window.SLHubAndroid && typeof window.SLHubAndroid.logout === 'function') {
      window.SLHubAndroid.logout()
      return
    }
    ElMessage.success('已退出登录')
    window.dispatchEvent(new CustomEvent('slhub:unauthorized'))
  } catch {
    ElMessage.error('退出失败，请稍后再试')
  } finally {
    loggingOut.value = false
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
  loadDatabaseInfo()
  loadBackups()
  loadAuthStatus()
  loadVersion()
})

onBeforeUnmount(() => {
  // 离开设置页时停止仍在播放的试听音频
  stopPreviewAudio()
})
</script>

<style scoped>
.settings-page {
  padding: 4px;
}
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 22px;
}
.page-actions {
  flex: none;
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
/* 访问密码：表单与按钮 */
.pwd-form {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 10px 0 4px;
}
.pwd-form .el-input {
  width: 200px;
}
.pwd-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
@media (max-width: 768px) {
  .pwd-form .el-input {
    width: 100%;
  }
  .pwd-actions {
    width: 100%;
  }
  .pwd-actions .el-button {
    flex: 1;
    margin-left: 0;
  }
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
/* 数据备份 / 恢复：卡片头按钮 + 备份列表 */
.card-head-actions {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 8px;
}
.card-head-actions .el-button + .el-button {
  margin-left: 0;
}
.backup-desc {
  margin: 0 0 12px;
  font-size: 12px;
  color: #909399;
  line-height: 1.6;
}
.backup-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 0 8px;
  margin-bottom: 10px;
  border-bottom: 1px dashed var(--el-border-color-lighter, #ebeef5);
}
.backup-count {
  font-size: 13px;
  font-weight: 500;
  color: #606266;
}
.backup-empty {
  padding: 14px 0 4px;
  font-size: 12px;
  color: #909399;
}
.backup-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 0;
}
.backup-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--el-fill-color-lighter, #fafafa);
  border: 1px solid var(--el-border-color-lighter, #ebeef5);
}
.backup-item-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.backup-item-name {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.backup-item-meta {
  font-size: 12px;
  color: #909399;
}
.backup-item-actions {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 4px;
}
.backup-item-actions .el-button + .el-button {
  margin-left: 0;
}
@media (max-width: 768px) {
  .card-head {
    flex-wrap: wrap;
    gap: 8px;
  }
  .backup-toolbar {
    flex-wrap: wrap;
  }
  .backup-item {
    flex-direction: column;
    align-items: flex-start;
  }
  .backup-item-actions {
    width: 100%;
    justify-content: flex-end;
  }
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

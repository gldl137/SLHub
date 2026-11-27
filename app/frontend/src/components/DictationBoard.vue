<template>
  <div
    class="board"
    v-loading="loading"
    :style="boardBgStyle"
    :class="[themeClass, { 'is-switching': switching }]"
  >
    <!-- 1、液态彩虹波浪背景（Mesh 网格渐变 + 模糊光斑） -->
    <div class="board-mesh" aria-hidden="true"></div>
    <div class="board-stars" aria-hidden="true">
      <span class="star star--big" style="top:8%;left:10%"></span>
      <span class="star" style="top:15%;left:68%"></span>
      <span class="star star--small" style="top:20%;left:38%"></span>
      <span class="star star--big" style="top:28%;left:88%"></span>
      <span class="star star--small" style="top:34%;left:6%"></span>
      <span class="star" style="top:44%;left:26%"></span>
      <span class="star star--big" style="top:52%;left:72%"></span>
      <span class="star star--small" style="top:58%;left:14%"></span>
      <span class="star" style="top:64%;left:92%"></span>
      <span class="star star--small" style="top:72%;left:42%"></span>
      <span class="star star--big" style="top:80%;left:66%"></span>
      <span class="star star--small" style="top:86%;left:20%"></span>
      <span class="star" style="top:90%;left:50%"></span>
      <span class="star" style="top:46%;left:50%"></span>
      <span class="star star--small" style="top:12%;left:92%"></span>
    </div>

    <div v-if="!plan.length && !loading" class="empty">
      <el-empty description="该单元暂无词语" />
    </div>

    <template v-else>
      <!-- 2、彩虹描边单词卡片 -->
      <div class="flash-card">
        <!-- 学习模式：卡片顶部上单元 / 下单元（切换到上一个 / 下一个单元卡片） -->
        <div v-if="mode === 'study'" class="card-groupbar">
          <el-button
            class="group-btn"
            text
            :icon="DArrowLeft"
            :disabled="!hasPrevUnit"
            @click="switchUnit(-1)"
          >
            上单元
          </el-button>
          <el-button
            class="group-btn"
            text
            :disabled="!hasNextUnit"
            @click="switchUnit(1)"
          >
            下单元
            <el-icon class="group-btn__arrow"><DArrowRight /></el-icon>
          </el-button>
        </div>
        <div class="flash-card-inner">
          <div
            class="current-word"
            :class="{
              masked: !revealed,
              mastered: currentMastered,
              'is-clickable': mode === 'study',
            }"
            :title="mode === 'study' ? '点击音标/拼音播放，点击词语或注释切换显示' : ''"
            @click="onWordClick"
          >
            <!-- 学习模式：词语、注释各自点击切换显示（隐藏时用 5 个 * ）；
                 音标 / 拼音点击只负责播放音频，不改变显隐 -->
            <span class="word-text" @click.stop="onWordTextClick">{{ wordText }}</span>
            <span
              v-if="subject === 'english'"
              class="phonetic"
              :class="{ visible: currentItem && (revealed ? !!currentItem.phonetic : true) }"
              @click.stop="onPhoneticClick"
            >{{ phoneticText }}</span>
            <span
              v-if="subject === 'english'"
              class="pinyin"
              :class="{ visible: currentItem && (revealed ? !!currentItem.translation : true) }"
              @click.stop="onTransClick"
            >{{ transText }}</span>
            <span
              v-else
              class="pinyin pinyin-zh"
              :class="{ visible: currentItem && (revealed ? !!currentItem.pinyin : true) }"
              @click.stop="onPhoneticClick"
            >{{ pinyinText }}</span>
            <span
              v-if="subject !== 'english'"
              class="zhushi"
              :class="{ visible: currentItem && (revealed ? !!currentItem.translation : true) }"
              @click.stop="onTransClick"
            >{{ transText }}</span>
          </div>
          <audio ref="audioRef" :src="currentAudio" @ended="onEnded" @canPlay="onCanPlay" />
        </div>
      </div>

      <!-- 5、底部毛玻璃播放器面板 -->
      <div class="player-panel">
        <!-- 学习模式：间隔倒计时（橙色文字，总数进度条上方，常驻显示不跳动：
             连播等待时显示剩余秒数，其余时候显示当前间隔设置） -->
        <div v-if="mode === 'study'" class="study-countdown">
          <span class="study-countdown__text">
            {{ status === 'waiting' ? `${countdown} 秒后播下一个` : `间隔 ${interval} 秒` }}
          </span>
        </div>
        <!-- 4、单词计数总数进度条（位于播放按钮上方） -->
        <div
          class="candy-slider candy-slider--total"
          :class="{ 'is-full': progressTotal ? (progressCurrent / progressTotal) * 100 >= 100 : false }"
        >
          <el-progress
            class="prog-bar"
            :percentage="progressTotal ? (progressCurrent / progressTotal) * 100 : 0"
            :show-text="false"
            :stroke-width="10"
            :color="SLIDER_GRADIENT"
          />
          <div class="prog-meta">
            <span class="prog-val meta-left">{{ progressCurrent }}个</span>
            <span class="prog-label">总数</span>
            <span class="prog-val meta-right">{{ progressTotal }}个</span>
          </div>
        </div>

        <!-- 3、果冻泡泡按钮组 -->
        <div class="bubbles">
          <!-- 学习模式：上一首 / 播放 / 重新听 / 下一首 -->
          <template v-if="mode === 'study'">
            <el-button
              class="bubble bubble--nav"
              circle
              :icon="DArrowLeft"
              :disabled="currentIndex <= 0"
              title="上一首"
              @click="prevWord"
            />
            <el-button
              class="bubble bubble--blue"
              :class="{ 'is-pausing': playing }"
              circle
              :icon="playing ? VideoPause : CaretRight"
              :title="playing ? '暂停' : '朗读当前词语'"
              @click="playing ? pause() : playCurrent()"
            />
            <el-button
              class="bubble bubble--green"
              circle
              :icon="RefreshLeft"
              @click="playCurrent"
              :disabled="!plan.length"
              title="重新听当前词语"
            />
            <el-button
              class="bubble bubble--nav"
              circle
              :icon="DArrowRight"
              :disabled="currentIndex >= plan.length - 1"
              title="下一首"
              @click="nextWord"
            />
          </template>
          <!-- 听写模式：播放 / 重新听 / 上传照片 -->
          <template v-else>
            <el-button
              class="bubble bubble--blue"
              :class="{ 'is-pausing': playing }"
              circle
              :icon="playing ? VideoPause : CaretRight"
              :title="playing ? '暂停' : '朗读当前词语'"
              @click="playing ? pause() : playCurrent()"
            />
            <el-button
              class="bubble bubble--green"
              circle
              :icon="RefreshLeft"
              @click="playCurrent"
              :disabled="!plan.length"
              title="重新听当前词语"
            />
            <!-- 听写模式：保留上传照片按钮 -->
            <el-button
              class="bubble bubble--photo"
              circle
              :icon="Camera"
              :disabled="uploading || !grade || !unit || status !== 'ended'"
              :title="uploading ? '上传中…' : (status !== 'ended' ? '听写完才能上传图片' : '上传听写照片')"
              @click="onPickImage"
            />
          </template>
          <input
            ref="fileInput"
            type="file"
            accept="image/*"
            hidden
            @change="onFileChange"
          />
        </div>

        <!-- 自动播放被浏览器拦截时的兜底 -->
        <div v-if="needGesture && mode === 'dictation'" class="gesture-mask">
          <el-button class="bubble bubble--blue" size="large" :icon="VideoPlay" circle @click="startByGesture" />
          <p>点击开始听写</p>
        </div>

        <!-- 学习模式：已掌握进度（与听写进度条同款风格） -->
        <div
          v-if="mode === 'study'"
          class="candy-slider candy-slider--master"
          :class="{ 'is-full': plan.length ? (planMasteredCount / plan.length) * 100 >= 100 : false }"
        >
          <el-progress
            class="prog-bar"
            :percentage="plan.length ? (planMasteredCount / plan.length) * 100 : 0"
            :show-text="false"
            :stroke-width="10"
            :color="SLIDER_GRADIENT"
          />
          <div class="prog-meta prog-meta--master">
            <span class="prog-val meta-left">{{ planMasteredCount }} 个</span>
            <span class="prog-label">掌握</span>
            <span class="prog-val meta-right">{{ plan.length }} 个</span>
          </div>
        </div>

        <!-- 学习模式：间隔加减 + 随机 + 掌握（同一行，位于掌握进度条正下方） -->
        <div v-if="mode === 'study'" class="master-action master-action--with-interval">
          <div class="speed speed--inline">
            <span class="speed-label">间隔</span>
            <el-button
              class="bubble bubble--mini bubble--blue"
              circle
              :icon="Minus"
              :disabled="interval <= 0"
              @click="changeInterval(-1)"
            />
            <span class="interval-val">{{ interval }}</span>
            <el-button
              class="bubble bubble--mini bubble--blue"
              circle
              :icon="Plus"
              :disabled="interval >= 15"
              @click="changeInterval(1)"
            />
            <span class="speed-unit">秒</span>
          </div>
          <el-button
            class="bubble bubble--purple shuffle-btn study-shuffle"
            :class="{ active: shuffle }"
            circle
            :icon="MagicStick"
            @click="toggleShuffle"
            title="切换随机 / 顺序"
          />
          <el-button
            class="bubble bubble--master"
            :class="{ 'is-mastered': currentMastered }"
            circle
            :icon="Check"
            @click="toggleMastered"
            :title="currentMastered ? '取消掌握' : '标记为已掌握'"
          />
          <!-- 收藏按钮：紧挨「掌握」按钮 -->
          <el-button
            class="bubble bubble--fav"
            :class="{ 'is-fav': currentFavorite }"
            circle
            :icon="currentFavorite ? StarFilled : Star"
            :disabled="!currentItem"
            :title="currentFavorite ? '取消收藏当前词语' : '收藏当前词语'"
            @click="toggleFavorite"
          />
          <!-- 单词本按钮：紧挨收藏按钮 -->
          <el-button
            class="bubble bubble--wordbook"
            :class="{ 'is-in-wordbook': isWordInWordbooks(currentWordForWordbook) }"
            circle
            :icon="Collection"
            :disabled="!currentItem"
            title="加入单词本"
            @click="openWordbookPicker"
          />
        </div>

        <!-- 间隔进度条（仅听写模式：显示倒计时进度；学习模式只用下面的间隔加减） -->
        <div v-if="mode === 'dictation'" class="candy-slider candy-slider--interval">
          <el-progress
            class="prog-bar"
            :percentage="intervalProgress"
            :show-text="false"
            :stroke-width="10"
            :color="SLIDER_GRADIENT"
          />
          <div class="prog-meta">
            <span class="prog-val meta-left">{{ interval }}s</span>
            <span class="prog-label">间隔</span>
            <span class="prog-val meta-right">{{ countdown }}s</span>
          </div>
        </div>
        <!-- 间隔加减（仅听写模式；学习模式的间隔控件已与随机/掌握按钮同排） -->
        <div v-if="mode === 'dictation'" class="speed">
          <span class="speed-label">间隔</span>
          <el-button
            class="bubble bubble--mini bubble--blue"
            circle
            :icon="Minus"
            :disabled="interval <= 0"
            @click="changeInterval(-1)"
          />
          <span class="interval-val">{{ interval }}</span>
          <el-button
            class="bubble bubble--mini bubble--blue"
            circle
            :icon="Plus"
            :disabled="interval >= 15"
            @click="changeInterval(1)"
          />
          <span class="speed-unit">秒</span>
        </div>
        <!-- 听写报完：提示上传听写内容（图标按钮在上方按钮组，这里只有文字） -->
        <div v-if="mode === 'dictation' && status === 'ended'" class="upload-hint">
          <span class="upload-hint__text">请上传听写内容</span>
        </div>
      </div>
    </template>
    <WordbookPicker v-model="wordbookPickerOpen" :word="wordbookPickerWord" />
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import {
  VideoPlay,
  VideoPause,
  CaretRight,
  RefreshLeft,
  MagicStick,
  Check,
  Camera,
  Minus,
  Plus,
  DArrowLeft,
  DArrowRight,
  Star,
  StarFilled,
  Collection,
} from '@element-plus/icons-vue'
import dictationApi from '@/api/dictation'
import { favoriteIdsFor, syncFavorites, setFavorite } from '@/utils/favorites-store'
import { isWordInWordbooks, syncWordbookMembers } from '@/utils/wordbook-store'
import WordbookPicker from './WordbookPicker.vue'

// iOS 橘红色滑块填充色
const SLIDER_GRADIENT = 'linear-gradient(90deg, #ff8a66 0%, #ff5a3d 100%)'

const props = defineProps({
  subject: { type: String, required: true },
  grade: { type: String, default: '' },
  unit: { type: String, default: '' },
  // dictation：自动报听写（间隔/随机/遮词）；study：学习模式（常显词语，手动点读）
  mode: { type: String, default: 'dictation' },
  // 续听模式：已播放过的词 id 列表。传入时本轮从这些词之后继续，
  // 已播过的词不再重复播放，边播边写为增量追加（不覆盖旧记录）。
  resumeIds: { type: Array, default: () => [] },
  // 只听部分词（如仅听写错误的词）：传入需要听写的词 id 列表，
  // 本轮只播放这些词，进度分母也按这些词的总数计算。
  filterIds: { type: Array, default: () => null },
  // 音量 0-100，0 表示静音，由父组件（弹窗头部）控制
  volume: { type: Number, default: 80 },
  // 学习模式顶部「上一组 / 下一组」：同年级下是否存在上一个 / 下一个单元卡片
  hasPrevUnit: { type: Boolean, default: false },
  hasNextUnit: { type: Boolean, default: false },
})
const emit = defineEmits(['finished', 'started', 'switch-unit', 'study-count'])
// 首次真正播放一个词后触发 started（仅一次），供父组件立即把卡片标记为"待检"
let startedEmitted = false

const loading = ref(false)
// 切换单元（上一组/下一组）过渡中：旧内容保持可见但禁止交互，数据到达后原地替换
const switching = ref(false)
// 单词主题背景：根据当前播放的单词词义决定渐变配色与专属动效（而非随机色）
// key 为关键词（含常见同义词），value 为 { colors:[a,b,c], theme:<动画类名> }
const THEME_MAP = [
  { keys: ['apple', 'fruit', 'banana', 'orange', 'pear', 'grape', 'tree', 'leaf', 'green', 'plant', 'grass', 'forest'], colors: ['#a8e063', '#56ab2f', '#c1df9b'], theme: 'theme-leaf' },
  { keys: ['ocean', 'sea', 'water', 'river', 'lake', 'wave', 'fish', 'blue', 'rain'], colors: ['#2193b0', '#6dd5ed', '#a1c4fd'], theme: 'theme-water' },
  { keys: ['space', 'star', 'moon', 'sky', 'night', 'galaxy', 'sun', 'planet', 'cosmos'], colors: ['#0f2027', '#203a43', '#2c5364'], theme: 'theme-star' },
  { keys: ['fire', 'flame', 'lava', 'hot', 'burn'], colors: ['#f12711', '#f5af19', '#fda085'], theme: 'theme-warm' },
  { keys: ['snow', 'ice', 'white', 'winter', 'cold', 'frost'], colors: ['#e6f0f9', '#cfe8ff', '#a1c4fd'], theme: 'theme-cool' },
  { keys: ['flower', 'rose', 'pink', 'love', 'spring', 'bloom'], colors: ['#ff9a9e', '#fecfef', '#fbc2eb'], theme: 'theme-pink' },
  { keys: ['mountain', 'hill', 'earth', 'brown', 'stone', 'rock', 'soil'], colors: ['#b79891', '#94716b', '#c9a27e'], theme: 'theme-earth' },
  { keys: ['cloud', 'wind', 'air', 'gray', 'fog', 'mist'], colors: ['#bdc3c7', '#e0eafc', '#cfd9df'], theme: 'theme-cool' },
  { keys: ['animal', 'cat', 'dog', 'lion', 'tiger', 'bird', 'bear', 'rabbit', 'fox', 'wolf', 'horse'], colors: ['#d38312', '#a83279', '#f3a183'], theme: 'theme-warm' },
  { keys: ['food', 'cake', 'bread', 'rice', 'meat', 'egg', 'milk', 'sweet', 'candy'], colors: ['#f7971e', '#ffd200', '#fceabb'], theme: 'theme-warm' },
  { keys: ['yellow', 'gold', 'sun', 'light', 'summer'], colors: ['#fceabb', '#f8b500', '#f6d365'], theme: 'theme-warm' },
  { keys: ['purple', 'violet', 'grape', 'dream', 'magic'], colors: ['#7f00ff', '#a18cd1', '#fbc2eb'], theme: 'theme-pink' },
  { keys: ['red', 'blood', 'heart', 'rose', 'anger'], colors: ['#cb2d3e', '#ef473a', '#ff7b89'], theme: 'theme-warm' },
  { keys: ['black', 'dark', 'night', 'shadow'], colors: ['#232526', '#414345', '#5f6368'], theme: 'theme-star' },
  { keys: ['metal', 'iron', 'steel', 'silver', 'gold'], colors: ['#bdc3c7', '#8e9eab', '#e0eafc'], theme: 'theme-cool' },
  { keys: ['spring', 'summer', 'autumn', 'fall', 'season'], colors: ['#f6d365', '#84fab0', '#a1c4fd'], theme: 'theme-leaf' },
  { keys: ['time', 'clock', 'day', 'hour', 'morning'], colors: ['#ffecd2', '#fcb69f', '#ffd194'], theme: 'theme-warm' },
  { keys: ['happy', 'joy', 'smile', 'laugh', 'good'], colors: ['#ffd194', '#ffb347', '#ff9a9e'], theme: 'theme-pink' },
  { keys: ['sad', 'blue', 'cry', 'tear', 'rain'], colors: ['#4b6cb7', '#6dd5ed', '#a1c4fd'], theme: 'theme-water' },
  { keys: ['car', 'bus', 'train', 'plane', 'ship', 'boat', 'vehicle'], colors: ['#536976', '#708090', '#a8c0ff'], theme: 'theme-cool' },
]

// 未知的单词：用单词哈希稳定映射到一个离散的鲜明色系，保证同一词颜色固定、
// 且不同词落入明显不同的色系（颜色"种类"多），而非连续的浅色
const PALETTE = [
  ['#ff6b6b', '#feca57', '#ff9ff3'], // 红橙粉
  ['#54a0ff', '#48dbfb', '#0abde3'], // 蓝青
  ['#1dd1a1', '#10ac84', '#c8f7c5'], // 绿
  ['#f368e0', '#ff9ff3', '#feca57'], // 紫粉金
  ['#ee5253', '#ff9f43', '#feca57'], // 暖红橙
  ['#5f27cd', '#341f97', '#c8d6e5'], // 深紫
  ['#00d2d3', '#48dbfb', '#c8f7c5'], // 青绿
  ['#ff9f43', '#feca57', '#ff6b6b'], // 橙红
  ['#576574', '#8395a7', '#c8d6e5'], // 灰蓝
  ['#10ac84', '#1dd1a1', '#feca57'], // 绿金
  ['#ff6b81', '#ff9ff3', '#a29bfe'], // 粉紫
  ['#0984e3', '#74b9ff', '#a29bfe'], // 蓝紫
  ['#e17055', '#fab1a0', '#ffeaa7'], // 陶土
  ['#6c5ce7', '#a29bfe', '#fd79a8'], // 紫粉
  ['#00b894', '#55efc4', '#81ecec'], // 薄荷
  ['#e84393', '#fd79a8', '#fab1a0'], // 玫红
]
function hashIndex(str) {
  let h = 0
  for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) >>> 0
  return h % PALETTE.length
}
function themeForWord(word) {
  const w = (word || '').toLowerCase().trim()
  if (w) {
    for (const t of THEME_MAP) {
      if (t.keys.some((k) => w.includes(k) || k.includes(w))) {
        return { colors: t.colors, theme: t.theme }
      }
    }
  }
  const idx = hashIndex(w || 'word')
  return { colors: PALETTE[idx], theme: 'theme-default' }
}
const bgColors = ref(['#a1c4fd', '#c2e9fb', '#fbc2eb'])
const currentTheme = ref('theme-default')
// 切换到某个单词时更新主题背景（颜色 + 动效）
function applyThemeForWord(word) {
  const t = themeForWord(word)
  bgColors.value = t.colors
  currentTheme.value = t.theme
  const [ga, gb, gc] = t.colors
  const rootEl = document.documentElement
  rootEl.style.setProperty('--bg-a', ga)
  rootEl.style.setProperty('--bg-b', gb)
  rootEl.style.setProperty('--bg-c', gc)
}
const boardBgStyle = computed(() => {
  const [a, b, c] = bgColors.value
  return {
    '--bg-a': a,
    '--bg-b': b,
    '--bg-c': c,
  }
})
const themeClass = computed(() => currentTheme.value)
const allWords = ref([]) // 原始词表（随机前）
const plan = ref([]) // 实际播放顺序
const currentIndex = ref(0)
const playing = ref(false)
const status = ref('idle') // idle | playing | waiting | ended
const interval = ref(6)
// 间隔倒计时改用时间戳驱动，保证进度条能平滑跑到 100% 再重置
const waitStart = ref(0)
const tick = ref(0)
const countdown = computed(() => {
  tick.value // 依赖 tick 触发响应式更新
  if (status.value !== 'waiting' || !waitStart.value) return 0
  const remaining = interval.value - (Date.now() - waitStart.value) / 1000
  return Math.max(0, Math.ceil(remaining))
})
const needGesture = ref(false)
const revealed = ref(false) // 词语是否已显示
const shuffle = ref(true) // 是否随机播放（默认开启）
// 设置项：已听写过的词语排到后面（后端 settings.seen_last，词条带 seen 标记）
const seenLast = ref(false)

// 学习模式：已掌握的词语（按 allWords 原始下标记录），本地保存
const mastered = ref([]) // 已掌握词在 allWords 中的下标数组
const currentMastered = computed(() => {
  if (props.mode !== 'study') return false
  const item = plan.value[currentIndex.value]
  return item ? mastered.value.includes(item._origIdx) : false
})
// 已听：标记播放过的词语（本地保存，可手动切换）
const heard = ref([]) // 已听词在 plan 中的下标数组
// 本次会话实际播放过的词（原始下标，按播放顺序去重），关闭时用于"听写记录"
const playedOrder = ref([])
// 续听模式：已完成（已播过）的词 id 集合，用于跳过不重报（进度仍按总词数显示）
const doneIds = ref(new Set())
// 当前界面（plan）内已掌握的词数：重学（filterIds）时 plan 只是部分词，
// 已掌握进度应按当前显示的词语数量重新计算，而非全部词表的掌握总数
const planMasteredCount = computed(
  () => plan.value.filter((p) => mastered.value.includes(p._origIdx)).length
)
// 已掌握 / 已听 进度持久化在后端数据库（dictation_stats 表），跨设备一致，不再用 localStorage
async function loadMastered() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.getProgress(props.subject, props.grade, props.unit)
    mastered.value = Array.isArray(res?.mastered) ? res.mastered : []
  } catch (e) {
    mastered.value = []
  }
}
async function loadHeard() {
  if (!props.subject || !props.grade || !props.unit) return
  try {
    const res = await dictationApi.getProgress(props.subject, props.grade, props.unit)
    heard.value = Array.isArray(res?.heard) ? res.heard : []
  } catch (e) {
    heard.value = []
  }
}
// 「已学习次数」的口径：由后端在该单元「全部掌握」时统一 +1
// （见 database.set_unit_progress），不再按"进入学习界面 / 播放过词"计数。
// 全掌握后这里读取后端返回的 study_times，通知父组件刷新卡片上的「已学习 N 次」。

async function saveMastered() {
  let studyTimes = null
  try {
    const res = await dictationApi.setProgress({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      mastered: mastered.value,
    })
    // 后端在「从未全掌握 → 全掌握」这一刻把 study_times +1，并随响应返回最新值
    if (res && res.study_times != null) studyTimes = Number(res.study_times) || 0
  } catch (e) {
    /* ignore */
  }
  if (studyTimes != null) emit('study-count', studyTimes)
  // 当前界面(plan)是否全部掌握：重学"只学错误词"时当前界面是错误词，全掌握即重学完成
  const planAllMastered = plan.value.length > 0 && planMasteredCount.value === plan.value.length
  // 当前界面全部掌握 → 持久化"已解决"(study_fail='pass')，刷新页面后学习按钮仍保持"已学习"。
  // 之后若听写记录又判定有错，save_word_results 会把 study_fail 设回 'fail'。
  if (planAllMastered) {
    dictationApi
      .setProgress({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        study_fail: 'pass',
      })
      .catch(() => {})
  }
  // 立即通知卡片更新"已学习"状态（无需关闭弹窗/刷新页面）
  window.dispatchEvent(
    new CustomEvent('slhub:mastered-changed', {
      detail: {
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        planAllMastered,
      },
    })
  )
}
function toggleMastered() {
  const item = currentItem.value
  if (!item) return
  const i = item._origIdx
  const pos = mastered.value.indexOf(i)
  if (pos >= 0) mastered.value.splice(pos, 1)
  else mastered.value.push(i)
  saveMastered()
}

const audioRef = ref(null)
const currentItem = computed(() => plan.value[currentIndex.value] || null)
// 切换当前词时同步更新单词主题背景（颜色 + 动效）
watch(
  () => currentItem.value?.word,
  (w) => { if (w) applyThemeForWord(w) },
  { immediate: true }
)
// 注意：切换词语（上一首 / 下一首 / 自动连播）时**保持**用户当前的显示状态，
// 不在这里重置 wordHidden / transHidden，避免每换一个词就要重新点一次隐藏。
// 进度计数：听写模式按"已播放数量 / 总词数"显示（续听时含历史断点，如 5/24），
// 而非按随机后的当前序号或剩余数量；学习模式沿用原序号显示。
const progressTotal = computed(() => {
  if (props.mode === 'study') return plan.value.length
  // repeat > 1 时同一个词会在 words 里重复出现，而 playedOrder 按词 id 去重，
  // 分母必须同样按 id 去重，否则进度条永远到不了 100%（停在 1/repeat）
  const ids = new Set(allWords.value.map((w) => w.id))
  return ids.size || plan.value.length
})
const progressCurrent = computed(() =>
  props.mode === 'study' ? currentIndex.value + 1 : playedOrder.value.length
)
// 间隔进度：基于时间戳计算实际经过比例，平滑跑满 100%
const intervalProgress = computed(() => {
  tick.value // 依赖 tick 触发响应式更新
  if (status.value !== 'waiting' || !waitStart.value || interval.value <= 0) return 0
  const elapsed = (Date.now() - waitStart.value) / 1000
  return Math.min(100, (elapsed / interval.value) * 100)
})
const currentAudio = computed(() => currentItem.value?.audio || '')

// 收藏：全局共享 Set，播放器/批改表格/收藏页任一处变更都会同步到这里
const favoriteIds = computed(() => favoriteIdsFor(props.subject, props.grade, props.unit))
const currentFavorite = computed(() => {
  const item = currentItem.value
  return !!item && favoriteIds.value.has(Number(item.id))
})
// 播放器的词语对象本身不带单元上下文，补齐后单词本按钮才能正确判断状态
const currentWordForWordbook = computed(() => {
  const item = currentItem.value
  if (!item) return null
  return {
    ...item,
    subject: props.subject,
    grade: props.grade,
    unit: props.unit,
  }
})
function loadFavorites() {
  return Promise.all([
    syncFavorites(props.subject, props.grade, props.unit),
    syncWordbookMembers(props.subject, props.grade, props.unit),
  ])
}
async function toggleFavorite() {
  const item = currentItem.value
  if (!item || !props.subject || !props.grade || !props.unit) return
  const wasFavorite = currentFavorite.value
  const key = Number(item.id)
  const set = favoriteIds.value
  if (wasFavorite) set.delete(key)
  else set.add(key) // 乐观更新
  try {
    await setFavorite(
      {
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        word_id: item.id,
        word: item.word || '',
        pinyin: item.pinyin || '',
        phonetic: item.phonetic || '',
        translation: item.translation || '',
        audio: item.audio || '',
      },
      !wasFavorite
    )
    ElMessage.success(wasFavorite ? '已取消收藏' : '已收藏，可在「收藏」页面查看')
  } catch (e) {
    if (wasFavorite) set.add(key)
    else set.delete(key)
    ElMessage.error('收藏操作失败，请重试')
  }
}

// 单词本：收藏按钮旁打开选择弹窗
const wordbookPickerOpen = ref(false)
const wordbookPickerWord = ref(null)
function openWordbookPicker() {
  const item = currentWordForWordbook.value
  if (!item) return
  wordbookPickerWord.value = { ...item }
  wordbookPickerOpen.value = true
}

// 隐藏时的固定掩码（不随词语长度变化）：
//   学习模式点击隐藏用 5 个 *；
//   听写模式沿用原来的 7 个（听写界面保持原样，不受学习模式改造影响）。
const MASK = '*****'
const MASK_DICTATION = '*******'

// 学习模式的独立显隐：词语 / 注释 各自点击切换；音标、拼音始终显示（点它播放音频）
const wordHidden = ref(false)
const transHidden = ref(false)
const wordText = computed(() => {
  if (!currentItem.value) return props.mode === 'study' ? MASK : MASK_DICTATION
  if (props.mode === 'study') return wordHidden.value ? MASK : currentItem.value.word
  return revealed.value ? currentItem.value.word : MASK_DICTATION
})
// 音标 / 拼音：
//   学习模式——始终显示（点击可播放音频）；
//   听写模式——保持原样，跟随 revealed 统一用 * 遮挡（听写时不能给发音提示）。
const phoneticText = computed(() => {
  if (!currentItem.value) return props.mode === 'study' ? '' : MASK_DICTATION
  if (props.mode === 'study') return currentItem.value.phonetic || ''
  return revealed.value ? currentItem.value.phonetic || '' : MASK_DICTATION
})
// 中文：拼音行（英文卡片的「音标」位置）
const pinyinText = computed(() => {
  if (!currentItem.value) return props.mode === 'study' ? '' : MASK_DICTATION
  if (props.mode === 'study') return currentItem.value.pinyin || ''
  return revealed.value ? currentItem.value.pinyin || '' : MASK_DICTATION
})
// 注释行（英语 / 中文通用）
const transText = computed(() => {
  if (!currentItem.value) return props.mode === 'study' ? MASK : MASK_DICTATION
  if (props.mode === 'study') return transHidden.value ? MASK : currentItem.value.translation || ''
  return revealed.value ? currentItem.value.translation || '' : MASK_DICTATION
})

let waitTimer = null
let countTimer = null
let wakeLock = null // 屏幕常亮锁（Screen Wake Lock）

// APK（WebView）兜底：非 https 页面不是安全上下文，没有 navigator.wakeLock，
// 改由原生 FLAG_KEEP_SCREEN_ON 保持常亮（SLHubAndroid 桥在 MainActivity 里注册）
function setNativeKeepScreenOn(on) {
  try {
    const bridge = window.SLHubAndroid
    if (bridge && typeof bridge.setKeepScreenOn === 'function') {
      bridge.setKeepScreenOn(!!on)
    }
  } catch (e) {
    if (import.meta.env.DEV) console.warn('[SLHub] native keepScreenOn failed', e)
  }
}

// 播放期间保持屏幕常亮，避免手机息屏/锁屏（兼容不支持该 API 的浏览器与 APK 壳）
async function requestWakeLock() {
  setNativeKeepScreenOn(true)
  if (!('wakeLock' in navigator)) return
  try {
    if (!wakeLock) wakeLock = await navigator.wakeLock.request('screen')
  } catch (e) {
    wakeLock = null
    if (import.meta.env.DEV) console.warn('[SLHub] wakeLock request failed', e)
  }
}
function releaseWakeLock() {
  setNativeKeepScreenOn(false)
  if (wakeLock) {
    wakeLock.release().catch((e) => {
      if (import.meta.env.DEV) console.warn('[SLHub] wakeLock release failed', e)
    })
    wakeLock = null
  }
}
// 切入后台时浏览器会自动释放 Wake Lock，回到前台且仍在播放时重新申请
function onVisibilityChange() {
  if (document.visibilityState === 'visible' && playing.value) requestWakeLock()
}

async function load() {
  if (!props.grade || !props.unit) return
  // 首次进入（还没有词卡）才显示加载遮罩；切换单元时保留旧内容原地替换，
  // 不弹遮罩，避免白色 loading 一闪
  loading.value = plan.value.length === 0
  startedEmitted = false
  needGesture.value = false
  // 收藏状态与词表并行加载（切换单元后同步反映当前单元的收藏情况）
  loadFavorites()
  // 听写记录被重置（重新听写/全新听写）时：旧听写照片立即删除，避免与新一轮听写记录对不上。
  // 判定依据：resumeIds 为空 = 记录被清掉重开（非续听）；续听(resumeIds 非空)保留旧记录，不删图。
  // 兜底逻辑：无论 restart/只听错误词/直接点听写，只要记录被重置，这里都保证旧图被清掉。
  if (props.mode !== 'study' && (!props.resumeIds || props.resumeIds.length === 0)) {
    dictationApi
      .deleteRecordImage(props.subject, props.grade, props.unit)
      .catch(() => {})
  }
  // 背景随单词主题变化：暂不在这里设置，等 buildPlan/playCurrent 拿到真实首词后再设，
  // 避免用空词算出的占位色导致进入界面时背景硬跳变（闪一下）。
  // 续听模式：用已播词列表初始化（保留旧记录，本轮增量追加）；
  // 全新听写：从空开始。这样复用组件实例时不会把上一轮残留拼进本轮。
  playedOrder.value =
    Array.isArray(props.resumeIds) && props.resumeIds.length
      ? props.resumeIds.slice()
      : []
  // 续听模式：把已播放过的词 id 记入 doneIds，本轮跳过这些词不重报，
  // 但进度计数仍按总词数显示（如 第 5 / 24），用户能看到整体进度。
  doneIds.value = new Set(
    Array.isArray(props.resumeIds) ? props.resumeIds.filter(Boolean) : []
  )
  try {
    const res = await dictationApi.startDictation({
      subject: props.subject,
      grade: props.grade,
      unit: props.unit,
      count: 0, // 全部
      // 学习模式：要求后端不洗牌，返回编辑原始顺序（已掌握置后由前端处理）
      ...(props.mode === 'study' ? { random: false } : {}),
    })
    allWords.value = (res.words || []).map((w, i) => ({ ...w, _origIdx: i }))
    // 只听部分词（例如只听写错误的词语）：过滤出目标词集合，进度分母相应变小
    const filterIds = Array.isArray(props.filterIds) && props.filterIds.length ? props.filterIds : null
    if (filterIds) {
      // 统一转数字比较，避免 filterIds(数字) 与词 id(可能是字符串) 类型不一致导致匹配失效
      const keep = new Set(filterIds.map(Number))
      allWords.value = allWords.value.filter((w) => keep.has(Number(w.id)))
    }
    if (res.settings?.interval) interval.value = res.settings.interval
    // 默认随机/顺序按科目读取「默认听写设置」（语文 chinese_random / 英语 english_random）
    shuffle.value = res.settings?.random !== false
    seenLast.value = res.settings?.seen_last === true
    // 学习模式：词语始终显示、按编辑顺序排列，进入时不自动播放；
    // 用户点播放后从当前词开始，按底部「间隔」自动连播下一首
    if (props.mode === 'study') {
      shuffle.value = false
      // 先等「已掌握 / 已听」进度回来再生成顺序：mastered 用于把已掌握词排到最后，
      // 不 await 的话首次进入读到的是空数组，「已掌握置后」永远不生效
      await Promise.all([loadMastered(), loadHeard()])
      buildPlan()
      currentIndex.value = 0
      revealed.value = true
      return
    }
    buildPlan()
    // 续听模式：将起始位置定位到第一个未播词，避免一打开就停在已播词上
    currentIndex.value = 0
    if (props.mode !== 'study' && doneIds.value.size) {
      let i = 0
      while (i < plan.value.length && doneIds.value.has(plan.value[i]?.id)) i += 1
      currentIndex.value = i
    }
    // 默认显示/隐藏词语按科目读取「默认听写设置」（语文 chinese_reveal / 英语 english_reveal，默认隐藏）
    revealed.value = res.settings?.reveal === true
    if (plan.value.length) playCurrent()
  } catch (e) {
    // 开启/切换单元失败：清掉旧单元数据，否则标题已是新单元、界面却还在播上一个单元的词
    allWords.value = []
    plan.value = []
    currentIndex.value = 0
    playedOrder.value = []
    stopSpeak()
    audioRef.value?.pause()
    playing.value = false
    status.value = 'idle'
    ElMessage.error('加载词语失败：' + (e?.response?.data?.detail || e?.message || '请稍后重试'))
  } finally {
    loading.value = false
    switching.value = false
  }
}

// 根据是否随机生成播放顺序
function buildPlan() {
  let list = allWords.value.slice()
  if (shuffle.value) {
    // 随机播放：打乱
    for (let i = list.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      ;[list[i], list[j]] = [list[j], list[i]]
    }
  }
  if (props.mode === 'study') {
    // 学习模式：已掌握的词语放到最后面
    const unmastered = list.filter((w) => !mastered.value.includes(w._origIdx))
    const masteredList = list.filter((w) => mastered.value.includes(w._origIdx))
    list = unmastered.concat(masteredList)
  }
  if (seenLast.value) {
    // 设置开启：已听写过的词语排到最后（稳定分区，组内保持上面的顺序）
    list = list.filter((w) => !w.seen).concat(list.filter((w) => w.seen))
  }
  plan.value = list
  // 续听模式不再从 plan 中删除已播词（保留总词数以正确显示 第 X / N 进度），
  // 已播词通过 doneIds 在播放时自动跳过。doneIds 已在 load() 中根据 resumeIds 初始化。
}

function toggleShuffle() {
  shuffle.value = !shuffle.value
  // 重排播放顺序，但把当前正在显示的词语锚定回原 currentIndex 位置：
  // - 当前词语不变（仍显示同一词）
  // - currentIndex 数值不变 → 上一首 / 下一首 的 disabled 状态不变
  // - plan 中其余词已随机 → 从下一首开始按随机顺序播放
  // 不调用 playCurrent、不改 revealed / playing、不打断倒计时。
  const keepId = currentItem.value?.id
  const anchor = currentIndex.value
  buildPlan()
  if (keepId != null && anchor >= 0 && anchor < plan.value.length) {
    const idx = plan.value.findIndex((p) => p.id === keepId)
    if (idx >= 0 && idx !== anchor) {
      const next = plan.value.slice()
      next[anchor] = plan.value[idx]
      next[idx] = plan.value[anchor]
      plan.value = next
    }
  }
}

// 播放当前词时，检测后续词语：已有音频则跳过，无音频则马上异步生成
function prefetchAudio(fromIdx) {
  const end = Math.min(plan.value.length, fromIdx + 3)
  for (let i = fromIdx; i < end; i++) {
    const it = plan.value[i]
    if (!it || !it.id) continue
    if (it.has_audio) continue // 已有音频，跳过
    dictationApi
      .generateAudio({ subject: props.subject, grade: props.grade, unit: props.unit, id: it.id })
      .then((res) => {
        it.has_audio = true // 生成成功标记，避免重复请求
        // 同步回填音频地址：否则这一轮里该词仍会走浏览器朗读（可能无声）
        if (res?.audio) it.audio = res.audio
      })
      .catch(() => {})
  }
}

// 播放某个词的音频：
//  - 已有音频文件 → 直接播放；
//  - 没有音频 → 先让后端生成（edge-tts）再播，避免退回浏览器 speechSynthesis：
//    部分安卓 WebView / 没装语音包的浏览器里 speak() 完全不出声，
//    表现为「点了播放，按钮已变成暂停，但一点声音都没有」。
function startItemAudio(item, onFail, isCancelled) {
  const cancelled = () => (typeof isCancelled === 'function' ? isCancelled() : false)
  const fail =
    onFail ||
    (() => {
      needGesture.value = true
      playing.value = false
      status.value = 'idle'
      speak(item.word)
    })
  const playNow = () =>
    new Promise((resolve) => {
      nextTick(() => {
        const a = audioRef.value
        if (!a) {
          resolve(false)
          return
        }
        a.volume = Math.max(0, Math.min(100, props.volume)) / 100
        a.muted = props.volume === 0
        a.load()
        a.play().then(() => resolve(true)).catch(() => resolve(false))
      })
    })

  // 让后端生成该词音频，成功后再播（生成失败才退回浏览器朗读）。
  // 异步回来时若用户已暂停/切词（cancelled），丢弃结果，避免「暂停后突然出声」。
  const generateThenPlay = () => {
    if (item.id == null) {
      fail()
      return
    }
    dictationApi
      .generateAudio({ subject: props.subject, grade: props.grade, unit: props.unit, id: item.id })
      .then((res) => {
        if (cancelled()) return
        if (res?.status === 'ok' && res.audio) {
          item.audio = res.audio
          item.has_audio = true
          playNow().then((ok) => {
            if (!ok && !cancelled()) fail()
          })
          return
        }
        fail()
      })
      .catch(() => {
        if (!cancelled()) fail()
      })
  }

  if (!item.audio || item.has_audio === false) {
    generateThenPlay()
    return
  }
  playNow().then((ok) => {
    if (cancelled()) return
    // start_dictation 返回的 audio 是「预测地址」，文件可能还没生成：404 时先生成再播，
    // 而不是直接退回浏览器朗读（部分安卓 WebView 的 speak() 完全无声）。
    if (!ok) generateThenPlay()
  })
}

function playCurrent() {
  clearTimers()
  // 先停掉浏览器朗读（TTS）：学习模式点「上一首/下一首」会自动朗读词语，
  // 若此时再点播放按钮，TTS 与音频文件会同时出声（听到两种声音），故播放前必须取消
  stopSpeak()
  // 学习模式：全部播完后（status=ended）再点播放，从第一首重新开始
  if (props.mode === 'study' && status.value === 'ended') {
    currentIndex.value = 0
    heard.value = []
  }
  // 续听模式：若当前词已播放过（在 doneIds 中），直接跳到下一词，不重报。
  // 同步跳过，避免对已播词空等间隔。全部跳过则结束本轮。
  if (props.mode !== 'study' && doneIds.value.size) {
    let guard = 0
    while (
      currentIndex.value < plan.value.length &&
      doneIds.value.has(plan.value[currentIndex.value]?.id) &&
      guard < plan.value.length + 1
    ) {
      currentIndex.value += 1
      guard += 1
    }
    if (currentIndex.value >= plan.value.length) {
      status.value = 'ended'
      playing.value = false
      releaseWakeLock()
      return
    }
  }
  playing.value = true
  status.value = 'playing'
  requestWakeLock()
  // 标记当前词为已听（本次会话内）
  if (!heard.value.includes(currentIndex.value)) heard.value.push(currentIndex.value)
  // 记录本次会话实际播放过的词（按播放顺序去重），用于"听写记录"弹窗。
  // 注意：存的是词语的稳定 id（而非原始下标），词表编辑后仍能正确定位到原词（方案 B）。
  const wid = currentItem.value?.id
  if (wid != null && !playedOrder.value.includes(wid)) playedOrder.value.push(wid)
  // 边播边写：当前词开始播放即把累积的完整播放顺序覆盖保存到数据库（不增听写次数），
  // 刷新或意外退出也能恢复已播顺序，不丢数据。fire-and-forget，失败不影响播放。
  if (wid != null) {
    dictationApi
      .savePlayedOrder({
        subject: props.subject,
        grade: props.grade,
        unit: props.unit,
        words: playedOrder.value,
      })
      .catch(() => {})
    // 首次真正播放一个词即通知父组件：本次听写已开始，卡片应立即变为"待检"
    if (!startedEmitted) {
      startedEmitted = true
      emit('started', wid)
    }
  }
  // 预取当前及后续词语音频（后台生成，不阻塞播放）
  prefetchAudio(currentIndex.value)
  const item = currentItem.value
  if (!item) return
  // 异步生成/播放回来时若已暂停或已切到别的词，直接丢弃结果
  startItemAudio(item, undefined, () => !playing.value || currentItem.value !== item)
}

// 学习模式：点击词语只播放「这个词」本身，走一次性的单次播放，
// 不进入连播 / 间隔倒计时流程（那是底部播放按钮的功能）
function playWordOnce() {
  const item = currentItem.value
  if (!item) return
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  // 状态置 idle：onEnded 只在 playing 时才会推进下一首，播完即停
  playing.value = false
  status.value = 'idle'
  // 点词同样：没有音频先生成再播（避免浏览器朗读无声），失败才退回 TTS
  // 若期间用户点了播放按钮进入连播、或已切词，则丢弃这次的异步结果
  startItemAudio(
    item,
    () => speak(item.word),
    () => playing.value || currentItem.value !== item,
  )
}

// 点击词语：仅学习模式生效（听写模式词语是遮住的，不响应点击）
function onWordClick() {
  if (props.mode !== 'study' || !plan.value.length) return
  playWordOnce()
}

// 学习模式：点词语 → 切换显示 / 5 个 * 隐藏
function onWordTextClick() {
  if (props.mode !== 'study') return
  wordHidden.value = !wordHidden.value
}

// 学习模式：点注释 → 切换显示 / 隐藏
function onTransClick() {
  if (props.mode !== 'study') return
  transHidden.value = !transHidden.value
}

// 学习模式：点音标 / 拼音 → 播放当前词音频（只重播这一个词，不推进顺序）
function onPhoneticClick() {
  if (props.mode !== 'study' || !plan.value.length) return
  playWordOnce()
}

function startByGesture() {
  needGesture.value = false
  playCurrent()
}

function onCanPlay() {
  if (playing.value && audioRef.value && audioRef.value.paused) {
    audioRef.value.play().catch(() => {
      needGesture.value = true
      playing.value = false
      status.value = 'idle'
    })
  }
}

// 停止浏览器语音朗读（TTS），保证同一时刻只有一种声音在响
function stopSpeak() {
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}

function speak(text) {
  if (!('speechSynthesis' in window)) return
  // 朗读前先停掉音频元素，避免音频与 TTS 叠加成两种声音
  audioRef.value?.pause()
  const u = new SpeechSynthesisUtterance(text)
  u.lang = props.subject === 'chinese' ? 'zh-CN' : 'en-US'
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(u)
}

function onEnded() {
  // 防重入：只有真正处于播放状态才处理，避免 ended 重复派发导致进度条被重置
  if (status.value !== 'playing') return
  if (currentIndex.value + 1 >= plan.value.length) {
    // 最后一个词播完：结束本轮（学习 / 听写一致，不自动回卷重播）
    status.value = 'ended'
    playing.value = false
    releaseWakeLock()
    return
  }
  // 听写 / 学习模式一致：进入间隔倒计时，到点自动播放下一首
  status.value = 'waiting'
  startWait()
}

function startWait() {
  clearTimers() // 确保没有残留的等待/计时器，避免重复进入
  waitStart.value = Date.now()
  tick.value = 0
  // 多延后 120ms，确保进度条先平滑跑满 100% 再切换到下一词
  waitTimer = setTimeout(() => {
    currentIndex.value += 1
    playCurrent()
  }, interval.value * 1000 + 120)
  countTimer = setInterval(() => {
    tick.value += 1
  }, 100)
}

function onIntervalChange() {
  // 调节间隔时，若正在准备倒计时，立即用新间隔重启，使调节实时生效
  if (status.value === 'waiting') {
    clearTimers()
    startWait()
  }
}

function changeInterval(delta) {
  const next = interval.value + delta
  if (next < 0 || next > 15) return
  interval.value = next
  onIntervalChange()
}

// ===== 听写照片上传（与听写记录弹窗共用同一后端接口，报完听写即可拍照上传）=====
const uploading = ref(false)
const fileInput = ref(null)

function onPickImage() {
  if (status.value !== 'ended') {
    ElMessage.warning('听写完才能上传图片')
    return
  }
  if (!props.grade || !props.unit) {
    ElMessage.warning('请先选择单元')
    return
  }
  if (fileInput.value) fileInput.value.click()
}

async function onFileChange(e) {
  const file = e.target.files && e.target.files[0]
  if (e.target) e.target.value = '' // 清空选择，允许连续上传同一文件
  if (!file) return
  if (!file.type.startsWith('image/')) {
    ElMessage.warning('请选择图片文件')
    return
  }
  if (file.size > 4 * 1024 * 1024) {
    ElMessage.warning('图片大小不能超过 4MB，请压缩后再上传（超过 4MB 在企业微信里无法显示）')
    return
  }
  uploading.value = true
  try {
    const res = await dictationApi.uploadRecordImage(props.subject, props.grade, props.unit, file)
    // 请求拦截器已把响应体解包，res 就是业务体；再取 res.data 永远拿不到 notified
    ElMessage.success('照片上传成功' + (res?.notified ? '，已推送企业微信通知' : ''))
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '照片上传失败')
  } finally {
    uploading.value = false
  }
}

// 暂停：停止播放与计时，保留当前词语位置，不自动前进
function pause() {
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  playing.value = false
  status.value = 'paused'
  releaseWakeLock()
}

// 学习模式：上一首 / 下一首 手动切换词语
// 切换后直接播放该词的音频（与连播同一音源，播完按间隔自动继续下一首），
// 不再用浏览器朗读（TTS），避免与音频文件同时出声
function switchWord(delta) {
  if (props.mode !== 'study' || !plan.value.length) return
  const target = currentIndex.value + delta
  if (target < 0 || target >= plan.value.length) return
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  playing.value = false
  status.value = 'idle'
  releaseWakeLock()
  currentIndex.value = target
  revealed.value = true // 学习模式词语常显
  // 标记该词为已听（本次会话内），并播放当前词
  if (!heard.value.includes(currentIndex.value)) heard.value.push(currentIndex.value)
  playCurrent()
}
function prevWord() {
  switchWord(-1)
}
function nextWord() {
  switchWord(1)
}

// 学习模式顶部「上一组 / 下一组」：切换到同年级下相邻的单元卡片。
// 单元数据由父组件（Dictation.vue）持有，这里只负责停播并发出切换请求，
// 父组件换 unit 后会重新 load 本组件。
function switchUnit(delta) {
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  playing.value = false
  status.value = 'idle'
  releaseWakeLock()
  emit('switch-unit', delta)
}

function clearTimers() {
  if (waitTimer) clearTimeout(waitTimer)
  if (countTimer) clearInterval(countTimer)
  waitTimer = null
  countTimer = null
}

// 音量变化：实时应用到当前音频元素（0 即静音）
watch(
  () => props.volume,
  (v) => {
    if (audioRef.value) {
      audioRef.value.volume = Math.max(0, Math.min(100, v)) / 100
      audioRef.value.muted = v === 0
    }
  },
  { immediate: true }
)

function reset() {
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  playing.value = false
  status.value = 'idle'
  needGesture.value = false
  releaseWakeLock()
  allWords.value = []
  plan.value = []
  currentIndex.value = 0
  revealed.value = false
  wordHidden.value = false
  transHidden.value = false
  heard.value = []
  doneIds.value = new Set()
}

// 切换单元（上一组 / 下一组）：只停播、清计时与位置，**保留旧词卡**，
// 等新单元数据返回后由 load() 内部 buildPlan 原地整体替换。
// 之前直接 reset() 会先清空 plan → 触发「暂无词语」空态 + 加载遮罩 → 屏幕白闪一下。
function softSwitchUnit() {
  clearTimers()
  stopSpeak()
  audioRef.value?.pause()
  playing.value = false
  status.value = 'idle'
  needGesture.value = false
  releaseWakeLock()
  currentIndex.value = 0
  heard.value = []
  doneIds.value = new Set()
  switching.value = true
}

watch(() => [props.grade, props.unit], () => {
  softSwitchUnit()
}, { immediate: false })

onBeforeUnmount(() => {
  clearTimers()
  // 离开界面时停掉仍在进行的朗读 / 音频，避免返回后残留声音
  stopSpeak()
  audioRef.value?.pause()
  releaseWakeLock()
  document.removeEventListener('visibilitychange', onVisibilityChange)
  // 清理写入 :root 的全局背景变量，避免组件卸载后污染其它页面/弹窗
  const rootEl = document.documentElement
  rootEl.style.removeProperty('--bg-a')
  rootEl.style.removeProperty('--bg-b')
  rootEl.style.removeProperty('--bg-c')
})
document.addEventListener('visibilitychange', onVisibilityChange)

defineExpose({ load, reset, pause, getPlayedOrder: () => playedOrder.value.slice() })
</script>

<style scoped>
/* ===== 1、液态彩虹波浪背景（Mesh 网格渐变） ===== */
.board {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  gap: 14px;
  min-height: 0;
  height: 100%;
  max-height: 100%;
  padding: 0;
  box-sizing: border-box;
  overflow: hidden;
  /* 背景渐变统一由弹窗遮罩层（.dictation-overlay）提供，此处保持透明，
     避免与 overlay 的渐变在衔接处产生色差/缝隙 */
  background: transparent;
}
/* Mesh 网格光斑：全页渐变统一由弹窗遮罩层（.dictation-overlay）承担，
   此处保持透明，避免卡片之间出现多块不同颜色的拼接 */
.board-mesh {
  position: absolute;
  inset: -15%;
  z-index: 0;
  pointer-events: none;
  background: transparent;
  animation: meshFloat 16s ease-in-out infinite alternate;
}
@keyframes meshFloat {
  0% { transform: translate3d(0, 0, 0) scale(1); }
  50% { transform: translate3d(4%, -3%, 0) scale(1.08); }
  100% { transform: translate3d(-3%, 4%, 0) scale(1.03); }
}
/* 主题专属微调（复用原动效类名） */
.theme-star .board-mesh {
  background: transparent;
  animation: meshFloat 22s ease-in-out infinite alternate, starTwinkle 4s ease-in-out infinite;
}
@keyframes starTwinkle { 0%, 100% { opacity: 0.85; } 50% { opacity: 0.5; } }
.theme-water .board-mesh { animation: meshFloat 12s ease-in-out infinite alternate, waterWave 9s ease-in-out infinite; }
@keyframes waterWave { 0%, 100% { transform: translateY(0) skewY(0deg); } 50% { transform: translateY(-2.5%) skewY(1.5deg); } }

/* 星光装饰 */
/* 背景星星已隐藏（删除视觉，保留 DOM，不影响功能） */
.board-stars { display: none; }

.board > :not(.board-mesh):not(.board-stars) { position: relative; z-index: 2; }

.empty { width: 100%; padding: 30px 0; }

/* ===== 2、iOS 控制中心式玻璃卡片 ===== */
.flash-card {
  width: 100%;
  max-width: 460px;
  flex: 0 0 auto;
  /* 单词卡片占弹窗内容区约 40% 高度（适配弹窗而非视口） */
  height: 40%;
  min-height: 260px;
  padding: 0;
  border-radius: 28px;
  /* 玻璃卡片：半透明白底 + 强模糊 + 1px 半透明白描边 + 柔和阴影 */
  background: rgba(255, 255, 255, 0.22);
  backdrop-filter: blur(30px) saturate(180%);
  -webkit-backdrop-filter: blur(30px) saturate(180%);
  border: 1px solid rgba(255, 255, 255, 0.4);
  /* 外阴影收紧：卡片下方只有 14px 间距就是播放面板，
     偏移大/模糊大（10px/26px）的深色阴影会压到面板上形成一条灰带；
     改成小偏移 + 小模糊，仅在卡片边缘留一圈淡投影 */
  box-shadow:
    0 4px 12px rgba(31, 41, 55, 0.08),
    inset 0 1px 0 rgba(255, 255, 255, 0.4);
  display: flex;
  /* 不加 overflow:hidden——它与本元素的 backdrop-filter 一起时，
     部分安卓 WebView 会把 box-shadow 裁掉或裁成硬边（底部阴影异常）；
     内层圆角与外层保持一致即可，无需裁切 */
  /* 顶部「上一组 / 下一组」用绝对定位悬浮，不参与卡片内部布局 */
  position: relative;
}
/* 切换单元过渡中：旧词卡保持可见，仅禁止交互，避免误操作旧单元的词语 */
.board.is-switching .flash-card,
.board.is-switching .player-panel,
.board.is-switching .card-groupbar {
  pointer-events: none;
}
/* 学习模式：单词卡片顶部的「上一组 / 下一组」（浮在卡片上层，不切割卡片玻璃质感） */
.card-groupbar {
  position: absolute;
  /* 左右留白对齐卡片 28px 圆角：原来 14px 时按钮压在圆弧上，看着特别贴边 */
  top: 12px;
  left: 26px;
  right: 26px;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  /* 空白区域不拦截卡片本身的点击 */
  pointer-events: none;
}
.group-btn {
  pointer-events: auto;
  height: 26px;
  padding: 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: rgba(31, 35, 41, 0.6) !important;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.24);
  border: 1px solid rgba(255, 255, 255, 0.42);
  box-shadow: none;
}
.group-btn:hover {
  background: rgba(255, 255, 255, 0.55);
}
.group-btn.is-disabled {
  color: rgba(31, 35, 41, 0.25) !important;
  background: rgba(255, 255, 255, 0.12);
  border-color: rgba(255, 255, 255, 0.25);
}
.group-btn__arrow {
  margin-left: 2px;
}
/* 学习模式：卡片顶部居中的「已学习 N 次」 */
.flash-card-inner {
  flex: 1 1 auto;
  /* 内层：柔和高光 + 透明，让玻璃透出背景渐变；
     圆角与外层保持同一半径（28px），既不露出直角也不产生「双边缘」 */
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.22), rgba(255, 255, 255, 0.05));
  border-radius: 28px;
  padding: 44px 16px 16px;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  box-shadow: none;
}
.current-word {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  user-select: none;
  /* 词语内容从上往下显示，并加大内部间距 */
  gap: 16px;
}
/* 学习模式：词语区域可点击重播 */
.current-word.is-clickable { cursor: pointer; }
.current-word.is-clickable:active { transform: scale(0.985); }
.current-word { transition: transform 0.12s ease; }
.current-word.masked { color: #b0b6c0; letter-spacing: 4px; }
.current-word.mastered .word-text { color: #21b573; }
.word-text {
  /* 黑色单词标题 */
  font-size: clamp(40px, 11vw, 64px);
  font-weight: 700;
  color: #1f2329;
  letter-spacing: 1px;
  line-height: 1.1;
  text-shadow: 0 2px 12px rgba(31, 35, 41, 0.08);
}
.phonetic, .pinyin, .zhushi {
  display: block;
  min-height: 24px;
  font-weight: 500;
  margin-top: 14px;
  letter-spacing: 0.5px;
  visibility: hidden;
}
.phonetic { font-size: clamp(22px, 5.5vw, 32px); color: #2f6fe6; font-family: "Cambria Math", "Segoe UI", sans-serif; }
/* 英文释义（翻译）为灰色注释 */
.pinyin { font-size: clamp(20px, 5vw, 30px); color: #6b7280 !important; }
/* 中文拼音保持蓝色（它是拼音而非注释） */
.pinyin-zh { color: #2f6fe6 !important; }
.zhushi { font-size: clamp(14px, 3.6vw, 18px); color: #6b7280 !important; line-height: 1.5; }
.phonetic.visible, .pinyin.visible, .zhushi.visible { visibility: visible; }

/* ===== 4、iOS 磨砂玻璃进度条（白色描边轨道 + 彩色填充 + 白色磨砂圆点滑块） ===== */
.candy-slider { width: 100%; max-width: 460px; }
/* 允许滑块圆点超出进度条显示（去除外层可能的 overflow 裁剪） */
.candy-slider :deep(.el-progress),
.candy-slider :deep(.el-progress-bar) {
  overflow: visible !important;
}
.candy-slider :deep(.el-progress-bar__outer) { overflow: visible !important; }
.candy-slider :deep(.el-progress-bar__inner) { overflow: visible !important; }
/* 个数进度条：置于播放卡片内，靠面板内部 gap 控制间距 */
.candy-slider--total { margin-top: 0; }
/* 学习模式：间隔倒计时（橙色文字，总数进度条上方）
   固定占位高度，倒计时出现/消失时面板不跳动 */
.study-countdown {
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.study-countdown__text {
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.5px;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.25);
}
.candy-slider .prog-bar { width: 100%; }
.candy-slider .prog-meta {
  display: flex;
  justify-content: space-between;
  width: 100%;
  margin-top: 6px;
}
/* 学习模式：已掌握文字置于两个数字之间，数字分列两端 */
.candy-slider .prog-meta--master {
  justify-content: space-between;
}
/* 掌握按钮行：位于掌握进度条正下方，居中并排 */
.master-action {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: 100%;
  margin-top: -16px;
}
/* 学习模式：间隔加减与随机/掌握按钮同排，故间隔控件不再占满整行 */
.master-action--with-interval {
  gap: 8px;
  flex-wrap: nowrap;
}
.master-action--with-interval .speed--inline {
  width: auto;
  gap: 8px;
}
.candy-slider .prog-label { font-size: 12px; color: rgba(255, 255, 255, 0.7); font-weight: 500; text-shadow: 0 1px 4px rgba(0, 0, 0, 0.2); }
.candy-slider .prog-val { font-size: 12px; color: rgba(255, 255, 255, 0.85); font-weight: 500; text-shadow: 0 1px 4px rgba(0, 0, 0, 0.2); }
/* 进度条轨道：白色磨砂底（未播放部分透出背景）+ 白色描边 + 淡紫外层光晕 */
.candy-slider :deep(.el-progress-bar__outer) {
  /* 底层：透明环（透出背景）+ 白色描边 */
  background: transparent !important;
  border: none !important;
  border-radius: 10px !important;
  height: 10px !important;
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.95),
    0 0 8px rgba(190, 155, 255, 0.4);
  overflow: visible !important;
}
/* 白色细条（始终存在，居中在透明环内，没进度时显示白色） */
.candy-slider :deep(.el-progress-bar__outer)::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 4px;
  right: 4px;
  transform: translateY(-50%);
  height: 4px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.9);
  z-index: 1;
}
.candy-slider :deep(.el-progress-bar__inner) {
  /* 上层：实心红色环，垂直居中在透明环内，上下透明 */
  position: absolute !important;
  top: 50% !important;
  left: 4px !important;
  transform: translateY(-50%) !important;
  background: linear-gradient(90deg, #ff8a66 0%, #ff5a3d 100%) !important;
  border-radius: 4px !important;
  height: 4px !important;
  box-sizing: border-box !important;
  max-width: calc(100% - 8px) !important;
  transition: width 0.2s linear;
  overflow: visible !important;
  z-index: 2;
}
/* 进度条跑满（100%）时，填充色由橘红变绿 */
.candy-slider.is-full :deep(.el-progress-bar__inner) {
  background: linear-gradient(90deg, #4be38a 0%, #21b573 100%) !important;
}
/* 滑块小圆圈：白色磨砂，紧贴红色条右端 */
.candy-slider :deep(.el-progress-bar__inner::after) {
  content: '';
  position: absolute;
  right: -10px;
  top: 50%;
  transform: translateY(-50%);
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  border: 1.5px solid rgba(255, 255, 255, 0.95);
  box-shadow:
    0 2px 6px rgba(0, 0, 0, 0.18),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
  z-index: 2;
}
/* 圆点内的红色实心小点 */
.candy-slider :deep(.el-progress-bar__inner::before) {
  content: '';
  position: absolute;
  right: -2px;
  top: 50%;
  transform: translateY(-50%);
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #ff9a7a 0%, #ff5a3d 60%, #c23a1e 100%);
  box-shadow: 0 1px 3px rgba(214, 36, 70, 0.5);
  z-index: 3;
}
/* 进度条满格时：圆点内的实心小点由红变绿 */
.candy-slider.is-full :deep(.el-progress-bar__inner::before) {
  background: radial-gradient(circle at 35% 30%, #7df0ac 0%, #21b573 60%, #138a52 100%);
  box-shadow: 0 1px 3px rgba(33, 181, 115, 0.5);
}

/* ===== 5、iOS 控制中心式底部悬浮玻璃面板 ===== */
.player-panel {
  width: 100%;
  max-width: 460px;
  padding: 32px 16px;
  border-radius: 28px;
  /* 悬浮玻璃面板：半透明 + 强磨砂模糊 + 1px 白描边 */
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.34), rgba(255, 255, 255, 0.2));
  backdrop-filter: blur(40px) saturate(220%);
  -webkit-backdrop-filter: blur(40px) saturate(220%);
  border: 1px solid rgba(255, 255, 255, 0.45);
  /* 贴边收敛的浅色光晕 + 顶部内高光 */
  box-shadow:
    0 0 10px rgba(255, 255, 255, 0.45),
    inset 0 1px 0 rgba(255, 255, 255, 0.45);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 40px;
  box-sizing: border-box;
}
.bubbles {
  display: flex;
  flex-wrap: nowrap;
  justify-content: center;
  align-items: center;
  gap: 14px;
  width: 100%;
  /* 防止在 flex column 面板内被压缩导致按钮溢出到进度条区域 */
  flex-shrink: 0;
}

/* ===== 3、iOS 玻璃按钮（透明 + 白色发光外框 + 中间白色实心圆 + 黑色图标） ===== */
.bubble {
  position: relative;
  border: none !important;
  color: #3a3f4a !important;
  border-radius: 50% !important;
  /* 透明底 + 模糊 */
  background: transparent !important;
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  /* 白色描边 + 多层白色发光 + 淡紫光晕 */
  box-shadow:
    0 0 0 1.5px rgba(255, 255, 255, 0.95),
    0 0 12px rgba(255, 255, 255, 0.7),
    0 0 24px rgba(255, 255, 255, 0.4),
    0 0 16px rgba(190, 155, 255, 0.5);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
  overflow: hidden;
  /* 防止窄屏 flex 压缩导致按钮变形 */
  flex: 0 0 auto;
}
/* 中间白色实心圆（居中，默认 42px，迷你按钮 28px） */
.bubble::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 1), 0 2px 8px rgba(0, 0, 0, 0.1);
  z-index: 1;
}
.bubble:hover { transform: translateY(-3px) scale(1.04); box-shadow: 0 0 0 1.5px rgba(255, 255, 255, 1), 0 0 16px rgba(255, 255, 255, 0.8), 0 0 28px rgba(255, 255, 255, 0.5), 0 0 20px rgba(190, 155, 255, 0.65); }
.bubble:active { transform: translateY(0) scale(0.97); }
.bubble:disabled { opacity: 0.45 !important; filter: grayscale(0.2); }
.bubble :deep(.el-icon) {
  color: #3a3f4a !important;
  font-size: 22px;
  position: relative;
  z-index: 3;
  filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.1));
}

/* 各色类统一透明（不再单独着色） */
.bubble--pink,
.bubble--green,
.bubble--orange,
.bubble--purple,
.bubble--blue,
.bubble--fav,
.bubble--master,
.bubble--nav {
  background: transparent !important;
}
/* 收藏按钮：未收藏为琥珀色空心星，收藏后金色实心圆 + 白色实心星 */
.bubble--fav :deep(.el-icon) { color: #f5a623 !important; }
.bubble--fav.is-fav::before {
  background: linear-gradient(180deg, #ffcc4d, #ff9f0a) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(255, 159, 10, 0.4) !important;
}
.bubble--fav.is-fav :deep(.el-icon) { color: #fff !important; }
/* 掌握/间隔行里的收藏、单词本按钮：与 mini 圆钮同尺寸 */
.master-action .bubble--fav,
.master-action .bubble--wordbook,
.speed .bubble--fav { width: 32px; height: 32px; }
.master-action .bubble--fav::before,
.master-action .bubble--wordbook::before,
.speed .bubble--fav::before { width: 30px; height: 30px; }
.bubble--wordbook :deep(.el-icon) { color: var(--brand) !important; }
.bubble--wordbook.is-in-wordbook::before {
  background: linear-gradient(180deg, #7fa3ff, var(--brand)) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(59, 108, 255, 0.4) !important;
}
.bubble--wordbook.is-in-wordbook :deep(.el-icon) { color: #fff !important; }
/* 学习模式：掌握按钮（默认绿色对勾） */
.bubble--master :deep(.el-icon) { color: #21b573 !important; filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.1)); }
/* 已掌握：中间白色实心圆变绿、图标转白，强调“已完成掌握” */
.bubble--master.is-mastered::before {
  background: linear-gradient(180deg, #2ed47a, #16a85c) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(22, 168, 92, 0.35) !important;
}
.bubble--master.is-mastered :deep(.el-icon) { color: #fff !important; }
/* 学习模式：随机按钮（与听写界面激活态一致） */
.study-shuffle { background: transparent !important; }
.study-shuffle.active {
  background: transparent !important;
  box-shadow: 0 0 0 1.5px rgba(255, 255, 255, 1), 0 0 16px rgba(255, 255, 255, 0.8), 0 0 20px rgba(190, 155, 255, 0.6);
}
.study-shuffle.active::before {
  background: linear-gradient(180deg, #ff8a66, #ff5a3d) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(255, 90, 61, 0.35) !important;
}
.study-shuffle.active :deep(.el-icon) { color: #ffffff !important; }
/* 听写照片上传按钮：蓝色实心圆 + 白色相机图标（区别于主播放的橘红态） */
.bubble--photo::before {
  background: linear-gradient(180deg, #6a8dff, #3b6cff) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(59, 108, 255, 0.35) !important;
}
.bubble--photo :deep(.el-icon) { color: #ffffff !important; }
/* 听写报完提示：请上传听写内容（仅文字，图标按钮在上方播放按钮组） */
.upload-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 2px;
}
.upload-hint__text {
  font-size: 20px;
  font-weight: 700;
  color: #ffe14d;
  text-shadow: 0 1px 4px rgba(0, 0, 0, 0.35);
}
/* 播放按钮保留中间白色实心圆 */
.bubble--blue::before { display: block; }
/* 播放按钮图标黑色（在白心上） */
.bubble--blue :deep(.el-icon) { color: #3a3f4a !important; filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.1)); }
/* 播放按钮的波纹动画保留 */
.bubble--blue:hover { box-shadow: 0 0 0 1.5px rgba(255, 255, 255, 1), 0 0 16px rgba(255, 255, 255, 0.8), 0 0 28px rgba(255, 255, 255, 0.5), 0 0 20px rgba(190, 155, 255, 0.65); }

.bubbles .bubble { width: 50px; height: 50px; } /* 正圆 */
.bubbles .bubble :deep(.el-icon) { font-size: 20px; }
.bubble--mini { width: 38px; height: 38px; border-radius: 50% !important; }
.bubble--mini :deep(.el-icon) { font-size: 16px; }
/* 迷你按钮的白色实心圆缩小到 28px */
.bubble--mini::before { width: 28px; height: 28px; }

/* 主播放按钮呼吸动画 */
.bubbles .bubble--blue {
  animation: bubbleBreathe 2.4s ease-in-out infinite;
}
/* 播放状态：白色实心圆变橘红色 */
.bubbles .bubble--blue.is-pausing::before {
  background: linear-gradient(180deg, #ff8a66, #ff5a3d) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5), 0 2px 8px rgba(255, 90, 61, 0.35) !important;
}
@keyframes bubbleBreathe {
  0%, 100% { transform: scale(1); }
  50%      { transform: scale(1.06); }
}

/* 间隔加减行 */
.speed {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: 100%;
  color: rgba(255, 255, 255, 0.9);
  font-size: 13px;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
}
.speed .interval-val { min-width: 20px; text-align: center; font-size: 16px; font-weight: 700; color: #ffffff; }
.speed .speed-label, .speed .speed-unit { font-size: 14px; font-weight: 500; }

/* 手势兜底遮罩 */
.gesture-mask {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #4b5563;
  font-size: 14px;
  font-weight: 600;
}

/* 底部安全区适配（浏览器为 iPhone home indicator，套壳 APK 里为安卓手势条） */
.player-panel { padding-bottom: calc(18px + var(--sab, 0px)); }

/* ===== 手机端/iPad：高度与间距随屏幕高度自适应 ===== */
@media (max-width: 1023px) {
  /* 注：.dictation-dialog 的移动端规则在本组件 scoped 内无效
     （弹窗 append-to-body，el-dialog__body 是 Element Plus 内部节点带不上 scope 属性），
     该规则已移至 Dictation.vue 的非 scoped 样式块 */
  /* 单词卡片高度跟随屏幕高度（加最高限制，超高屏不被拉得过高） */
  .flash-card { height: 43vh; min-height: 0; max-height: 640px; }
  /* 播放面板高度跟随屏幕高度（加最高限制） */
  .player-panel { min-height: 30vh; max-height: 540px; padding: 2.5vh 16px; }
  /* 窄屏下卡片宽度随屏幕宽度变化（去掉桌面 460px 上限，设一个更宽的上限避免过宽） */
  .flash-card,
  .player-panel { width: 100%; max-width: 650px; }
  /* 播放面板内部垂直分布随高度变化 */
  .player-panel { gap: 2vh; }
  /* 窄屏按钮间距缩小，避免挤压变形 */
  .bubbles { gap: 14px; flex-wrap: nowrap; }
}

/* ===== 手机端（窄屏）：单词卡片压缩，把空间让给底部播放控制 ===== */
@media (max-width: 768px) {
  .flash-card {
    height: 36vh;
    min-height: 0;
    max-height: 340px;
  }
  /* 卡片内边距同步收紧，避免文字贴边；顶部留出悬浮「上一组 / 下一组」的高度 */
  .flash-card-inner { padding: 40px 14px 12px; }
  /* 按钮行可能换行成两行，面板不再强撑高度，避免矮屏纵向拥挤 */
  .player-panel {
    min-height: 0;
    gap: 12px;
    padding: 12px 14px calc(12px + var(--sab, 0px));
  }
  /* 窄屏按钮组收紧间距 */
  .bubbles { gap: 10px; }
  /* 掌握按钮行：去掉桌面用的负边距，避免盖住上面的「掌握」文字；
     挤不下时允许换行，不会与进度条重叠 */
  .master-action {
    margin-top: 6px;
    gap: 6px;
    flex-wrap: wrap;
    row-gap: 8px;
  }
  .master-action--with-interval .speed--inline { gap: 6px; }
  /* 新增的收藏 / 单词本按钮在手机上放大触摸区 */
  .master-action .bubble--fav,
  .master-action .bubble--wordbook {
    width: 36px;
    height: 36px;
  }
  .master-action .bubble--fav::before,
  .master-action .bubble--wordbook::before {
    width: 34px;
    height: 34px;
  }
}

/* ===== 桌面端（min-width 1024px）：左右并排布局（左播放控制，右单词卡），含 iPad 横屏 ===== */
@media (min-width: 1024px) {
  .board {
    display: grid;
    grid-template-columns: 1.5fr 1fr;
    grid-template-rows: auto;
    column-gap: 48px;
    row-gap: 32px;
    align-items: center;
    justify-items: center;
    padding: 24px 48px;
    /* 内容区限宽居中，背景仍全屏 */
    width: 100%;
    max-width: 1360px;
    margin: 0 auto;
  }
  /* 背景装饰铺满整个 board */
  .board-mesh,
  .board-stars,
  .empty {
    grid-column: 1 / -1;
    grid-row: 1 / -1;
  }
  /* 左列上：单词卡片（与播放卡片等高、整体居中，随屏幕高度自适应变高变矮） */
  .flash-card {
    grid-column: 1;
    grid-row: 1;
    width: 100%;
    max-width: 100%;
    height: auto;
    /* 随视口高度伸缩：矮屏不至于挤、高屏自动加高；
       68vh 适配常见桌面/横屏，560px 兜底保证内容不塌，85vh 上限防止超高屏溢出滚动 */
    min-height: 360px;
    max-height: 600px;
    height: clamp(360px, 52vh, 600px);
    align-self: center;
  }
  /* 右列：播放控制面板（与单词卡片同在第一行、同高、同对齐、居中） */
  .player-panel {
    grid-column: 2;
    grid-row: 1;
    width: 100%;
    max-width: 100%;
    /* 高度自适应：学习模式比听写模式多一个“掌握进度条”，
       固定 52% + gap 会把按钮组压垮、导致按钮溢出到进度条区域 */
    height: auto;
    min-height: 360px;
    max-height: 600px;
    height: clamp(360px, 52vh, 600px);
    align-self: center;
    padding: 28px 24px;
  }
}
</style>

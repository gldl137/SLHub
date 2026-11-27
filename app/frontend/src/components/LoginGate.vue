<template>
  <div class="login-gate">
    <div class="login-card">
      <div class="login-brand">SLHub</div>
      <p class="login-tip">请输入访问密码</p>
      <el-input
        ref="pwdRef"
        v-model="password"
        class="login-input"
        type="password"
        show-password
        placeholder="访问密码"
        size="large"
        @keyup.enter="submit"
      />
      <!-- 登录提示（密码错误 / 失败次数过多被锁 10 分钟倒计时） -->
      <p v-if="errorTip" class="login-error">
        {{ errorTip }}<span v-if="lockLeft > 0">，{{ lockText }}后可重试</span>
      </p>
      <el-button
        class="login-btn"
        type="primary"
        size="large"
        :loading="loading"
        :disabled="lockLeft > 0"
        @click="submit"
      >
        {{ lockLeft > 0 ? '已锁定' : '登录' }}
      </el-button>
      <p class="login-hint">首次使用默认密码 admin，登录后请到「设置 → 访问密码」修改</p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import authApi from '@/api/auth'

const emit = defineEmits(['success'])

const password = ref('')
const loading = ref(false)
const pwdRef = ref(null)
// 登录卡片上的常驻提示（比一闪而过的 message 更容易看清）
const errorTip = ref('')
// 被限流时的剩余秒数（>0 期间禁用登录按钮）
const lockLeft = ref(0)
let lockTimer = null

const lockText = computed(() => {
  const total = lockLeft.value
  if (total <= 0) return ''
  const m = Math.floor(total / 60)
  const s = total % 60
  return m > 0 ? `${m} 分 ${String(s).padStart(2, '0')} 秒` : `${s} 秒`
})

function stopLockTimer() {
  if (lockTimer) {
    clearInterval(lockTimer)
    lockTimer = null
  }
}

function startLock(seconds) {
  const total = Math.max(1, Math.ceil(Number(seconds) || 0))
  stopLockTimer()
  lockLeft.value = total
  lockTimer = setInterval(() => {
    lockLeft.value = Math.max(0, lockLeft.value - 1)
    if (lockLeft.value <= 0) {
      stopLockTimer()
      errorTip.value = ''
    }
  }, 1000)
}

// 刷新页面时若已被锁，直接按服务端的 retry_after 继续倒计时，
// 避免用户以为可以登录、点了才弹 429
async function syncLockState() {
  try {
    const res = await authApi.status()
    const retry = Number(res?.retry_after) || 0
    if (retry > 0) {
      errorTip.value = '密码错误次数过多，登录已暂时锁定'
      startLock(retry)
    }
  } catch {
    /* 状态查询失败不阻塞登录 */
  }
}

onMounted(() => {
  // 自动聚焦密码框，减少一次点击
  setTimeout(() => pwdRef.value?.focus?.(), 80)
  syncLockState()
})

onBeforeUnmount(stopLockTimer)

async function submit() {
  if (lockLeft.value > 0) {
    ElMessage.warning(`密码错误次数过多，请 ${lockText.value}后再试`)
    return
  }
  const pwd = password.value
  if (!pwd) {
    ElMessage.warning('请输入访问密码')
    return
  }
  loading.value = true
  try {
    await authApi.login(pwd)
    errorTip.value = ''
    ElMessage.success('已登录')
    password.value = ''
    emit('success')
  } catch (e) {
    const status = e?.response?.status
    const detail = e?.response?.data?.detail
    // 后端 429 的 detail 是 { message, retry_after }，401 是纯字符串
    const detailText = typeof detail === 'string' ? detail : (detail?.message || '')
    if (status === 429) {
      errorTip.value = '密码错误次数过多，登录已暂时锁定'
      startLock(Number(detail?.retry_after) || 600)
    } else if (status === 401) {
      errorTip.value = detailText || '密码错误，请重新输入'
    } else {
      errorTip.value = detailText || e?.message || '登录失败，请稍后重试'
    }
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-gate {
  position: fixed;
  inset: 0;
  z-index: 3000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: linear-gradient(160deg, #eef3ff 0%, #f6f7fb 40%, #efeaff 100%);
}

.login-card {
  width: 100%;
  max-width: 340px;
  padding: 28px 22px 22px;
  border-radius: 20px;
  background: #fff;
  box-shadow: 0 18px 48px rgba(51, 78, 160, 0.16);
  text-align: center;
}

.login-brand {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 1px;
  color: #2f4bd8;
  margin-bottom: 6px;
}

.login-tip {
  margin: 0 0 18px;
  font-size: 14px;
  color: var(--text-secondary, #6b7280);
}

.login-input {
  margin-bottom: 14px;
}

/* 登录卡片内的错误 / 锁定倒计时提示（常驻，不随 message 消失） */
.login-error {
  margin: -4px 0 12px;
  font-size: 12.5px;
  line-height: 1.5;
  color: #f56c6c;
  text-align: left;
  word-break: break-all;
}

.login-btn {
  width: 100%;
  border-radius: 12px;
  font-weight: 600;
}

.login-hint {
  margin: 14px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-muted, #9aa1b1);
}
</style>

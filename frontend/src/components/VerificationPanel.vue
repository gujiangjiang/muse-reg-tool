<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { ElMessage } from 'element-plus'
import { cancelVerification, submitVerification } from '@/api/register'
import AppIcon from '@/components/AppIcon.vue'
import { useRuntimeStore } from '@/stores/runtime'

const runtime = useRuntimeStore()
const { singleRunId, singleVerification: prompt } = storeToRefs(runtime)
const code = ref('')
const methodId = ref('')
const busy = ref(false)
const now = ref(Date.now() / 1000)
let timer

onUnmounted(() => clearInterval(timer))
watch(() => prompt.value?.request_id, () => {
  clearInterval(timer)
  if (prompt.value) timer = setInterval(() => { now.value = Date.now() / 1000 }, 1000)
  code.value = ''
  methodId.value = prompt.value?.methods?.[0]?.method_id || ''
  now.value = Date.now() / 1000
}, { immediate: true })

const choosingMethod = computed(() => prompt.value?.kind === 'two_factor_method')
const title = computed(() => prompt.value?.kind === 'email_otp' ? '输入邮箱验证码' : '完成二次认证')
const remaining = computed(() => Math.max(0, Math.ceil((prompt.value?.expires_at || 0) - now.value)))
const resendIn = computed(() => Math.max(0, Math.ceil((prompt.value?.resend_available_at || 0) - now.value)))
const cleanCode = computed(() => code.value.replace(/\s/g, ''))
const validCode = computed(() => {
  if (!prompt.value || cleanCode.value.length !== prompt.value.code_length) return false
  return (prompt.value.numeric ? /^[0-9]+$/ : /^[A-Za-z0-9-]+$/).test(cleanCode.value)
})
const instructions = computed(() => {
  if (prompt.value?.kind === 'email_otp') return '验证码已发送，请打开此邮箱的收件箱，获取最新邮件中的 6 位验证码。'
  const type = prompt.value?.method?.method_type
  if (type === 'TOTP') return '请打开此账号绑定的验证器应用，输入当前动态验证码。'
  if (type === 'SMS') return '请查看此账号绑定手机收到的短信验证码。'
  if (type === 'RECOVERY_CODES') return '请输入启用二次认证时保存的一个恢复码。'
  if (type === 'ADMIN_CODES') return '请输入账号管理员提供的二次认证码。'
  return '请选择认证方式并按提示输入验证码。'
})

async function submit(action) {
  const current = prompt.value
  if (!current || busy.value || !remaining.value) return
  if (action === 'code' && !validCode.value) return
  busy.value = true
  try {
    await submitVerification(singleRunId.value, {
      request_id: current.request_id, action,
      ...(action === 'code' ? { code: cleanCode.value } : {}),
      ...(action === 'select_method' ? { method_id: methodId.value } : {}),
    })
    code.value = ''
    if (prompt.value?.request_id === current.request_id) prompt.value = null
    await runtime.refreshSingleState()
  } catch (e) {
    ElMessage.error(e.message)
    if (e.status === 409) await runtime.refreshSingleState()
  } finally {
    busy.value = false
  }
}

async function cancel() {
  if (busy.value) return
  busy.value = true
  try {
    await cancelVerification(singleRunId.value)
    code.value = ''
    prompt.value = null
    await runtime.refreshSingleState()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="prompt" class="verification-box" aria-live="polite">
    <div class="verification-heading">
      <strong>{{ title }}</strong>
      <el-tag type="warning" size="small">等待输入 · {{ remaining }} 秒</el-tag>
    </div>
    <div class="mono verification-email">{{ prompt.email }}</div>
    <p class="hint">{{ instructions }}</p>
    <el-alert v-if="prompt.message" :title="prompt.message" type="info" :closable="false" show-icon>
      <template #icon><AppIcon name="InfoFilled" /></template>
    </el-alert>
    <el-form label-position="top" class="verification-form" @submit.prevent="submit(choosingMethod ? 'select_method' : 'code')">
      <el-form-item v-if="choosingMethod" label="二次认证方式">
        <el-select v-model="methodId" :disabled="busy" style="width: 100%" aria-label="二次认证方式">
          <el-option v-for="method in prompt.methods" :key="method.method_id" :value="method.method_id" :label="method.label" />
        </el-select>
      </el-form-item>
      <el-form-item v-else :label="prompt.method?.label || '邮箱验证码'">
        <el-input
          v-model="code" :disabled="busy" :maxlength="32" :inputmode="prompt.numeric ? 'numeric' : 'text'"
          autocomplete="one-time-code" :placeholder="`输入 ${prompt.code_length} 位${prompt.numeric ? '数字验证码' : '认证码'}`"
          aria-label="验证码" class="mono"
        />
      </el-form-item>
      <div class="verification-actions">
        <el-button type="primary" native-type="submit" :loading="busy"
                   :disabled="!remaining || (choosingMethod ? !methodId : !validCode)">
          {{ choosingMethod ? '继续验证' : '提交验证码' }}
        </el-button>
        <el-button v-if="prompt.can_resend" :disabled="busy || !remaining || resendIn > 0" @click="submit('resend')">
          {{ resendIn > 0 ? `${resendIn} 秒后可重发` : '重新获取验证码' }}
        </el-button>
        <el-button :disabled="busy" @click="cancel">取消等待</el-button>
      </div>
    </el-form>
  </section>
</template>

<style scoped>
.verification-box { margin-top: 16px; padding: 16px; border: 1px solid var(--el-color-primary-light-5); border-radius: 8px; background: var(--el-color-primary-light-9); }
.verification-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.verification-email { margin-top: 8px; overflow-wrap: anywhere; }
.verification-form { margin-top: 14px; }
.verification-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.verification-actions :deep(.el-button + .el-button) { margin-left: 0; }
</style>

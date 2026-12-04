import { defineStore } from 'pinia'
import { reactive, watch } from 'vue'
import { readStoredJson, writeStored } from '../utils/storage.js'

const KEY = 'muse_register_form_v2'

const defaults = {
  proxy: '',
  otpTimeout: 120,
  lang: 'ja',
  impersonate: 'chrome142',
  // 单次注册选项
  emailMode: 'pool',
  otpMode: 'auto',
  manualTimeout: 300,
  redeemMode: 'pool',          // 'pool' | 'single' | 'none'
  inviteCode: '',
  autoPoolOwnCode: true,
  sendCaa: true,
  sendFalco: true,
  resolveIp: true,
  firstName: '',
  lastName: '',
  dateOfBirth: '',
  // 全自动批量选项（对齐 backend/protocol/musepy/runner.py）
  autoConcurrency: 3,
  autoMaxPerIp: 2,
  autoCoolDown: 1,
  autoTargetCount: 9,
  autoRedeemMode: 'pool',      // 'pool' | 'none'
  autoPoolOwnCodeBatch: true,
  autoSendCaa: true,
  autoSendFalco: true,
  autoResolveIp: true,
  autoStopOnReject: true,
}

export function proxyText(form) {
  return String(form?.proxy ?? '').trim()
}

export const useFormStore = defineStore('form', () => {
  const saved = readStoredJson(KEY, {}, value => value !== null && typeof value === 'object' && !Array.isArray(value))
  const form = reactive({ ...defaults, ...saved })

  watch(() => form.proxy, (v) => {
    if (v === undefined || v === null) form.proxy = ''
  })

  watch(form, (v) => {
    writeStored(KEY, JSON.stringify(v))
  }, { deep: true })

  return { form }
})

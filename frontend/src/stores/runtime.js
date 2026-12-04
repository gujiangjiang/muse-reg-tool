import { defineStore } from 'pinia'
import { ref } from 'vue'
import { createSSE } from '@/api/request'
import { getRunState } from '@/api/register'
import { useStatsStore } from './stats'

let _logId = 0
const MAX_LOGS = 2500
const SINGLE_RUN_KEY = 'muse_active_single_run'

function classify(line) {
  const l = (line || '').toLowerCase()
  if (l.includes('error') || l.includes('❌') || l.includes('失败') || l.includes('拒绝')) return 'err'
  if (l.includes('warning') || l.includes('warn') || l.includes('⚠️') || l.includes('waitlist')) return 'warn'
  if (l.includes('✅') || l.includes('成功') || l.includes('完成') || l.includes('活号') || l.includes('✨')) return 'ok'
  return ''
}

export const useRuntimeStore = defineStore('runtime', () => {
  const logs = ref([])
  const autoStatus = ref({
    state: 'stopped',
    registered_ok: 0,
    registered_waitlist: 0,
    registered_fail: 0,
    ip_switches: 0,
  })
  const banner = ref('')
  const lastRunResult = ref(null)
  const dataVersion = ref(0)
  const runningSingle = ref(false)
  const singleRunId = ref(null)
  const singleVerification = ref(null)

  const runStreams = new Map()
  let singlePollTimer = null
  let singlePollingEnabled = true
  let singleEventVersion = 0
  let autoEs = null
  let reconnectTimer = null
  let autoStreamEnabled = false

  function addLog(text, kind) {
    logs.value.push({ id: ++_logId, text, kind: kind ?? classify(text) })
    if (logs.value.length > MAX_LOGS) logs.value.splice(0, logs.value.length - MAX_LOGS)
  }
  function clearLogs() { logs.value = [] }
  function bumpData() { dataVersion.value++ }
  function dismissBanner() { banner.value = '' }

  function closeRunStream(runId, { finish = true } = {}) {
    const es = runStreams.get(runId)
    if (es) { try { es.close() } catch (_) {} }
    runStreams.delete(runId)
    if (finish && singleRunId.value === runId) {
      singleRunId.value = null
      runningSingle.value = false
      singleVerification.value = null
      if (singlePollTimer) clearTimeout(singlePollTimer)
      singlePollTimer = null
      try { sessionStorage.removeItem(SINGLE_RUN_KEY) } catch (_) {}
    }
  }

  async function refreshSingleState() {
    const runId = singleRunId.value
    if (!runId || !singlePollingEnabled) return
    const eventVersion = singleEventVersion
    try {
      const state = await getRunState(runId)
      if (singleRunId.value !== runId || !singlePollingEnabled) return
      if (eventVersion === singleEventVersion) singleVerification.value = state.verification
      if (state.status !== 'running') {
        if (state.result) lastRunResult.value = state.result
        closeRunStream(runId)
        useStatsStore().refresh()
        bumpData()
      } else if (!runStreams.has(runId)) {
        streamRun(runId)
      }
    } catch (e) {
      if (e.status === 404 && singleRunId.value === runId) {
        lastRunResult.value = { error: '任务不存在或服务已重启，请重新开始注册' }
        closeRunStream(runId)
      }
    }
  }

  function pollSingleState() {
    const runId = singleRunId.value
    singlePollTimer = setTimeout(async () => {
      singlePollTimer = null
      await refreshSingleState()
      if (singlePollingEnabled && singleRunId.value === runId && !singlePollTimer) pollSingleState()
    }, 2000)
  }

  function restoreSingleRun() {
    if (singleRunId.value) return
    let saved = null
    try { saved = sessionStorage.getItem(SINGLE_RUN_KEY) } catch (_) {}
    if (saved) streamRun(saved)
  }

  function streamRun(runId, { single = true } = {}) {
    if (runStreams.has(runId)) return
    if (single && singleRunId.value !== runId) {
      singlePollingEnabled = true
      singleEventVersion++
      if (singleRunId.value) closeRunStream(singleRunId.value)
      singleRunId.value = runId
      runningSingle.value = true
      singleVerification.value = null
      try { sessionStorage.setItem(SINGLE_RUN_KEY, runId) } catch (_) {}
      refreshSingleState()
      pollSingleState()
    }
    const es = createSSE(`/api/runs/${runId}/stream`, {
      log: (e) => {
        try {
          const d = JSON.parse(e.data)
          if (d.line) addLog(d.line)
        } catch (_) {}
      },
      status: (e) => {
        try {
          const d = JSON.parse(e.data)
          const isSingle = single && singleRunId.value === runId
          if (isSingle && ['verification_required', 'verification_cleared'].includes(d.kind)) {
            singleEventVersion++
            // 重连时队列可能仍有旧提示；以服务端当前快照恢复输入区。
            refreshSingleState()
          }
          if (d.kind === 'done') {
            if (isSingle) { singleEventVersion++; singleVerification.value = null }
            if (isSingle) lastRunResult.value = {
              email: d.email,
              status: d.status,
              stage: d.stage,
              account_id: d.account_id || '',
              own_code: d.own_code || '',
              used_invite_code: d.used_invite_code || '',
              session_token_len: d.session_token_len || 0,
              access_token_len: d.access_token_len || 0,
              ip: d.ip || '',
              last_error: d.last_error || '',
            }
            addLog(
              `✅ 注册完成: ${d.email} [状态=${d.status}]`
              + (d.own_code ? ` 自有邀请码=${d.own_code}` : '')
              + ` (hatch_sess=${d.session_token_len})`,
              'ok',
            )
          } else if (d.kind === 'error') {
            if (isSingle) { singleEventVersion++; singleVerification.value = null }
            if (isSingle) lastRunResult.value = {
              email: d.email,
              error: d.message,
              category: d.category,
              stage: d.stage,
              registered: d.registered,
              status: d.status,
            }
            addLog(
              (d.registered ? '⚠️ 已注册但受限: ' : '❌ 错误: ') + d.message,
              d.registered ? 'warn' : 'err',
            )
          } else if (d.kind === 'phase') {
            addLog(`[阶段 ${d.phase}] ${d.message || d.email}`, 'evt')
          }
        } catch (_) {}
      },
      end: () => {
        closeRunStream(runId)
        useStatsStore().refresh()
        bumpData()
      },
    }, () => {
      closeRunStream(runId, { finish: !single })
    })
    runStreams.set(runId, es)
  }

  function connectAutoStream() {
    autoStreamEnabled = true
    if (reconnectTimer) clearTimeout(reconnectTimer)
    reconnectTimer = null
    if (autoEs) { try { autoEs.close() } catch (_) {} }
    const es = createSSE('/api/auto/stream', {
      state: (e) => {
        try { autoStatus.value = JSON.parse(e.data) } catch (_) {}
      },
      run_started: (e) => {
        try {
          const d = JSON.parse(e.data)
          addLog(`[W${d.worker_id}] 启动注册 ${d.email} (代理=${d.proxy})`, 'evt')
          streamRun(d.run_id, { single: false })
        } catch (_) {}
      },
      run_finished: (e) => {
        try {
          const d = JSON.parse(e.data)
          let tag = '[失败]'
          let level = 'err'
          if (d.ok) { tag = '[成功]'; level = 'ok' }
          else if (d.category === 'region_waitlist') { tag = '[地区受限保留]'; level = 'warn' }
          addLog(`[W${d.worker_id}] ${tag} ${d.email}`, level)
          useStatsStore().refresh()
          bumpData()
        } catch (_) {}
      },
      circuit_break: (e) => {
        try {
          const d = JSON.parse(e.data)
          addLog(`[批量暂停] ${d.reason}`, 'warn')
          banner.value = d.reason
        } catch (_) {}
      },
    }, () => {
      if (autoEs !== es) return
      try { es.close() } catch (_) {}
      autoEs = null
      if (autoStreamEnabled) reconnectTimer = setTimeout(connectAutoStream, 2000)
    })
    autoEs = es
  }

  function disconnectStreams() {
    singlePollingEnabled = false
    autoStreamEnabled = false
    if (reconnectTimer) clearTimeout(reconnectTimer)
    reconnectTimer = null
    if (autoEs) { try { autoEs.close() } catch (_) {} }
    autoEs = null
    if (singlePollTimer) clearTimeout(singlePollTimer)
    singlePollTimer = null
    for (const runId of runStreams.keys()) closeRunStream(runId, { finish: false })
  }

  return {
    logs, autoStatus, banner, lastRunResult, dataVersion, runningSingle, singleRunId, singleVerification,
    addLog, clearLogs, bumpData, dismissBanner, streamRun, connectAutoStream, disconnectStreams,
    refreshSingleState, restoreSingleRun,
  }
})

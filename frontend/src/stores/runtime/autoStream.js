import { createSSE } from '@/api/request'

export function useAutoStream({ autoStatus, banner, addLog, streamRun, bumpData, refreshStats }) {
  let autoEs = null
  let reconnectTimer = null
  let enabled = false

  function connectAutoStream() {
    enabled = true
    if (reconnectTimer) clearTimeout(reconnectTimer)
    reconnectTimer = null
    if (autoEs) { try { autoEs.close() } catch (_) {} }
    const es = createSSE('/api/auto/stream', {
      state: (event) => {
        try { autoStatus.value = JSON.parse(event.data) } catch (_) {}
      },
      run_started: (event) => {
        try {
          const data = JSON.parse(event.data)
          addLog(`[W${data.worker_id}] 启动注册 ${data.email} (代理=${data.proxy})`, 'evt')
          streamRun(data.run_id, { single: false })
        } catch (_) {}
      },
      run_finished: (event) => {
        try {
          const data = JSON.parse(event.data)
          let tag = '[失败]'
          let level = 'err'
          if (data.ok) { tag = '[成功]'; level = 'ok' }
          else if (data.category === 'region_waitlist') { tag = '[地区受限保留]'; level = 'warn' }
          addLog(`[W${data.worker_id}] ${tag} ${data.email}`, level)
          refreshStats()
          bumpData()
        } catch (_) {}
      },
      circuit_break: (event) => {
        try {
          const data = JSON.parse(event.data)
          addLog(`[批量暂停] ${data.reason}`, 'warn')
          banner.value = data.reason
        } catch (_) {}
      },
    }, () => {
      if (autoEs !== es) return
      try { es.close() } catch (_) {}
      autoEs = null
      if (enabled) reconnectTimer = setTimeout(connectAutoStream, 2000)
    })
    autoEs = es
  }

  function disconnectAutoStream() {
    enabled = false
    if (reconnectTimer) clearTimeout(reconnectTimer)
    reconnectTimer = null
    if (autoEs) { try { autoEs.close() } catch (_) {} }
    autoEs = null
  }

  return { connectAutoStream, disconnectAutoStream }
}

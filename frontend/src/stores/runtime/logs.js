import { ref } from 'vue'

let logId = 0
const MAX_LOGS = 2500

function classify(line) {
  const text = (line || '').toLowerCase()
  if (text.includes('error') || text.includes('❌') || text.includes('失败') || text.includes('拒绝')) return 'err'
  if (text.includes('warning') || text.includes('warn') || text.includes('⚠️') || text.includes('waitlist')) return 'warn'
  if (text.includes('✅') || text.includes('成功') || text.includes('完成') || text.includes('活号') || text.includes('✨')) return 'ok'
  return ''
}

export function useRuntimeLogs() {
  const logs = ref([])
  function addLog(text, kind) {
    logs.value.push({ id: ++logId, text, kind: kind ?? classify(text) })
    if (logs.value.length > MAX_LOGS) logs.value.splice(0, logs.value.length - MAX_LOGS)
  }
  function clearLogs() { logs.value = [] }
  return { logs, addLog, clearLogs }
}

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

// 用可控的 SSE、HTTP 和计时器验收状态交互，避免依赖浏览器或真实服务。
const source = ['runtime/logs.js', 'runtime/autoStream.js', 'runtime.js'].map(path =>
  readFileSync(new URL(`../../frontend/src/stores/${path}`, import.meta.url), 'utf8')
    .replace(/^import .+\n/gm, '').replace(/^export /gm, ''),
).join('\n')

function harness(savedRun = null) {
  const streams = []
  const timers = new Map()
  const saved = new Map(savedRun ? [['muse_active_single_run', savedRun]] : [])
  let timerId = 0
  const ctx = {
    defineStore: (_name, setup) => setup,
    ref: value => ({ value }),
    createSSE: (path, handlers, onError) => {
      const stream = { path, handlers, onError, closed: false, close() { this.closed = true } }
      streams.push(stream)
      return stream
    },
    getRunState: async () => ({ status: 'running', verification: null }),
    useStatsStore: () => ({ refresh() {} }),
    setTimeout: callback => { const id = ++timerId; timers.set(id, callback); return id },
    clearTimeout: id => timers.delete(id),
    sessionStorage: { getItem: key => saved.get(key), setItem: (key, value) => saved.set(key, value), removeItem: key => saved.delete(key) },
  }
  vm.createContext(ctx)
  vm.runInContext(`${source}\nglobalThis.store = useRuntimeStore()`, ctx)
  return { store: ctx.store, streams, timers, saved, ctx }
}

function status(stream, payload) { stream.handlers.status({ data: JSON.stringify(payload) }) }
const settle = () => new Promise(resolve => setImmediate(resolve))

test('验证提示保留邮箱码和二次认证类型，结束后清理提示和持久化任务', async () => {
  const { store, streams, saved, timers, ctx } = harness()
  store.streamRun('single')
  await settle()
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'email_otp', request_id: 'email' } })
  status(streams[0], { kind: 'verification_required' })
  await settle()
  assert.equal(store.singleVerification.value.kind, 'email_otp')
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'two_factor_method', request_id: '2fa' } })
  status(streams[0], { kind: 'verification_required' })
  await settle()
  assert.equal(store.singleVerification.value.kind, 'two_factor_method')
  status(streams[0], { kind: 'done', email: 'test@example.test', status: 'activated' })
  assert.equal(store.singleVerification.value, null)
  streams[0].handlers.end()
  assert.equal(store.runningSingle.value, false)
  assert.equal(saved.size, 0)
  assert.equal(timers.size, 0)
})

test('并发批量事件不会覆盖单次任务结果或待输入验证码', async () => {
  const { store, streams, ctx } = harness()
  store.streamRun('single')
  store.streamRun('batch', { single: false })
  await settle()
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'email_otp', request_id: 'single-prompt' } })
  status(streams[0], { kind: 'verification_required' })
  await settle()
  for (const kind of ['verification_required', 'verification_cleared', 'done', 'error']) {
    status(streams[1], { kind, verification: { kind: 'two_factor' }, email: 'batch@example.test', message: 'batch error' })
  }
  assert.equal(store.lastRunResult.value, null)
  assert.equal(store.singleVerification.value.request_id, 'single-prompt')
  streams[1].handlers.end()
  assert.equal(store.runningSingle.value, true)
})

test('日志连接失败后保留人工验证，状态恢复后重连同一个任务', async () => {
  const { store, streams, ctx } = harness()
  store.streamRun('single')
  await settle()
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'email_otp', request_id: 'prompt' } })
  status(streams[0], { kind: 'verification_required' })
  await settle()
  streams[0].onError()
  assert.equal(store.runningSingle.value, true)
  assert.equal(store.singleRunId.value, 'single')
  assert.equal(store.singleVerification.value.request_id, 'prompt')
  await store.refreshSingleState()
  assert.equal(streams.length, 2)
  assert.equal(streams[1].path, '/api/runs/single/stream')
})

test('较早的状态查询不能覆盖较新的验证事件', async () => {
  const { store, streams, ctx } = harness()
  let respond
  ctx.getRunState = () => new Promise(resolve => { respond = resolve })
  store.streamRun('single')
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'two_factor', request_id: 'new' } })
  status(streams[0], { kind: 'verification_required' })
  await settle()
  respond({ status: 'running', verification: { kind: 'email_otp', request_id: 'old' } })
  await settle()
  assert.equal(store.singleVerification.value.request_id, 'new')
})

test('重连重放旧清除事件时保留服务端当前的二次认证提示', async () => {
  const { store, streams, ctx } = harness()
  ctx.getRunState = async () => ({ status: 'running', verification: { kind: 'two_factor', request_id: 'current' } })
  store.streamRun('single')
  await settle()
  status(streams[0], { kind: 'verification_cleared', request_id: 'old' })
  await settle()
  assert.equal(store.singleVerification.value.request_id, 'current')
})

test('刷新可恢复任务；组件卸载时停止连接和轮询并保留恢复标识', async () => {
  const { store, streams, timers, saved } = harness('restored')
  store.restoreSingleRun()
  await settle()
  assert.equal(store.singleRunId.value, 'restored')
  assert.equal(store.runningSingle.value, true)
  assert.equal(streams[0].path, '/api/runs/restored/stream')
  store.disconnectStreams()
  assert.equal(streams[0].closed, true)
  assert.equal(timers.size, 0)
  assert.equal(saved.get('muse_active_single_run'), 'restored')
})

test('组件卸载后返回的状态请求不会重建连接和轮询', async () => {
  const { store, streams, timers, ctx } = harness()
  let respond
  ctx.getRunState = () => new Promise(resolve => { respond = resolve })
  store.streamRun('single')
  store.disconnectStreams()
  respond({ status: 'running', verification: null })
  await settle()
  assert.equal(streams.length, 1)
  assert.equal(streams[0].closed, true)
  assert.equal(timers.size, 0)
})

test('批量连接重连仅由当前连接负责，卸载取消重连和任务连接', async () => {
  const { store, streams, timers } = harness()
  store.connectAutoStream()
  const old = streams[0]
  store.connectAutoStream()
  assert.equal(old.closed, true)
  old.onError()
  assert.equal(timers.size, 0)
  const current = streams[1]
  current.handlers.run_started({ data: JSON.stringify({ worker_id: 0, email: 'A', proxy: 'proxy', run_id: 'batch' }) })
  assert.equal(streams[2].path, '/api/runs/batch/stream')
  assert.equal(store.runningSingle.value, false)
  current.handlers.circuit_break({ data: JSON.stringify({ reason: 'offline pause' }) })
  assert.equal(store.banner.value, 'offline pause')
  current.onError()
  assert.equal(timers.size, 1)
  store.disconnectStreams()
  assert.equal(timers.size, 0)
  assert.equal(streams[2].closed, true)
})

test('日志按原顺序保留最近 2500 条，清空后编号继续递增', () => {
  const { store } = harness()
  for (let index = 0; index < 2502; index++) store.addLog(`line ${index}`)
  assert.equal(store.logs.value.length, 2500)
  assert.equal(store.logs.value[0].text, 'line 2')
  const lastId = store.logs.value.at(-1).id
  store.clearLogs()
  store.addLog('失败')
  assert.equal(store.logs.value[0].id, lastId + 1)
  assert.equal(store.logs.value[0].kind, 'err')
})

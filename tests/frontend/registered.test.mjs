import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'
import { usePaginatedList } from '../../frontend/src/composables/usePaginatedList.js'

const ref = value => ({ value })
const plain = value => JSON.parse(JSON.stringify(value))

function feature(path, name, overrides = {}) {
  const messages = [], calls = [], hooks = [], watchers = []
  const context = {
    ref, computed: getter => ({ get value() { return getter() } }),
    ElMessage: Object.fromEntries(['error', 'warning', 'info', 'success'].map(kind => [kind, text => messages.push([kind, text])])),
    proxyText: form => form.proxy, usePaginatedList,
    onActivated: callback => hooks.push(callback), watch: (source, callback) => watchers.push([source, callback]),
    saveBlob: (...args) => calls.push(['download', ...args]),
    b64ToBytes: value => Buffer.from(value, 'base64'),
    ...overrides,
  }
  const source = readFileSync(new URL(`../../frontend/src/${path}.js`, import.meta.url), 'utf8')
    .replace(/^import .+\n/gm, '').replace(/^export /gm, '')
  vm.createContext(context)
  vm.runInContext(`${source}\nglobalThis.create = ${name}`, context)
  return { create: context.create, messages, calls, hooks, watchers }
}

test('列表保持 20 条分页、筛选、激活刷新和删除取消边界', async () => {
  const requests = [], deletions = []
  const { create, hooks, watchers } = feature('features/registered/useRegisteredList', 'useRegisteredList', {
    listRegistered: async params => { requests.push(plain(params)); return { items: [{ email: 'A' }], total: 25 } },
    bulkDeleteRegistered: async payload => { deletions.push(plain(payload)); return { deleted: 1 } },
  })
  let allowed = false
  const state = create({ dataVersion: ref(0), confirm: async () => allowed, statsStore: { refresh() {} } })
  assert.equal(hooks.length, 1)
  assert.equal(watchers.length, 2)
  state.page.value = 2
  state.filter.value = 'live'
  await hooks[0]()
  assert.deepEqual(requests[0], { limit: 20, offset: 20, filter: 'live' })
  state.selected.value = [{ email: 'A' }]
  await state.deleteSelected()
  assert.equal(deletions.length, 0)
  allowed = true
  await state.deleteSelected()
  assert.deepEqual(deletions, [{ emails: ['A'] }])
  await state.deleteAll()
  assert.equal(state.page.value, 1)
  assert.deepEqual(deletions[1], { all: true })
})

test('测活按本页、未测、选中取范围并保留已有自有码', async () => {
  const requests = []
  const { create } = feature('features/registered/useLiveCheck', 'useLiveCheck', {
    checkLive: async payload => {
      requests.push(plain(payload))
      return { results: { A: { status: 'live', own_code: 'NEW' }, B: { status: 'forbidden' } }, pooled_new: 1 }
    },
  })
  const rows = ref([{ email: 'A', own_code: 'OLD' }, { email: 'B', live_check: { status: 'error' } }])
  const state = create({ rows, selected: ref([rows.value[1]]), form: ref({ proxy: 'proxy', autoPoolOwnCode: true }), statsStore: { refresh() {} } })
  assert.deepEqual(plain(state.collectEmails('all')), ['A', 'B'])
  assert.deepEqual(plain(state.collectEmails('unchecked')), ['A'])
  assert.deepEqual(plain(state.collectEmails('selected')), ['B'])
  await state.check('selected')
  assert.deepEqual(requests[0], { emails: ['B'], proxy: 'proxy', fetch_own_code: true, auto_pool_own_code: true })
  assert.equal(rows.value[0].own_code, 'OLD')
  assert.equal(rows.value[1].live_check.status, 'forbidden')
  assert.match(state.result.value, /1 活号.*1 无权限.*新回流邀请码 1 枚/)
  assert.equal(state.checking.value, false)
})

test('补兑保持来源默认值、单码校验、选中快照与非重置刷新', async () => {
  const requests = [], reloads = []
  const { create, messages } = feature('features/registered/useRedemption', 'useRedemption', {
    redeemRegistered: async payload => { requests.push(plain(payload)); return { redeemed: 1, failed: 0, harvested_codes: ['OWN'] } },
  })
  const invites = ref({ remaining_uses: 0 })
  const state = create({ form: ref({ proxy: 'proxy' }), invites, statsStore: { refresh() {} }, load: async reset => reloads.push(reset) })
  state.open(['A'])
  assert.equal(state.mode.value, 'single')
  await state.submit()
  assert.equal(requests.length, 0)
  assert.equal(messages[0][0], 'warning')
  state.code.value = ' CODE '
  await state.submit()
  assert.deepEqual(requests[0], { emails: ['A'], redeem_mode: 'single', invite_code: 'CODE', proxy: 'proxy', auto_pool_own_code: true })
  assert.deepEqual(reloads, [false])
  assert.equal(state.visible.value, false)
  invites.value.remaining_uses = 3
  state.open(['B'])
  assert.equal(state.mode.value, 'pool')
  assert.equal(state.code.value, ' CODE ')
})

test('六种文本导出保留预览、全部与选中范围，JSON 直接下载', async () => {
  const requests = []
  const { create, calls } = feature('features/registered/useExport', 'useExport', {
    exportRegistered: async payload => {
      requests.push(plain(payload))
      return payload.format === 'json_all'
        ? { mode: 'download', b64: 'W10=', filename: 'accounts.json', mime: 'application/json', count: 2, emails: ['A', 'B'] }
        : { text: 'exact\nbytes', count: 1, filename: 'accounts.txt', emails: ['A', '', null] }
    },
  })
  const selected = ref([])
  const state = create({ selected })
  for (const id of ['email_sess', 'hatch_sess', 'email_own_code', 'own_codes', 'full_line', 'full_relay']) {
    await state.run({ id, label: id })
    assert.deepEqual(requests.at(-1), { format: id, all: true })
    assert.equal(state.text.value, 'exact\nbytes')
    assert.equal(state.label.value, id)
    assert.equal(state.visible.value, true)
  }
  selected.value = [{ email: 'A' }, { email: 'B' }]
  state.visible.value = false
  await state.run({ id: 'json_all' })
  assert.deepEqual(requests.at(-1), { format: 'json_all', emails: ['A', 'B'] })
  assert.equal(state.visible.value, false)
  assert.equal(calls[0][1].toString(), '[]')
  assert.deepEqual(calls[0].slice(2), ['accounts.json', 'application/json'])
})

test('下载后取消不删除，确认时仅删除服务端返回的本次导出邮箱', async () => {
  const deletions = [], refresh = []
  const { create, calls } = feature('features/registered/useExport', 'useExport', {
    exportRegistered: async () => ({ text: 'export', filename: 'export.txt', emails: ['A', null, ''] }),
    bulkDeleteRegistered: async payload => { deletions.push(['registered', plain(payload)]); return { deleted: 1 } },
    bulkDeleteAccounts: async payload => { deletions.push(['pool', plain(payload)]); return { deleted: 1 } },
  })
  let allowed = false
  const selected = ref([{ email: 'B' }])
  const state = create({ selected, confirm: async () => allowed, statsStore: { refresh() {} },
    runtime: { bumpData: () => refresh.push('data') }, load: reset => refresh.push(reset) })
  await state.run({ id: 'own_codes' })
  selected.value = [{ email: 'C' }]
  await state.downloadAndDelete()
  assert.equal(calls.length, 1)
  assert.equal(deletions.length, 0)
  allowed = true
  await state.downloadAndDelete()
  assert.deepEqual(deletions, [['registered', { emails: ['A'] }], ['pool', { emails: ['A'] }]])
  assert.deepEqual(refresh, [true, 'data'])
  assert.deepEqual(plain(selected.value), [])
  assert.equal(state.deleting.value, false)
})

test('删除注册结果失败时保留导出预览，停止邮箱池删除并反馈错误', async () => {
  let poolCalls = 0
  const { create, messages } = feature('features/registered/useExport', 'useExport', {
    bulkDeleteRegistered: async () => { throw Error('offline failure') },
    bulkDeleteAccounts: async () => { poolCalls++ },
  })
  const state = create({ selected: ref([]), confirm: async () => true })
  state.emails.value = ['A']
  state.visible.value = true
  await state.downloadAndDelete()
  assert.equal(poolCalls, 0)
  assert.equal(state.visible.value, true)
  assert.equal(state.deleting.value, false)
  assert.deepEqual(messages.at(-1), ['error', '删除失败: offline failure'])
})

test('完整凭证按操作读取，复制支持空值提示与原错误前缀', async () => {
  const reads = [], copies = []
  const { create, messages } = feature('composables/useCredentials', 'useCredentials', {
    getRegistered: async email => { reads.push(email); return { data: { email, session_token: 'session' } } },
    copyText: async value => copies.push(value),
  })
  const state = create()
  assert.equal(reads.length, 0)
  await state.copyField('A', 'session_token')
  await state.copyEmailSession('B')
  await state.copyField('A', 'own_code')
  assert.deepEqual(copies, ['session', 'B----session'])
  assert.equal(state.data.value, null)
  assert.deepEqual(messages[0], ['warning', 'own_code 为空'])
  await state.view('A')
  assert.equal(state.visible.value, true)
  assert.equal(state.email.value, 'A')
  assert.equal(state.data.value.session_token, 'session')
})

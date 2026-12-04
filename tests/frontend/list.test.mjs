import assert from 'node:assert/strict'
import test from 'node:test'
import { usePaginatedList } from '../../frontend/src/composables/usePaginatedList.js'

test('列表保持分页重置、请求参数、加载标志和异常提示', async () => {
  const page = { value: 3 }, loading = { value: false }
  const received = [], errors = []
  const load = usePaginatedList({
    page, loading, params: () => ({ offset: (page.value - 1) * 30 }),
    request: async params => { received.push(params); return { items: ['A'] } },
    apply: value => received.push(value), onError: error => errors.push(error.message),
  })
  const pending = load(true)
  assert.equal(loading.value, true)
  await pending
  assert.equal(page.value, 1)
  assert.equal(loading.value, false)
  assert.deepEqual(received, [{ offset: 0 }, { items: ['A'] }])
  assert.deepEqual(errors, [])
})

test('旧响应和旧异常不能覆盖新筛选结果及加载状态', async () => {
  const pending = [], applied = [], errors = []
  const loading = { value: false }
  const load = usePaginatedList({
    page: { value: 1 }, loading, params: () => ({}),
    request: () => new Promise((resolve, reject) => pending.push({ resolve, reject })),
    apply: result => applied.push(result), onError: error => errors.push(error.message),
  })
  const old = load(), latest = load()
  pending[0].resolve('old')
  await old
  assert.equal(loading.value, true)
  pending[1].resolve('latest')
  await latest
  assert.deepEqual(applied, ['latest'])
  const staleError = load(), newest = load()
  pending[3].resolve('newest')
  await newest
  pending[2].reject(Error('old error'))
  await staleError
  assert.deepEqual(errors, [])
  assert.deepEqual(applied, ['latest', 'newest'])
  assert.equal(loading.value, false)
})

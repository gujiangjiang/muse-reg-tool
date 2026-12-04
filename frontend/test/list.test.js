import assert from 'node:assert/strict'
import test from 'node:test'
import { usePaginatedList } from '../src/composables/usePaginatedList.js'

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

import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import test from 'node:test'
import { pathToFileURL } from 'node:url'
import { readStored, readStoredJson, writeStored } from '../../frontend/src/utils/storage.js'
import { useProxyStore } from '../../frontend/src/stores/proxy.js'
import { useThemeStore } from '../../frontend/src/stores/theme.js'

// 从前端依赖解析同一个 Pinia ESM 实例，避免 CJS 与 ESM 各自持有 activePinia。
const requireFrontend = createRequire(new URL('../../frontend/package.json', import.meta.url))
const piniaUrl = pathToFileURL(requireFrontend.resolve('pinia/dist/pinia.mjs'))
const { createPinia, setActivePinia } = await import(piniaUrl.href)

test('保留存储值与格式，访问受限时安全回退', () => {
  const data = new Map()
  globalThis.localStorage = { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) }
  writeStored('pool', '[]')
  assert.deepEqual(readStoredJson('pool', [], Array.isArray), [])
  data.set('pool', '{}')
  assert.deepEqual(readStoredJson('pool', [], Array.isArray), [])
  data.set('pool', '{')
  assert.deepEqual(readStoredJson('pool', []), [])
  globalThis.localStorage = { getItem() { throw Error('denied') }, setItem() { throw Error('denied') } }
  assert.equal(readStored('theme', '0'), '0')
  assert.doesNotThrow(() => writeStored('theme', '1'))
  delete globalThis.localStorage
})

test('真实 store 拒绝错误代理形状并支持受限主题存储', () => {
  setActivePinia(createPinia())
  globalThis.localStorage = { getItem: () => '{}' }
  assert.equal(useProxyStore().text, '')
  globalThis.localStorage = { getItem() { throw Error('denied') }, setItem() { throw Error('denied') } }
  globalThis.document = { documentElement: { classList: { toggle() {} } } }
  assert.doesNotThrow(() => useThemeStore())
  delete globalThis.localStorage
  delete globalThis.document
})

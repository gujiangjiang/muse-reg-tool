import assert from 'node:assert/strict'
import test from 'node:test'
import { readStored, readStoredJson, writeStored } from '../src/utils/storage.js'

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

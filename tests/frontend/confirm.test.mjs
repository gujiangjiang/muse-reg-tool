import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const source = readFileSync(new URL('../../frontend/src/composables/useConfirm.js', import.meta.url), 'utf8')
  .replace(/^import .+\n/gm, '').replace('export function', 'function')

test('共用确认保持配置，仅将取消和关闭视为放弃操作', async () => {
  const calls = []
  const ctx = { ElMessageBox: { confirm: async (...args) => { calls.push(args) } } }
  vm.createContext(ctx)
  vm.runInContext(source, ctx)
  const confirm = ctx.useConfirm({ customClass: 'confirm-multiline' })
  assert.equal(await confirm('message', 'title'), true)
  assert.equal(calls[0][1], 'title')
  assert.equal(calls[0][2].customClass, 'confirm-multiline')
  assert.equal(calls[0][2].cancelButtonText, '取消')
  for (const reason of ['cancel', 'close']) {
    ctx.ElMessageBox.confirm = async () => { throw reason }
    assert.equal(await confirm('message'), false)
  }
  ctx.ElMessageBox.confirm = async () => { throw Error('dialog failed') }
  await assert.rejects(confirm('message'), /dialog failed/)
})

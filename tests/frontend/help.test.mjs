import assert from 'node:assert/strict'
import test from 'node:test'
import { filterHelpGuides } from '../../frontend/src/content/help.js'

test('帮助搜索忽略大小写，并匹配指南中的格式和操作说明', () => {
  const guides = filterHelpGuides('HOTMAIL refresh_token')
  assert.deepEqual(guides.map(guide => guide.id), ['outlook'])
  assert.ok(filterHelpGuides('覆盖保存').some(guide => guide.id === 'proxy'))
  assert.ok(filterHelpGuides('Internal Server Error').some(guide => guide.id === 'troubleshooting'))
})

test('分类与搜索可以组合，空白搜索展示该分类全部内容', () => {
  assert.deepEqual(filterHelpGuides('  ', 'mail').map(guide => guide.id), ['icloud', 'outlook'])
  assert.deepEqual(filterHelpGuides('SOCKS5', 'mail'), [])
  assert.deepEqual(filterHelpGuides('SOCKS5', 'proxy').map(guide => guide.id), ['proxy'])
  assert.deepEqual(filterHelpGuides('没有这个主题的关键词'), [])
})

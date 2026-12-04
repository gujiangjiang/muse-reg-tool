import assert from 'node:assert/strict'
import test from 'node:test'
import { requestErrorMessage } from '../../frontend/src/api/errors.js'

test('保留普通接口和邮箱导入错误', () => {
  assert.equal(requestErrorMessage({ detail: '邮箱不可用' }), '邮箱不可用')
  assert.equal(requestErrorMessage({ message: '导入失败', errors: [] }), '导入失败')
})

test('字段校验列表包含字段位置和可读原因', () => {
  assert.equal(requestErrorMessage({ detail: [
    { loc: ['body', 'concurrency'], msg: '必须大于等于 1' },
    { loc: ['body', 'emails', 0], msg: '邮箱格式错误' },
  ] }), 'concurrency: 必须大于等于 1；emails.0: 邮箱格式错误')
})

test('查询校验和模型级错误不会显示对象字符串', () => {
  assert.equal(requestErrorMessage({ detail: [
    { loc: ['query', 'offset'], msg: '不能为负数' },
    { loc: ['body'], msg: '指定模式需要邀请码' },
  ] }), 'offset: 不能为负数；指定模式需要邀请码')
})

test('空响应与未知错误形状使用网络错误回退', () => {
  for (const data of [undefined, null, {}, { detail: [] }, { detail: [{}] }, { detail: {} }]) {
    assert.equal(requestErrorMessage(data, 'Network Error'), 'Network Error')
  }
  assert.equal(requestErrorMessage(undefined), '请求失败')
})

/** 将 FastAPI 校验列表或普通错误转换为可直接展示的文本。 */
export function requestErrorMessage(data, fallback = '请求失败') {
  const detail = data?.detail ?? data?.message
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (typeof item === 'string') return item
      if (typeof item?.msg !== 'string') return ''
      const field = Array.isArray(item.loc)
        ? item.loc.filter((part) => !['body', 'query', 'path'].includes(part)).join('.')
        : ''
      return field ? `${field}: ${item.msg}` : item.msg
    }).filter(Boolean)
    if (messages.length) return messages.join('；')
  }
  return fallback || '请求失败'
}

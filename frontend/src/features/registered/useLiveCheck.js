import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { checkLive } from '@/api/registered'
import { proxyText } from '@/stores/form'

export function useLiveCheck({ rows, selected, form, statsStore }) {
  const checking = ref(false)
  const result = ref('')

  function collectEmails(mode) {
    if (mode === 'selected') return selected.value.map(row => row.email)
    if (mode === 'unchecked') return rows.value.filter(row => !row.live_check).map(row => row.email)
    return rows.value.map(row => row.email)
  }

  async function check(mode) {
    const emails = collectEmails(mode)
    if (!emails.length) { ElMessage.info('当前没有需要测活的账号'); return }
    checking.value = true
    result.value = `测活中... (${emails.length} 个)`
    try {
      const { results, pooled_new } = await checkLive({
        emails,
        proxy: proxyText(form.value),
        fetch_own_code: true,
        auto_pool_own_code: !!form.value.autoPoolOwnCode,
      })
      let live = 0, forbidden = 0, invalid = 0, err = 0
      for (const [email, info] of Object.entries(results)) {
        const row = rows.value.find(item => item.email === email)
        if (row) {
          row.live_check = info
          if (info.own_code && !row.own_code) row.own_code = info.own_code
        }
        if (info.status === 'live') live++
        else if (info.status === 'forbidden') forbidden++
        else if (info.status === 'token_invalid') invalid++
        else err++
      }
      const parts = [`完成: ${live} 活号(200), ${forbidden} 无权限(403), ${invalid} 失效(401)`]
      if (err) parts.push(`${err} 网络异常`)
      if (pooled_new) parts.push(`新回流邀请码 ${pooled_new} 枚`)
      result.value = parts.join(' · ')
      statsStore.refresh()
    } catch (error) {
      result.value = ''
      ElMessage.error('测活失败: ' + error.message)
    } finally { checking.value = false }
  }

  return { checking, result, collectEmails, check }
}

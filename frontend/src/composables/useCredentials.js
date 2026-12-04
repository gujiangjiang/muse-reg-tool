import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getRegistered } from '@/api/registered'
import { copyText } from '@/utils/clipboard'

export function useCredentials({ errorPrefix = '加载凭证失败: ' } = {}) {
  const visible = ref(false)
  const email = ref('')
  const data = ref(null)

  async function view(emailValue) {
    try {
      const result = await getRegistered(emailValue)
      data.value = result.data
      email.value = emailValue
      visible.value = true
    } catch (error) { ElMessage.error(errorPrefix + error.message) }
  }

  async function copyField(emailValue, field) {
    try {
      const result = await getRegistered(emailValue)
      const value = result.data[field] || ''
      if (!value) { ElMessage.warning(`${field} 为空`); return }
      await copyText(value)
    } catch (error) { ElMessage.error(errorPrefix + error.message) }
  }

  async function copyEmailSession(emailValue) {
    try {
      const result = await getRegistered(emailValue)
      if (!result.data.session_token) { ElMessage.warning('hatch_sess 为空'); return }
      await copyText(`${result.data.email}----${result.data.session_token}`)
    } catch (error) { ElMessage.error(errorPrefix + error.message) }
  }

  return { visible, email, data, view, copyField, copyEmailSession }
}

import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { redeemRegistered } from '@/api/registered'
import { proxyText } from '@/stores/form'

export function useRedemption({ form, invites, statsStore, load }) {
  const visible = ref(false)
  const saving = ref(false)
  const emails = ref([])
  const mode = ref('pool')
  const code = ref('')
  const autoPool = ref(true)

  function open(emailList) {
    if (!emailList.length) return
    emails.value = emailList
    mode.value = invites.value.remaining_uses > 0 ? 'pool' : 'single'
    visible.value = true
  }

  async function submit() {
    if (mode.value === 'single' && !code.value.trim()) {
      ElMessage.warning('请输入要兑换的邀请码')
      return
    }
    saving.value = true
    try {
      const result = await redeemRegistered({
        emails: emails.value,
        redeem_mode: mode.value,
        invite_code: code.value.trim(),
        proxy: proxyText(form.value),
        auto_pool_own_code: autoPool.value,
      })
      ElMessage.success(
        `兑换成功 ${result.redeemed} 个，失败 ${result.failed} 个` +
        (result.harvested_codes?.length ? `，产出新邀请码 ${result.harvested_codes.length} 枚` : ''),
      )
      visible.value = false
      statsStore.refresh()
      await load(false)
    } catch (error) { ElMessage.error('补兑失败: ' + error.message) }
    finally { saving.value = false }
  }

  return { visible, saving, emails, mode, code, autoPool, open, submit }
}

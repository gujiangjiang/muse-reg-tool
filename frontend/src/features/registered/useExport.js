import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { bulkDeleteAccounts } from '@/api/accounts'
import { bulkDeleteRegistered, exportRegistered, listExportFormats } from '@/api/registered'
import { b64ToBytes, saveBlob } from '@/utils/download'

export function useExport({ selected, confirm, statsStore, runtime, load }) {
  const formats = ref([])
  const exporting = ref(false)
  const visible = ref(false)
  const text = ref('')
  const count = ref(0)
  const filename = ref('')
  const label = ref('')
  const emails = ref([])
  const deleting = ref(false)
  const buttonText = computed(() => selected.value.length ? `导出选中 (${selected.value.length})` : '导出全部')

  async function loadFormats() {
    if (formats.value.length) return
    try {
      const result = await listExportFormats()
      formats.value = result.formats || []
    } catch (error) { ElMessage.error('加载导出格式失败: ' + error.message) }
  }

  async function run(format) {
    const selectedEmails = selected.value.map(row => row.email)
    const payload = selectedEmails.length
      ? { format: format.id, emails: selectedEmails }
      : { format: format.id, all: true }
    exporting.value = true
    try {
      const result = await exportRegistered(payload)
      emails.value = (result.emails || []).filter(Boolean)
      if (result.mode === 'download') {
        saveBlob(b64ToBytes(result.b64), result.filename, result.mime)
        ElMessage.success(`已下载 ${result.filename}（${result.count} 个账号）`)
        return
      }
      text.value = result.text || ''
      count.value = result.count || 0
      filename.value = result.filename || 'export.txt'
      label.value = result.label || format.label
      visible.value = true
    } catch (error) { ElMessage.error('导出失败: ' + error.message) }
    finally { exporting.value = false }
  }

  function download() { saveBlob(text.value, filename.value, 'text/plain;charset=utf-8') }

  async function downloadAndDelete() {
    download()
    const exportedEmails = emails.value
    if (!exportedEmails.length) return
    const confirmed = await confirm(
      `已下载 ${filename.value}。\n\n确定同时从「注册结果」与「邮箱列表」删除这 ${exportedEmails.length} 个账号吗？（不可恢复）`,
    )
    if (!confirmed) return
    deleting.value = true
    try {
      const result = await bulkDeleteRegistered({ emails: exportedEmails })
      let poolDeleted = 0
      try {
        const poolResult = await bulkDeleteAccounts({ emails: exportedEmails })
        poolDeleted = poolResult.deleted || 0
      } catch (_) {}
      ElMessage.success(`已删除：注册结果 ${result.deleted} 条 / 邮箱列表 ${poolDeleted} 条`)
      visible.value = false
      emails.value = []
      selected.value = []
      statsStore.refresh()
      load(true)
      runtime.bumpData()
    } catch (error) { ElMessage.error('删除失败: ' + error.message) }
    finally { deleting.value = false }
  }

  return { formats, exporting, visible, text, count, filename, label, emails, deleting,
    buttonText, loadFormats, run, download, downloadAndDelete }
}

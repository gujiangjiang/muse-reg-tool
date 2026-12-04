import { onActivated, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { listRegistered, deleteRegistered, bulkDeleteRegistered } from '@/api/registered'
import { usePaginatedList } from '@/composables/usePaginatedList'

export const REGISTERED_PAGE_SIZE = 20

export function useRegisteredList({ dataVersion, confirm, statsStore }) {
  const rows = ref([])
  const total = ref(0)
  const summary = ref({ total: 0, redeemed: 0, activated: 0, waitlist: 0, own_codes: 0 })
  const page = ref(1)
  const filter = ref('all')
  const selected = ref([])
  const loading = ref(false)
  const load = usePaginatedList({
    page, loading,
    request: listRegistered,
    params: () => ({ limit: REGISTERED_PAGE_SIZE, offset: (page.value - 1) * REGISTERED_PAGE_SIZE, filter: filter.value }),
    apply: result => {
      rows.value = result.items || []
      total.value = result.total || 0
      if (result.summary) summary.value = result.summary
    },
    onError: error => ElMessage.error(error.message),
  })

  async function deleteOne(email) {
    if (!(await confirm(`删除 ${email} 的注册结果？`))) return
    try { await deleteRegistered(email); ElMessage.success('已删除'); statsStore.refresh(); load() }
    catch (error) { ElMessage.error(error.message) }
  }

  async function deleteSelected() {
    const emails = selected.value.map(row => row.email)
    if (!emails.length) return
    if (!(await confirm(`确定删除选中的 ${emails.length} 条记录？(不可恢复)`))) return
    try {
      const result = await bulkDeleteRegistered({ emails })
      ElMessage.success(`已删除 ${result.deleted} 条`)
      statsStore.refresh()
      load()
    } catch (error) { ElMessage.error(error.message) }
  }

  async function deleteAll() {
    if (!(await confirm('确定清空注册结果表里的全部凭证？此操作不可恢复！'))) return
    try {
      const result = await bulkDeleteRegistered({ all: true })
      ElMessage.success(`已清空 ${result.deleted} 条`)
      statsStore.refresh()
      load(true)
    } catch (error) { ElMessage.error(error.message) }
  }

  watch(page, () => load())
  watch(dataVersion, () => load())
  onActivated(() => load())
  return { rows, total, summary, page, filter, selected, loading, load, deleteOne, deleteSelected, deleteAll }
}

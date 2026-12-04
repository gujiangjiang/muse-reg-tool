/** Shared request lifecycle; each page owns its filters, rows and selection. */
export function usePaginatedList({ page, loading, request, params, apply, onError }) {
  let sequence = 0
  return async function load(resetPage = false) {
    const current = ++sequence
    if (resetPage) page.value = 1
    loading.value = true
    try {
      const result = await request(params())
      if (current === sequence) apply(result)
    } catch (error) {
      if (current === sequence) onError(error)
    } finally {
      if (current === sequence) loading.value = false
    }
  }
}

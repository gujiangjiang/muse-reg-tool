/** Shared request lifecycle; each page owns its filters, rows and selection. */
export function usePaginatedList({ page, loading, request, params, apply, onError }) {
  return async function load(resetPage = false) {
    if (resetPage) page.value = 1
    loading.value = true
    try { apply(await request(params())) }
    catch (error) { onError(error) }
    finally { loading.value = false }
  }
}

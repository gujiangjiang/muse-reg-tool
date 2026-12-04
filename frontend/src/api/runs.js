import http from './request'

export const startRegister = (payload) => http.post('/api/register', payload)
export const getRunState = (runId) => http.get(`/api/runs/${encodeURIComponent(runId)}/state`)
export const submitVerification = (runId, payload) =>
  http.post(`/api/runs/${encodeURIComponent(runId)}/verification`, payload)
export const cancelVerification = (runId) =>
  http.post(`/api/runs/${encodeURIComponent(runId)}/cancel-verification`)
export const listRuns = (limit = 50) => http.get('/api/runs', { params: { limit } })

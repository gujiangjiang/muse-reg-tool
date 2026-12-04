import http from './request'

export const listRegistered = (params) => http.get('/api/registered', { params })
export const getRegistered = (email) => http.get(`/api/registered/${encodeURIComponent(email)}`)
export const deleteRegistered = (email) => http.delete(`/api/registered/${encodeURIComponent(email)}`)
export const bulkDeleteRegistered = (payload) => http.post('/api/registered/bulk_delete', payload)
export const listExportFormats = () => http.get('/api/registered/export/formats')
export const exportRegistered = (payload) => http.post('/api/registered/export', payload)
export const checkLive = (payload) => http.post('/api/registered/check_live', payload)
export const redeemRegistered = (payload) => http.post('/api/registered/redeem', payload)

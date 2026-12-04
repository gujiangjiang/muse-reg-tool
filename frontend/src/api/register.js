// 兼容原入口；新调用者按任务、注册结果和批量调度领域导入。
export { startRegister, getRunState, submitVerification, cancelVerification, listRuns } from './runs'
export {
  listRegistered, getRegistered, deleteRegistered, bulkDeleteRegistered,
  listExportFormats, exportRegistered, checkLive, redeemRegistered,
} from './registered'
export { autoStart, autoPause, autoResume, autoStop, autoStatus } from './auto'
export { bulkDeleteAccounts } from './accounts'

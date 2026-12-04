import { ElMessageBox } from 'element-plus'

export function useConfirm(options = {}) {
  return async (message, title = '确认') => {
    try {
      await ElMessageBox.confirm(message, title, {
        type: 'warning', confirmButtonText: '确定', cancelButtonText: '取消', ...options,
      })
      return true
    } catch (reason) {
      if (reason === 'cancel' || reason === 'close') return false
      throw reason
    }
  }
}

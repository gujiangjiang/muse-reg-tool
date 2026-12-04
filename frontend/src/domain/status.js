const AUTO_STATE = {
  stopped: { text: '未运行', type: 'info' },
  running: { text: '运行中', type: 'success' },
  paused: { text: '已暂停', type: 'warning' },
}

export const autoStateLabel = state => AUTO_STATE[state]?.text || state
export const autoStateType = state => AUTO_STATE[state]?.type || 'info'

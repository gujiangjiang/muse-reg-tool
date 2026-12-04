import { createApp } from 'vue'
import { createPinia } from 'pinia'

// 保留全量 CSS（保证 ElMessage/ElMessageBox 等程序式组件样式），JS 由 unplugin 按需 tree-shake
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import './styles/theme.css'
import 'nprogress/nprogress.css'

import App from './App.vue'
import router from './router'
import { icons } from './icons/registry'

const app = createApp(App)
for (const [name, component] of Object.entries(icons)) app.component(name, component)

app.use(createPinia())
app.use(router)
app.mount('#app')

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/service-worker.js').catch((error) => {
      console.warn('PWA service worker registration failed:', error)
    })
  })
}

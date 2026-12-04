import { fileURLToPath, URL } from 'node:url'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

function pwaBuildPlugin() {
  return {
    name: 'muse-reg-pwa',
    apply: 'build',
    generateBundle(_options, bundle) {
      const precache = [...new Set([
        '/',
        ...Object.keys(bundle)
          .filter((fileName) => !fileName.endsWith('.map'))
          .map((fileName) => `/static/${fileName}`),
        '/static/manifest.webmanifest',
        '/static/icons/muse-reg.svg',
      ])]
      const cacheVersion = createHash('sha256').update(JSON.stringify(precache)).digest('hex').slice(0, 10)
      const cacheName = `muse-reg-shell-${cacheVersion}`
      const serviceWorker = readFileSync(new URL('./pwa/service-worker.js', import.meta.url), 'utf8')
        .replace('__CACHE_NAME__', cacheName)
        .replace('__PRECACHE_URLS__', JSON.stringify(precache))
      this.emitFile({ type: 'asset', fileName: 'service-worker.js', source: serviceWorker })
    },
  }
}

export default defineConfig({
  plugins: [
    vue(),
    AutoImport({ resolvers: [ElementPlusResolver({ importStyle: false })] }),
    Components({ resolvers: [ElementPlusResolver({ importStyle: false })] }),
    pwaBuildPlugin(),
  ],
  base: '/static/',
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
  server: {
    port: 5667,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8766',
        changeOrigin: true,
      },
    },
  },
})

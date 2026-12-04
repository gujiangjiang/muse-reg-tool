const CACHE_NAME = 'muse-reg-shell-951d47540a'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-RzFJiMaa.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-CdT2fQzv.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DZ1d6lto.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-DjlmwsV1.js","/static/assets/Dashboard-FcCdJOgN.js","/static/assets/Import-D_3-cAE_.js","/static/assets/InvitePool-CQfuK18Z.js","/static/assets/Register-r8gqWQBq.js","/static/assets/AutoLoop-D-NjILZV.js","/static/assets/status-B_8fZeDU.js","/static/assets/LogPanel-CrTbdJJY.js","/static/assets/index-BNiFLdPC.js","/static/assets/ProxyPool-D-cSngbn.js","/static/assets/index-Bp_2u6h3.js","/static/assets/Pool-DLrS1vjn.js","/static/assets/Registered-DXnkwirt.js","/static/assets/index-BMmGq6qV.js","/static/assets/ProxySelect-ZSdDqz3z.js","/static/assets/form-COEabNvT.js","/static/assets/proxy-D77A2ZDO.js","/static/assets/usePaginatedList-Dde1r4gr.js","/static/assets/index-D2i3Ug0l.js","/static/assets/useConfirm-DCUYvJIS.js","/static/assets/validator-BwZC9Ygx.js","/static/assets/Runs-D2XFK_q6.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-BFYJUBdp.js","/static/assets/StatusDot-BUt4LMVE.js","/static/assets/index-BOp9nlbT.js","/static/assets/index-TzUONZa0.js","/static/assets/MailConfig-CgLVAi0D.js","/static/assets/settings-B-EGIFzw.js","/static/assets/index-BTNJ62IW.js","/static/assets/index-BEvTuRBf.js","/static/assets/directive-BtAXHvNb.js","/static/assets/omit-DRRgiMrx.js","/static/assets/_baseClone-Dx8R4yK9.js","/static/assets/index-C9iNdn6s.js","/static/assets/Help-VWO51MAq.js","/static/assets/clipboard-CL2DRWjj.js","/static/assets/index-DBWnVJzC.js","/static/assets/index-3NmmOvYo.js","/static/assets/index-dvcyQoFK.js","/static/assets/About-8TsU8Xox.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((key) => key.startsWith('muse-reg-shell-') && key !== CACHE_NAME)
          .map((key) => caches.delete(key)),
      ))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)

  if (
    request.method !== 'GET'
    || url.origin !== self.location.origin
    || url.pathname === '/api'
    || url.pathname.startsWith('/api/')
  ) return

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => response.status === 404 ? caches.match('/') : response)
        .catch(async () => (await caches.match('/')) || Response.error()),
    )
    return
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(request).then((cached) => cached || fetch(request).then((response) => {
        if (response.ok) {
          caches.open(CACHE_NAME).then((cache) => cache.put(request, response.clone()))
        }
        return response
      })),
    )
  }
})

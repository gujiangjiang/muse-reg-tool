const CACHE_NAME = 'muse-reg-shell-2804ee0e9a'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DI57lmVo.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-kQEan10t.js","/static/assets/Dashboard-DX5VvR-z.js","/static/assets/Import-uv7NqhgI.js","/static/assets/InvitePool-DIvBJ32T.js","/static/assets/Register-D-VJsTTt.js","/static/assets/AutoLoop-uhHM7wVv.js","/static/assets/index-CC5kHKe8.js","/static/assets/LogPanel-AH_01PBy.js","/static/assets/index-D2kDyw46.js","/static/assets/ProxyPool-DK4eaWwX.js","/static/assets/index-A4ayqhIN.js","/static/assets/Pool-DulfpLat.js","/static/assets/Registered-ko1DT0jW.js","/static/assets/index-qy3J6gjx.js","/static/assets/form-DuTz0FsD.js","/static/assets/proxy-CBUPuiv5.js","/static/assets/usePaginatedList-xvqQnGbU.js","/static/assets/index-DnbY7Pau.js","/static/assets/index-Cl2VCoV2.js","/static/assets/validator-BZzY9xQk.js","/static/assets/Runs-mere7KcL.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-DdBOnCiV.js","/static/assets/StatusDot-PeuQPUV5.js","/static/assets/index-DLkDKbsp.js","/static/assets/index-Co85QlTV.js","/static/assets/MailConfig-DFQ88mJA.js","/static/assets/settings-53oTR0VI.js","/static/assets/index-DeyTuYJm.js","/static/assets/index-zDfw7W3J.js","/static/assets/directive-CPOjBxA9.js","/static/assets/omit-Dr1qsK9w.js","/static/assets/_baseClone-CtxHcpoz.js","/static/assets/index-CMC_s9wr.js","/static/assets/Help-DwAojlxK.js","/static/assets/clipboard-B9Nb2Z8N.js","/static/assets/index-X8fu9MnY.js","/static/assets/index-_8pXATi4.js","/static/assets/index-H2QX8Gpy.js","/static/assets/About-Zx5guPOE.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

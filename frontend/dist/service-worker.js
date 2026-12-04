const CACHE_NAME = 'muse-reg-shell-0bd6256360'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DI57lmVo.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-BgJcUhOX.js","/static/assets/Dashboard-D-5ViQuj.js","/static/assets/Import-CjzJRERM.js","/static/assets/InvitePool-Cn-AnXFF.js","/static/assets/Register-B5fStE64.js","/static/assets/AutoLoop-BSri_2Oa.js","/static/assets/index-CUG0RQ7K.js","/static/assets/LogPanel-gBmoDTC2.js","/static/assets/index-ButuCA2f.js","/static/assets/ProxyPool-CFKd1Xst.js","/static/assets/index-sx8HJDxE.js","/static/assets/Pool-CSis5nfv.js","/static/assets/Registered-D5mOi_0t.js","/static/assets/index-D442esn-.js","/static/assets/form-BukdDoaf.js","/static/assets/proxy-wXvHq_9g.js","/static/assets/usePaginatedList-B0TxeTvS.js","/static/assets/index-BQvFEoko.js","/static/assets/index-CF3XAej9.js","/static/assets/validator-DTmiZ6MO.js","/static/assets/Runs-5XxEeeyO.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-CiN47q1z.js","/static/assets/StatusDot-__pvqQPR.js","/static/assets/index-RSLziv9O.js","/static/assets/index-DGWWXJLS.js","/static/assets/MailConfig-B7ZslAvq.js","/static/assets/settings-CXqIL-0M.js","/static/assets/index-Bokf49w0.js","/static/assets/index-jBEe0TV0.js","/static/assets/directive-B4MQguf9.js","/static/assets/omit-g7q8o1Ni.js","/static/assets/_baseClone-DZXj9VRa.js","/static/assets/index-DadOQzV-.js","/static/assets/Help-D-x0OhAt.js","/static/assets/clipboard-BiyHsLfQ.js","/static/assets/index-Dknt0L5i.js","/static/assets/index-DotAHZWO.js","/static/assets/index-C4kRmYDN.js","/static/assets/About-BZjtRvep.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

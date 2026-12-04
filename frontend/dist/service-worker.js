const CACHE_NAME = 'muse-reg-shell-d73c0022d8'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-8yOXqpFG.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-DtWTTCWA.js","/static/assets/Dashboard-DQDnmK3t.js","/static/assets/Import-DZwk5Rcl.js","/static/assets/InvitePool-BPChkVYQ.js","/static/assets/Register-CF_MLIZY.js","/static/assets/AutoLoop-CWhIr8LC.js","/static/assets/index-B6wXjfJN.js","/static/assets/LogPanel-CKOVlJQY.js","/static/assets/index-Bp2cmSQu.js","/static/assets/ProxyPool-C-tWDZEy.js","/static/assets/index-Car8LEIz.js","/static/assets/Pool-B6j8cOnG.js","/static/assets/Registered-D_sVAcqd.js","/static/assets/index-CQElRdq5.js","/static/assets/form-DbHohRc0.js","/static/assets/proxy-CE6uJJbS.js","/static/assets/index-D-5K7FbM.js","/static/assets/index-BS7nIMTw.js","/static/assets/index-Dz5O1BFE.js","/static/assets/validator-B8HPeBey.js","/static/assets/Runs-OLQPUG9w.js","/static/assets/index-Pve4-uOr.js","/static/assets/StatusDot-C4CW0oKw.js","/static/assets/index-O_ARC0ie.js","/static/assets/index-qIA3VaiE.js","/static/assets/MailConfig-CJVgqkJA.js","/static/assets/settings-Cu53FmkN.js","/static/assets/index-CfpBLG-P.js","/static/assets/index-CtYlIFDu.js","/static/assets/directive-WA1ShBgg.js","/static/assets/omit-DSGB4ARr.js","/static/assets/_baseClone-CRw5YXzn.js","/static/assets/index-WOpkpfd9.js","/static/assets/Help-B3suGCt_.js","/static/assets/index-uRvKdovI.js","/static/assets/index-Cni72QFr.js","/static/assets/About-Cbs1DoMy.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

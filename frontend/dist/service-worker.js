const CACHE_NAME = 'muse-reg-shell-c136b95191'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-CRNWIx4p.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-Bjb1rml5.js","/static/assets/Dashboard-CBDM_eP0.js","/static/assets/Import-DmBg4ykc.js","/static/assets/InvitePool-CXZ4w4Fq.js","/static/assets/Register-9dQnHnnr.js","/static/assets/AutoLoop-IpRnQ5ah.js","/static/assets/index-DKZlqtzD.js","/static/assets/LogPanel-CS3d98qR.js","/static/assets/index-B6xedLlT.js","/static/assets/ProxyPool-DUekNQY4.js","/static/assets/index-Dv6t5XID.js","/static/assets/Pool-BhJv-DYE.js","/static/assets/Registered-C4r6yBs1.js","/static/assets/index-B2iinE7Z.js","/static/assets/form-BZA3xy59.js","/static/assets/proxy-DCHjpwjL.js","/static/assets/usePaginatedList-C3TtSZUJ.js","/static/assets/index-B_gCBRW1.js","/static/assets/useConfirm-qJJD2748.js","/static/assets/validator-Dk4gm3e7.js","/static/assets/Runs-D8ZK-yOK.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-Ci6sE6AB.js","/static/assets/StatusDot-CzPQYTMA.js","/static/assets/index-Vhw3N31j.js","/static/assets/index-DxLEF1qe.js","/static/assets/MailConfig-ZsFKXZc5.js","/static/assets/settings-DxnKkcwf.js","/static/assets/index-CHmZ6J3b.js","/static/assets/index-DhDQu2kt.js","/static/assets/directive-CvhxzuiP.js","/static/assets/omit-B_-xcR-x.js","/static/assets/_baseClone-B2g5yyxt.js","/static/assets/index-Cu1vcP7Y.js","/static/assets/Help-7GgGJtDO.js","/static/assets/clipboard-BVr3-J9k.js","/static/assets/index-DUaejkRt.js","/static/assets/index-CoAHsGtb.js","/static/assets/index-CmZ76N1q.js","/static/assets/About-B241TK0m.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

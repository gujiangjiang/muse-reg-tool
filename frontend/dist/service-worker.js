const CACHE_NAME = 'muse-reg-shell-fa65f1bd04'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-RzFJiMaa.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-CdT2fQzv.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DZ1d6lto.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-C68oCjLP.js","/static/assets/Dashboard-B6mX9pnY.js","/static/assets/Import-CdPb137S.js","/static/assets/InvitePool-8Gn03_Lp.js","/static/assets/Register-DclF18lQ.js","/static/assets/AutoLoop-PAiZE5cf.js","/static/assets/status-CwBztqR1.js","/static/assets/LogPanel-DAmuwt_M.js","/static/assets/index-dBBoGGbE.js","/static/assets/ProxyPool-ypdGWwFN.js","/static/assets/index-BVIAJ6SZ.js","/static/assets/Pool-Cg4u9Zs2.js","/static/assets/Registered-KcefP1D7.js","/static/assets/index-Cu0DWi5c.js","/static/assets/ProxySelect-CiBLH5L7.js","/static/assets/form-DGJROiCZ.js","/static/assets/proxy-DIg5YFpT.js","/static/assets/usePaginatedList-DPv9eOu-.js","/static/assets/index-BRoh82da.js","/static/assets/useConfirm-C2KNlGsc.js","/static/assets/validator-CMWUaBqj.js","/static/assets/Runs-Dph3RJxV.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-CgHdvYGA.js","/static/assets/StatusDot-DPPr5Ze2.js","/static/assets/index-CdKtQlNr.js","/static/assets/index-DM_yAqdz.js","/static/assets/MailConfig-ChtahhVs.js","/static/assets/settings-AkYDZoKC.js","/static/assets/index-e-Iyyk5q.js","/static/assets/index-CmW0UArs.js","/static/assets/directive-DqJ8aNnR.js","/static/assets/omit-yhkBltCj.js","/static/assets/_baseClone-BnRmYV5v.js","/static/assets/index-BXPQE39o.js","/static/assets/Help-fZrR2lMo.js","/static/assets/clipboard-CZeqoj0r.js","/static/assets/index-aFwX0wpi.js","/static/assets/index-BUctkbYl.js","/static/assets/index-mH_uBYPn.js","/static/assets/About-C7w1HlDj.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

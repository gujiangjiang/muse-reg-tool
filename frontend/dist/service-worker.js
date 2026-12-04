const CACHE_NAME = 'muse-reg-shell-7df3614836'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-C-Zmg2FT.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DZ1d6lto.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-BlkL-7wp.js","/static/assets/Dashboard-DXpEupOl.js","/static/assets/Import-CzisBTu8.js","/static/assets/InvitePool-M5ZfvK8g.js","/static/assets/Register-CXyJksYn.js","/static/assets/AutoLoop-BtAiup0j.js","/static/assets/index-CyiYJ2Jv.js","/static/assets/LogPanel-8SBZE3KL.js","/static/assets/index-iDejAfE6.js","/static/assets/ProxyPool-DTZjmAIP.js","/static/assets/index-C0Z60W9_.js","/static/assets/Pool-HwmoGc4Z.js","/static/assets/Registered-kFgYdvrs.js","/static/assets/index-CuKG9D2j.js","/static/assets/ProxySelect-BbeI2jYG.js","/static/assets/form-BgA_UPY7.js","/static/assets/proxy-oDy_i_ZA.js","/static/assets/usePaginatedList-16JiLYAM.js","/static/assets/index-DzDFvyhD.js","/static/assets/useConfirm-BbFDv21L.js","/static/assets/validator-BDzNFTcM.js","/static/assets/Runs-ClmpX9-1.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-OpGRnTmo.js","/static/assets/StatusDot-CvhTY1pl.js","/static/assets/index-B3DiRmpU.js","/static/assets/index-CyGzNW7h.js","/static/assets/MailConfig-PXC9_u43.js","/static/assets/settings-AOpwvNBQ.js","/static/assets/index-Y-QFPS6u.js","/static/assets/index-98o6Gcr5.js","/static/assets/directive-D2L1o6dq.js","/static/assets/omit-BCGBGV-Y.js","/static/assets/_baseClone-BWNncYTe.js","/static/assets/index-Cmdb6NIe.js","/static/assets/Help-JtVumFqC.js","/static/assets/clipboard-CoEasJjF.js","/static/assets/index-D5eufVEW.js","/static/assets/index-DlvWf9fW.js","/static/assets/index-oadj7DKY.js","/static/assets/About-2P4fB-eM.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

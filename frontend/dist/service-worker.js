const CACHE_NAME = 'muse-reg-shell-e9e1a91519'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-CEmUNCVx.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-BvyK96OQ.js","/static/assets/Dashboard-XaCeyVlN.js","/static/assets/Import-BBsk2unR.js","/static/assets/InvitePool-Bh4jP4Ky.js","/static/assets/Register-QfJHl5S7.js","/static/assets/AutoLoop-CgPdPuWR.js","/static/assets/index-C4nk6hZb.js","/static/assets/LogPanel-TubqJ2L_.js","/static/assets/index-BFutJ8N4.js","/static/assets/ProxyPool-DwyxHlJs.js","/static/assets/index-BdNuiJ0j.js","/static/assets/Pool-kyiR8sZb.js","/static/assets/Registered-ChpSHWmg.js","/static/assets/index-BRXtZbXk.js","/static/assets/form-BNKRTqbL.js","/static/assets/proxy-CVvRRxQN.js","/static/assets/index-CM3bq6hN.js","/static/assets/index-C6Rsg02V.js","/static/assets/index-Bx3Xm5fw.js","/static/assets/validator-kaxOMWde.js","/static/assets/Runs-BRV0RXE2.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-CrKbxaQz.js","/static/assets/StatusDot-C5-RiqLz.js","/static/assets/index-DDYW37qx.js","/static/assets/index-t_l_6srD.js","/static/assets/MailConfig-C8DBSFqx.js","/static/assets/settings-CmEQ-J4i.js","/static/assets/index-CYrvaLEj.js","/static/assets/index-DoUlSq5v.js","/static/assets/directive-YaotIKQF.js","/static/assets/omit-DhWCHnY8.js","/static/assets/_baseClone-BLuSvtPY.js","/static/assets/index-DV2Jnhcz.js","/static/assets/Help-CLlfEMUg.js","/static/assets/clipboard-CvSOzekK.js","/static/assets/index-BngHPm--.js","/static/assets/index-DSN5TFUQ.js","/static/assets/index-C2VAGlXJ.js","/static/assets/About-CZgfcnY2.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

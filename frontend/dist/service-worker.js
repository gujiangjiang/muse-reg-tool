const CACHE_NAME = 'muse-reg-shell-67e4eb3cc7'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-8yOXqpFG.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-CieWAiyw.js","/static/assets/Dashboard-vsslWfY5.js","/static/assets/Import-CCyZM3bZ.js","/static/assets/InvitePool-BtCWZgMc.js","/static/assets/Register-uxRbODq2.js","/static/assets/AutoLoop-DGl40Ma7.js","/static/assets/index-BAxZ7YI8.js","/static/assets/LogPanel-CxlTsNV0.js","/static/assets/index-CH5ee5R7.js","/static/assets/ProxyPool-vzhlX0-u.js","/static/assets/index-BBjwNL82.js","/static/assets/Pool-CvgQcAlh.js","/static/assets/Registered-D4RYkl8j.js","/static/assets/index-DM4yEWBQ.js","/static/assets/form-BzB-qup8.js","/static/assets/proxy-DtsQMers.js","/static/assets/index-Cij9nsf9.js","/static/assets/index-gqUSk4dD.js","/static/assets/index-CE6MkVOL.js","/static/assets/validator-Dv16v18w.js","/static/assets/Runs-CdpI2a10.js","/static/assets/index-DsHb_VE1.js","/static/assets/StatusDot-C3UfJ7Js.js","/static/assets/index-CidyJwfh.js","/static/assets/index-D6sLC0JR.js","/static/assets/MailConfig-CcPsXNP7.js","/static/assets/settings-Cu5-O92d.js","/static/assets/index-DFoGvh1c.js","/static/assets/index-B3bMzl4e.js","/static/assets/directive-DbFnso0h.js","/static/assets/omit-BtJs5o_K.js","/static/assets/_baseClone-AHHsplz-.js","/static/assets/index-B3VB4-ew.js","/static/assets/Help-CZLGyrMl.js","/static/assets/index-ztDqkjRA.js","/static/assets/index-DGUmcb5Y.js","/static/assets/About-OiCy73dA.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

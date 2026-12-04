const CACHE_NAME = 'muse-reg-shell-c36fbae862'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-BTVcodr8.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-BNUISgVy.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DI57lmVo.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-86rVGhtn.js","/static/assets/Dashboard-BuPcxMsl.js","/static/assets/Import-D3GMw_Wo.js","/static/assets/InvitePool-CjN8i0qp.js","/static/assets/Register-C65CLoTM.js","/static/assets/AutoLoop-DUyibMS-.js","/static/assets/index-DM9ZbZvD.js","/static/assets/LogPanel-CmwofdrH.js","/static/assets/index-C7v57J5Z.js","/static/assets/ProxyPool-TbFwLQSD.js","/static/assets/index-BBCuGW9A.js","/static/assets/Pool-Cu9mF_I1.js","/static/assets/Registered-CNrDV9zO.js","/static/assets/index-BSuixWoB.js","/static/assets/form-BsRIyvzV.js","/static/assets/proxy-B6so-XHT.js","/static/assets/usePaginatedList-DdS6mMw8.js","/static/assets/index-7ebal_ZO.js","/static/assets/index-B2nqEmVo.js","/static/assets/validator-nAhJTqJx.js","/static/assets/Runs-4wwu7HNu.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-Ct1MQXOa.js","/static/assets/StatusDot-dzN9WXRY.js","/static/assets/index-Cs6sJglV.js","/static/assets/index-C9e_VUmx.js","/static/assets/MailConfig-Ciqn6q2J.js","/static/assets/settings-CCFdCvdo.js","/static/assets/index-mhngERlq.js","/static/assets/index-CRWNMJvV.js","/static/assets/directive-BYX87YEP.js","/static/assets/omit-u5Lg2F6y.js","/static/assets/_baseClone-I8jYb9Ot.js","/static/assets/index-fwBDDeF2.js","/static/assets/Help--RZlop3K.js","/static/assets/clipboard-Dlr7t1v0.js","/static/assets/index-Cu2RN_xH.js","/static/assets/index-D94aqhRZ.js","/static/assets/index--f19SJOZ.js","/static/assets/About-DgSDIZ7s.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

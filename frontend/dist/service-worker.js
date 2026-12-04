const CACHE_NAME = 'muse-reg-shell-e36877af22'
const PRECACHE_URLS = ["/","/static/assets/index-Cq5nlxoW.css","/static/assets/Dashboard-RzFJiMaa.css","/static/assets/Import-mLKOlM2W.css","/static/assets/Register-C-Zmg2FT.css","/static/assets/LogPanel-CJrJB9VU.css","/static/assets/Registered-DZ1d6lto.css","/static/assets/StatusDot-r9qJQ3Wo.css","/static/assets/MailConfig-KuF_l2AR.css","/static/assets/Help-CEL4Wlvq.css","/static/assets/About-Blnlyl9_.css","/static/assets/index-DMck1mqm.js","/static/assets/Dashboard-Br6UMMhW.js","/static/assets/Import-CI7yHLEd.js","/static/assets/InvitePool-VaPjWdre.js","/static/assets/Register-B-x5SKd6.js","/static/assets/AutoLoop-AIMOnVdU.js","/static/assets/status-CI-BkxWf.js","/static/assets/LogPanel-C6pI_mEO.js","/static/assets/index-DQSD7cCv.js","/static/assets/ProxyPool-u2_SxoNN.js","/static/assets/index-DCVh_PhF.js","/static/assets/Pool-DQmGdjad.js","/static/assets/Registered-BLFlrPDo.js","/static/assets/index-i_q2CnYs.js","/static/assets/ProxySelect-B9UzloD2.js","/static/assets/form-D_-mbyFX.js","/static/assets/proxy-CPMT-a3p.js","/static/assets/usePaginatedList-DR2IK_bK.js","/static/assets/index-BWqK9Rtf.js","/static/assets/useConfirm-CTuy6aS-.js","/static/assets/validator-BcIZG82-.js","/static/assets/Runs-BlF9stIW.js","/static/assets/time-Cal1EvLy.js","/static/assets/index-BUUi1ziZ.js","/static/assets/StatusDot-CLITOvOb.js","/static/assets/index-BU4wcuan.js","/static/assets/index-D6SAiv-D.js","/static/assets/MailConfig-CkmjKP4B.js","/static/assets/settings-Dt7-SvD7.js","/static/assets/index-Ba63BVhO.js","/static/assets/index-B-PQFdWv.js","/static/assets/directive-DJd2Oya4.js","/static/assets/omit-C-7CbYhC.js","/static/assets/_baseClone-CfeCaQVu.js","/static/assets/index-DhjEJp-C.js","/static/assets/Help-DZpgNoxQ.js","/static/assets/clipboard-C_kLh7F9.js","/static/assets/index-Dz7sJItT.js","/static/assets/index-CStXD4JJ.js","/static/assets/index-DicI_0pF.js","/static/assets/About-CIKG7-Xs.js","/static/manifest.webmanifest","/static/icons/muse-reg.svg"]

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

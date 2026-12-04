"""Existing Muse protocol endpoints and request headers (upstream compatible)."""


BASE = "https://muse.ai"


BOOTSTRAP_URL = "https://auth.meta.com/hatch/session/bootstrap/"


TRUSTED_HOSTS = frozenset({"auth.meta.com", "auth.muse.ai", "muse.ai"})


AYMH_HOSTS = frozenset({
    "muse.ai", "auth.muse.ai", "auth.meta.com",
    "www.facebook.com", "facebook.com",
    "www.instagram.com", "instagram.com",
})


TOS_VERSION = "ntm_create_account:default_v1_meta_account_v3+docs_v2"


CHROME142_UA = {
    "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
    ),
}


CHROME142_COMMON = {
    **CHROME142_UA,
    "accept-encoding": "gzip, deflate, br, zstd",
}


HEADERS_JSON = {
    **CHROME142_UA,
    "accept": "*/*",
    "content-type": "application/json",
    "origin": BASE,
    "referer": BASE + "/",
    "sec-fetch-site": "same-origin",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    "accept-encoding": "gzip, deflate, br, zstd",
}


HEADERS_GET = {
    **CHROME142_UA,
    "accept": "*/*",
    "referer": BASE + "/",
    "sec-fetch-site": "same-origin",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    "accept-encoding": "gzip, deflate, br, zstd",
}


HEADERS_HTML = {
    "upgrade-insecure-requests": "1",
    **CHROME142_UA,
    "accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "sec-fetch-site": "none",
    "sec-fetch-mode": "navigate",
    "sec-fetch-user": "?1",
    "sec-fetch-dest": "document",
    "accept-encoding": "gzip, deflate, br, zstd",
}


DISCLOSURE_TEXT_JA = (
    "次に進むことで、Muse利用規約およびMetaのAI利用規約に同意するものとします。"
    "これには利用者の権利と責任に関する重要な情報が含まれています。"
    "プライバシーに関するMuseのアプローチについて詳しくはMuseプライバシーポリシーをご覧ください。"
)

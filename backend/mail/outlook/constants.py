"""Existing Outlook endpoints and filtering constants, in original order."""


TOKEN_ENDPOINTS = [
    "https://login.microsoftonline.com/consumers/oauth2/v2.0/token",
    "https://login.live.com/oauth20_token.srf",
    "https://login.microsoftonline.com/common/oauth2/v2.0/token",
]


GRAPH_SCOPE = "https://graph.microsoft.com/.default"


IMAP_SCOPE = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"


GRAPH_BASE = "https://graph.microsoft.com/v1.0"


GRAPH_FOLDERS = ["inbox", "junkemail", "deleteditems"]


IMAP_SERVERS = ["outlook.live.com", "outlook.office365.com"]


_FROM_DOMAINS = (
    "muse.ai", "meta.com", "facebookmail.com", "hatch", "instagram.com", "fb.com",
)


GRAPH_TOKEN_URL = TOKEN_ENDPOINTS[-1]


IMAP_HOST = IMAP_SERVERS[-1]


_FATAL_IMAP_ERROR_PATTERNS = (
    "user is authenticated but not connected",
    "authentication failed",
    "authenticate failed",
    "imap xoauth2",
    "invalid_grant",
    "invalid_client",
)

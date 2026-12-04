"""Registration stages and transport classification shared by both runners."""


PRE_SEND_STAGES = frozenset({"initialized", "bootstrap", "restart"})


AUTH_STAGES = PRE_SEND_STAGES | {"send_otp", "wait_otp", "confirm_otp", "completion"}


TRANSPORT_MARKERS = (
    "curl: (35)", "curl: (28)", "curl: (7)", "curl: (56)", "curl: (52)",
    "timed out", "connectionerror", "connection reset", "connection refused",
)

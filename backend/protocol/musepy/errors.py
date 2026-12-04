"""Protocol errors shared by client and registration orchestration."""


class MuseError(RuntimeError):
    """协议流程中的可预期失败"""


class MuseAuthError(MuseError):
    """保留结构化错误类型，供人工输入流程判断是否可以重试。"""

    def __init__(self, operation, status, error_type="authenticationFailed"):
        self.error_type = error_type
        self.status = status
        super().__init__(f"{operation} {status}: {error_type}")

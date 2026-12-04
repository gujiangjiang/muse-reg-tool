"""Registration errors carrying stage, category and early-save metadata."""


class MuseFlowError(RuntimeError):
    """带阶段与分类元信息的流程异常，供 registrar / auto_loop 精确调度。"""

    def __init__(
        self,
        message: str,
        *,
        stage: str = "initialized",
        category: str = "failed",
        registered: bool = False,
    ):
        super().__init__(message)
        self.stage = stage
        self.category = category
        self.registered = registered

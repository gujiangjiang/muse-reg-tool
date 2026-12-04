"""任务日志文件与事件流适配；线程上下文和发送函数由创建者提供。"""
import logging
from pathlib import Path


class TaskLogHandler(logging.Handler):
    def __init__(self, run_id: str, log_file: Path, *, current_run, emit):
        super().__init__()
        self.run_id = run_id
        self._current_run = current_run
        self._emit = emit
        self._fh = open(log_file, "a", encoding="utf-8")
        self.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S",
        ))

    def emit(self, record: logging.LogRecord):
        try:
            if self._current_run() != self.run_id:
                return
            message = self.format(record)
            self._fh.write(message + "\n")
            self._fh.flush()
            self._emit(self.run_id, message)
        except Exception:
            pass

    def close(self):
        try:
            self._fh.close()
        except Exception:
            pass
        super().close()

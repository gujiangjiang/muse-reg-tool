"""任务日志只接收本任务线程的记录。"""
import logging
import queue
import threading

import pytest


@pytest.mark.parametrize("current_run", [None, "other-run", "target-run"])
def test_task_log_excludes_unrelated_threads(tmp_path, monkeypatch, current_run):
    from muse_reg.webui import registrar

    task_context = threading.local()
    task_context.run_id = current_run
    messages = queue.Queue()
    monkeypatch.setattr(registrar, "_current_run", task_context)
    monkeypatch.setattr(registrar, "_run_queues", {"target-run": messages})
    path = tmp_path / "target-run.log"
    handler = registrar.QueueLogHandler("target-run", path)
    try:
        handler.handle(logging.LogRecord("test", logging.INFO, __file__, 1, "scoped message", (), None))
    finally:
        handler.close()
    included = current_run == "target-run"
    assert ("scoped message" in path.read_text()) is included
    assert (not messages.empty()) is included

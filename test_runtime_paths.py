"""运行数据目录必须可隔离，导入模块也不能写入默认数据库。"""
import os
import subprocess
import sys
from pathlib import Path


def test_import_respects_isolated_runtime_paths(tmp_path):
    database = tmp_path / "nested" / "runtime.db"
    logs = tmp_path / "nested" / "logs"
    env = {
        **os.environ,
        "MUSE_DB_PATH": str(database),
        "MUSE_LOG_DIR": str(logs),
    }
    code = (
        "import os; from pathlib import Path; from webui import db, registrar; "
        "assert db.DB_PATH == Path(os.environ['MUSE_DB_PATH']); "
        "assert registrar.LOG_DIR == Path(os.environ['MUSE_LOG_DIR']); "
        "assert db.stats()['total'] == 0; db.close_connections()"
    )
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parent,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert database.is_file()
    assert logs.is_dir()

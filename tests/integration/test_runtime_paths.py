"""运行数据目录必须可隔离，导入模块也不能写入默认数据库。"""
import os
import subprocess
import sys
from pathlib import Path


def test_import_respects_isolated_runtime_paths(tmp_path):
    project_root = Path(__file__).resolve().parents[2]
    database = tmp_path / "nested" / "runtime.db"
    logs = tmp_path / "nested" / "logs"
    env = {
        **os.environ,
        "MUSE_DB_PATH": str(database),
        "MUSE_LOG_DIR": str(logs),
        "PYTHONPATH": os.pathsep.join(
            [str(project_root / "src"), os.environ.get("PYTHONPATH", "")]
        ),
    }
    code = (
        "import os; from pathlib import Path; from muse_reg.webui import db, registrar; "
        "assert db.DB_PATH == Path(os.environ['MUSE_DB_PATH']); "
        "assert registrar.LOG_DIR == Path(os.environ['MUSE_LOG_DIR']); "
        "assert db.stats()['total'] == 0; db.close_connections()"
    )
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=project_root,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert database.is_file()
    assert logs.is_dir()


def test_defaults_are_categorized_and_existing_legacy_data_is_preserved(tmp_path, monkeypatch):
    from muse_reg import paths

    monkeypatch.delenv("MUSE_DB_PATH", raising=False)
    monkeypatch.delenv("MUSE_LOG_DIR", raising=False)
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(paths, "RUNTIME_DIR", tmp_path / "var")

    assert paths.database_path() == tmp_path / "var" / "webui.db"
    assert paths.log_directory() == tmp_path / "var" / "logs"
    assert paths.icloud_export_path() == tmp_path / "var" / "exports" / "icloud_accounts.txt"

    legacy_webui = tmp_path / "webui"
    legacy_webui.mkdir()
    (legacy_webui / "webui.db").touch()
    (legacy_webui / "logs").mkdir()
    (tmp_path / "icloud_accounts.txt").touch()

    assert paths.database_path() == legacy_webui / "webui.db"
    assert paths.log_directory() == legacy_webui / "logs"
    assert paths.icloud_export_path() == tmp_path / "icloud_accounts.txt"

    (tmp_path / "var").mkdir()
    (tmp_path / "var" / "webui.db").touch()
    (tmp_path / "var" / "logs").mkdir()
    assert paths.database_path() == tmp_path / "var" / "webui.db"
    assert paths.log_directory() == tmp_path / "var" / "logs"

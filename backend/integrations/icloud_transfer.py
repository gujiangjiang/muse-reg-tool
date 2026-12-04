"""Private durable hand-off between workbench keys, exports and the Muse pool."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3


def journal_path(export_path):
    return Path(str(export_path) + ".pending.sqlite3")


def _connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(descriptor)
    connection = sqlite3.connect(path, timeout=15)
    connection.execute("""CREATE TABLE IF NOT EXISTS pending (
        id INTEGER PRIMARY KEY, source TEXT NOT NULL, address_id INTEGER NOT NULL,
        token_hash TEXT NOT NULL, line TEXT NOT NULL, UNIQUE(source, address_id))""")
    connection.commit()
    return connection


def remember(path, source, address_id, token_hash, line):
    # Persist the recoverable plaintext BEFORE the external hash can commit.
    with closing(_connect(path)) as connection, connection:
        connection.execute("""INSERT INTO pending(source,address_id,token_hash,line) VALUES(?,?,?,?)
            ON CONFLICT(source,address_id) DO UPDATE SET token_hash=excluded.token_hash,line=excluded.line""",
                           (str(Path(source).resolve()), address_id, token_hash, line))


def pending_lines(path, source, limit=0):
    if not Path(path).exists():
        return []
    source = str(Path(source).resolve())
    with closing(_connect(path)) as journal:
        rows = journal.execute("SELECT address_id,token_hash,line FROM pending WHERE source=? ORDER BY id", (source,)).fetchall()
    result = []
    with closing(sqlite3.connect(source, timeout=15)) as workbench:
        for address_id, token_hash, line in rows:
            current = workbench.execute("SELECT token_hash FROM address_public_access WHERE address_id=?", (address_id,)).fetchone()
            if current and current[0] == token_hash:
                result.append(line)
                if limit and len(result) >= limit:
                    break
    return result


def acknowledge(path, source, lines):
    if not lines or not Path(path).exists():
        return
    with closing(_connect(path)) as connection, connection:
        connection.executemany("DELETE FROM pending WHERE source=? AND line=?",
                               [(str(Path(source).resolve()), line) for line in lines])

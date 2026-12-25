import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from vesper.core.repository import StorageError

from .paths import data_dir

SCHEMA = 1


def apply_sql(db: sqlite3.Connection, filename: str) -> None:
    """Apply a bundled migration inside the caller's transaction, without an implicit commit."""
    sql = Path(__file__).parent / "migrations" / filename
    statement = ""
    for line in sql.read_text(encoding="utf-8").splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip():
        raise StorageError("数据库初始化脚本不完整。")


def has_journal(db: sqlite3.Connection) -> bool:
    return (
        db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone()
        is not None
    )


def ensure_journal(db: sqlite3.Connection) -> None:
    # Only new features require side tables. Never change the v1 table shapes or
    # user_version: old binaries refuse to open a newer primary schema.
    if not has_journal(db):
        apply_sql(db, "002_execution.sql")


@contextmanager
def open_db(home: Path | None = None):
    root = home or data_dir()
    root.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / "state.db", timeout=3)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        with db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA:
                raise StorageError("数据库版本较新，请先升级 Vesper。")
            if version == 0:
                apply_sql(db, "001_init.sql")
                db.execute("PRAGMA user_version=1")
        yield db

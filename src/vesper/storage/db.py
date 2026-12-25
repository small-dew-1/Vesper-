import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .paths import data_dir

SCHEMA = 1


class StorageError(Exception):
    """A safe message to show in either client."""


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
                sql = Path(__file__).parent / "migrations" / "001_init.sql"
                # executescript would commit the migration lock before executing.
                statement = ""
                for line in sql.read_text(encoding="utf-8").splitlines(True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                if statement.strip():
                    raise StorageError("数据库初始化脚本不完整。")
                db.execute("PRAGMA user_version=1")
        yield db

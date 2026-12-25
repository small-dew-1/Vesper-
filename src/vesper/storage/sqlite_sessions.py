import sqlite3
import time
from collections.abc import Callable

from vesper.core.events import Request, Status
from vesper.core.messages import Message
from vesper.core.repository import Session, SessionRepository, StorageError, Transcript

from .db import ensure_journal, has_journal

LEASE_SECONDS = 60


class SQLiteSessionRepository(SessionRepository):
    """One connection per thread. Never hold a write transaction across a model call."""

    def __init__(self, db: sqlite3.Connection, clock: Callable[[], float] = time.time):
        self.db = db
        self.clock = clock

    def get(self, session_id: str) -> Session:
        row = self.db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            raise StorageError("找不到会话，请用 vesper sessions 查看会话 ID。")
        return Session(**row)

    def list_sessions(self) -> list[Session]:
        return [
            Session(**row)
            for row in self.db.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC, rowid DESC"
            )
        ]

    def history(self, session_id: str) -> list[Transcript]:
        rows = self.db.execute(
            """
            SELECT u.content, COALESCE(a.content,''),
                   CASE WHEN t.lease_until<=? THEN 'interrupted' ELSE t.status END
            FROM turns t JOIN messages u ON u.turn_id=t.id AND u.position=0
            LEFT JOIN messages a ON a.turn_id=t.id AND a.position=1
            WHERE t.session_id=? ORDER BY t.id
        """,
            (self.clock(), session_id),
        )
        return [Transcript(*row) for row in rows]

    def recent_completed(self, session_id: str, limit: int) -> list[Message]:
        # A negative LIMIT in SQLite returns every row. Never expand the context silently.
        if limit < 0:
            raise ValueError("limit must be non-negative")
        rows = self.db.execute(
            """
            SELECT position, content FROM messages WHERE turn_id IN (
                SELECT id FROM turns WHERE session_id=? AND status='completed'
                ORDER BY id DESC LIMIT ?
            ) ORDER BY turn_id, position
        """,
            (session_id, limit),
        )
        return [
            Message(role="user" if pos == 0 else "assistant", content=text) for pos, text in rows
        ]

    def _require_idle(self, sid: str, now: float) -> None:
        self.db.execute(
            """UPDATE turns SET status='interrupted',lease_until=NULL
                          WHERE session_id=? AND lease_until<=?""",
            (sid, now),
        )
        if self.db.execute(
            "SELECT 1 FROM turns WHERE session_id=? AND status='running'", (sid,)
        ).fetchone():
            raise StorageError("该会话正在回复，请稍后重试。")

    def switch_model(
        self, session_id: str, expected: tuple[str, str], target: tuple[str, str]
    ) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.db.execute(
                "SELECT provider,model FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if current is None:
                # A fresh CLI session is only persisted on its first nonempty input.
                return
            if tuple(current) != expected:
                raise StorageError("会话模型已变化，请重新加载会话。")
            now = self.clock()
            self._require_idle(session_id, now)
            ensure_journal(self.db)
            # Older clients may have added turns since the last switch.
            self.db.execute(
                """INSERT INTO runs(id,turn_request,provider,model,agent)
                SELECT request_id,request_id,?,?,'chat' FROM turns WHERE session_id=?
                AND NOT EXISTS(SELECT 1 FROM runs WHERE runs.id=turns.request_id)""",
                (*expected, session_id),
            )
            self.db.execute(
                "UPDATE sessions SET provider=?,model=?,updated_at=? WHERE id=?",
                (*target, now, session_id),
            )

    def start_turn(self, request: Request) -> None:
        if not request.text.strip():
            raise StorageError("请输入非空消息。")
        db = self.db
        sid = request.session_id
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if db.execute(
                "SELECT 1 FROM turns WHERE request_id=?", (request.request_id,)
            ).fetchone():
                raise StorageError("请求已受理，请勿重复发送。")
            db.execute(
                """INSERT INTO sessions(id,provider,model,title,updated_at)
                       VALUES(?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
                (sid, request.provider, request.model, request.text[:40], now),
            )
            session = self.get(sid)
            if (session.provider, session.model) != (request.provider, request.model):
                raise StorageError("模型与当前会话不一致，请重新加载会话。")
            self._require_idle(sid, now)
            turn = db.execute(
                """INSERT INTO turns(request_id,session_id,status,created_at,lease_until)
                              VALUES(?,?,'running',?,?)""",
                (request.request_id, sid, now, now + LEASE_SECONDS),
            )
            db.execute("INSERT INTO messages VALUES(?,0,?)", (turn.lastrowid, request.text))
            if request.agent != "chat":
                ensure_journal(db)
            if has_journal(db):
                db.execute(
                    """INSERT INTO runs(id,turn_request,provider,model,agent,resumed_from)
                    VALUES(?,?,?,?,?,?)""",
                    (
                        request.request_id,
                        request.request_id,
                        request.provider,
                        request.model,
                        request.agent,
                        request.resume_from,
                    ),
                )
            db.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, sid))

    def renew(self, run_id: str) -> bool:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            updated = self.db.execute(
                """UPDATE turns SET lease_until=?
                WHERE request_id=? AND status='running' AND lease_until>?""",
                (now + LEASE_SECONDS, run_id, now),
            )
            return updated.rowcount == 1

    def finish(self, run_id: str, status: Status, reply: str) -> bool:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            row = self.db.execute(
                """UPDATE turns SET status=?,lease_until=NULL
                WHERE request_id=? AND status='running' AND lease_until>?
                RETURNING id,session_id""",
                (status, run_id, now),
            ).fetchone()
            if row is None:
                return False
            self.db.execute("INSERT INTO messages VALUES(?,1,?)", (row["id"], reply))
            self.db.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, row["session_id"]))
            return True

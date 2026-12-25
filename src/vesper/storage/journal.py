"""Execution records separate from user-visible messages. Every write checks ownership."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import asdict
from uuid import uuid4

from vesper.core.events import CheckpointSaved, Progress, Request, ToolStarted
from vesper.core.repository import StorageError

from .db import ensure_journal, has_journal


class SQLiteRunJournal:
    def __init__(self, db: sqlite3.Connection, clock: Callable[[], float]):
        self.db = db
        self.clock = clock

    def _owner(self, run_id: str) -> sqlite3.Row:
        row = self.db.execute(
            """SELECT t.session_id,s.provider,s.model FROM turns t
            JOIN sessions s ON s.id=t.session_id WHERE t.request_id=?
            AND t.status='running' AND t.lease_until>?""",
            (run_id, self.clock()),
        ).fetchone()
        if row is None:
            raise StorageError("执行租约已失效。")
        return row

    def record(self, run_id: str, event: Progress) -> None:
        if isinstance(event, CheckpointSaved):
            if not event.payload:
                raise StorageError("检查点缺少数据。")
            kind, payload = "checkpoint", event.payload
        else:
            kind = "tool_started" if isinstance(event, ToolStarted) else "tool_finished"
            payload = json.dumps(asdict(event))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owner(run_id)
            self.db.execute(
                """INSERT INTO run_steps(run_id,sequence,kind,payload)
                SELECT ?,COALESCE(MAX(sequence),0)+1,?,? FROM run_steps WHERE run_id=?""",
                (run_id, kind, payload, run_id),
            )

    def latest(self, session_id: str) -> Request:
        # Only resume the last turn, on its original backend. A newer turn, model
        # switch or a tool without a confirmed result makes replay unsafe.
        if not has_journal(self.db):
            raise StorageError("没有可恢复的检查点。")
        row = self.db.execute(
            """SELECT t.request_id,r.provider,r.model,r.agent,m.content,p.payload
            FROM turns t JOIN sessions s ON t.session_id=s.id
            JOIN runs r ON r.id=t.request_id
            JOIN messages m ON m.turn_id=t.id AND m.position=0
            JOIN run_steps p ON p.run_id=r.id
            WHERE t.id=(SELECT MAX(id) FROM turns WHERE session_id=?)
              AND (t.status IN ('failed','interrupted','cancelled') OR t.lease_until<=?)
              AND r.provider=s.provider AND r.model=s.model AND p.kind='checkpoint'
              AND p.sequence=(SELECT MAX(sequence) FROM run_steps WHERE run_id=r.id)
            """,
            (session_id, self.clock()),
        ).fetchone()
        if row is None:
            raise StorageError("没有可安全恢复的检查点，请核对最近一轮及当前模型。")
        return Request(
            session_id,
            uuid4().hex,
            row["provider"],
            row["model"],
            row["content"],
            row["agent"],
            row["request_id"],
            row["payload"],
        )

    def begin_child(self, parent: str, child: str, agent: str) -> tuple[str, str]:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self._owner(parent)
            ensure_journal(self.db)
            target = (row["provider"], row["model"])
            self.db.execute(
                """INSERT INTO runs(id,turn_request,provider,model,agent)
                VALUES (?,?,?,?,'chat') ON CONFLICT(id) DO NOTHING""",
                (parent, parent, *target),
            )
            self.db.execute(
                """INSERT INTO runs(id,turn_request,parent_id,provider,model,agent,child_status)
                VALUES(?,?,?,?,?,?,'running')""",
                (child, parent, parent, *target, agent),
            )
            return target

    def finish_child(self, parent: str, child: str, status: str) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owner(parent)
            updated = self.db.execute(
                """UPDATE runs SET child_status=?
                WHERE id=? AND parent_id=? AND child_status='running'""",
                (status, child, parent),
            )
            if not updated.rowcount:
                raise StorageError("子任务已过期或结束。")

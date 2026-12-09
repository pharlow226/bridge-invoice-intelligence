"""Durable operator requests for the private worker."""

import sqlite3
from contextlib import closing
from uuid import uuid4

from app.scan_history import SCHEMA as SCAN_SCHEMA

ACTIONS = {
    "drive": "Scan and process Google Drive now",
    "gmail": "Scan and process Gmail now",
    "portal": "Process eligible queued documents now",
    "batch_submit": "Submit eligible native batch now",
    "batch_poll": "Poll active batches now",
    "health": "Refresh integration health",
}
REVIEWER_PROCESS = "reviewer_portal"

SCHEMA = """
CREATE TABLE IF NOT EXISTS operator_requests(
 id TEXT PRIMARY KEY, action TEXT NOT NULL, workspace TEXT NOT NULL, account TEXT NOT NULL,
 state TEXT NOT NULL, requested INTEGER NOT NULL, started INTEGER, finished INTEGER, count INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS operator_active_action
 ON operator_requests(action)
 WHERE state IN ('queued','running') AND action!='reviewer_portal';
CREATE UNIQUE INDEX IF NOT EXISTS reviewer_active_workspace ON operator_requests(workspace)
 WHERE state IN ('queued','running') AND action='reviewer_portal';
"""


class OperatorRequests:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA + SCAN_SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                index = db.execute("SELECT sql FROM sqlite_master WHERE name='operator_active_action'").fetchone()
                if "reviewer_portal" not in index["sql"]:
                    db.execute("DROP INDEX operator_active_action")
                    db.execute("""CREATE UNIQUE INDEX operator_active_action ON operator_requests(action)
                        WHERE state IN ('queued','running') AND action!='reviewer_portal'""")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def enqueue(self, action, session, now):
        if action not in ACTIONS and action != REVIEWER_PROCESS:
            raise ValueError("Unknown operation")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT id,workspace FROM operator_requests WHERE action=? AND state IN ('queued','running') "
                "AND (? != 'reviewer_portal' OR workspace=?)",
                (action, action, session["workspace"]),
            ).fetchone()
            if row:
                return (row["id"] if row["workspace"] == session["workspace"] else None), False
            execution = "op:" + uuid4().hex
            db.execute("INSERT INTO operator_requests VALUES (?,?,?,?,'queued',?,NULL,NULL,NULL)",
                       (execution, action, session["workspace"], session["email"], int(now)))
            return execution, True

    def claim(self, now):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""UPDATE operator_requests SET state='running',started=?
                          WHERE id=(SELECT id FROM operator_requests WHERE state='queued'
                                    ORDER BY requested,rowid LIMIT 1) RETURNING *""", (int(now),)).fetchone()
            return dict(row) if row else None

    def interrupt_running(self, now):
        # Called while holding the scheduler lock after a process restart.
        with closing(self.connect()) as db, db:
            return [dict(row) for row in db.execute(
                "UPDATE operator_requests SET state='interrupted',finished=? WHERE state='running' RETURNING *",
                (int(now),),
            )]

    def finish(self, execution, now, *, state, count=None):
        with closing(self.connect()) as db, db:
            db.execute("""UPDATE operator_requests SET state=?,finished=?,count=?
                          WHERE id=? AND state='running'""", (state, int(now), count, execution))

    def get(self, execution, workspace):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM operator_requests WHERE id=? AND workspace=?",
                             (execution, workspace)).fetchone()
            return dict(row) if row else None

    def recent(self, workspace):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT id,action,state,requested,started,finished,count FROM operator_requests
                   WHERE workspace=? ORDER BY requested DESC,rowid DESC LIMIT 15""", (workspace,),
            )]

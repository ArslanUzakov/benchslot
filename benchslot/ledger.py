"""Store proposals and commit a slot in the same SQLite transaction as approval."""
import re
import sqlite3
import uuid
from contextlib import contextmanager

from .catalog import check_slot

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY, slot TEXT NOT NULL, activity TEXT NOT NULL,
    label TEXT NOT NULL, status TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS pending_slot
    ON proposals(slot) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS reservations (
    slot TEXT PRIMARY KEY, proposal_id TEXT NOT NULL UNIQUE, activity TEXT NOT NULL
);
"""


class ApprovalError(Exception):
    """A proposal cannot be approved in its current state."""


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def is_reserved(path, slot):
    with connect(path) as db:
        return db.execute("SELECT 1 FROM reservations WHERE slot = ?", (slot,)).fetchone() is not None


def stage(path, slot, activity, label):
    """Create reviewable state without claiming the slot."""
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM reservations WHERE slot = ?", (slot,)).fetchone():
            raise ApprovalError("The slot was just reserved. No proposal was created.")
        previous = db.execute(
            "SELECT id, activity, label FROM proposals WHERE slot = ? AND status = 'pending'",
            (slot,),
        ).fetchone()
        if previous and (previous["activity"], previous["label"]) == (activity, label):
            return previous["id"]
        if previous:
            db.execute("UPDATE proposals SET status = 'stale' WHERE id = ?", (previous["id"],))
        action_id = uuid.uuid4().hex
        db.execute("INSERT INTO proposals VALUES (?, ?, ?, ?, 'pending')",
                   (action_id, slot, activity, label))
        return action_id


def snapshot(path):
    with connect(path) as db:
        proposals = db.execute("SELECT * FROM proposals ORDER BY rowid").fetchall()
        reservations = db.execute("SELECT * FROM reservations ORDER BY slot").fetchall()
        return {"proposals": [dict(row) for row in proposals],
                "reservations": [dict(row) for row in reservations]}


def pending(path, action_id):
    if not re.fullmatch(r"[0-9a-f]{32}", action_id):
        raise ApprovalError("Invalid proposal ID.")
    with connect(path) as db:
        row = db.execute(
            "SELECT * FROM proposals WHERE id = ? AND status = 'pending'", (action_id,)
        ).fetchone()
        if row is None:
            raise ApprovalError("No pending proposal with that ID.")
        return dict(row)


def approve(path, root, action_id, confirmation):
    """Require matching typed confirmation, then claim a still-valid slot once."""
    if not re.fullmatch(r"[0-9a-f]{32}", action_id) or confirmation != f"APPROVE {action_id}":
        raise ApprovalError("Confirmation did not match. No reservation was made.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM proposals WHERE id = ? AND status = 'pending'", (action_id,)
        ).fetchone()
        if row is None:
            raise ApprovalError("No pending proposal with that ID.")
        slot = check_slot(root, row["slot"])
        if (
            slot is None or not slot["open"]
            or (slot["activity"], slot["label"]) != (row["activity"], row["label"])
            or db.execute("SELECT 1 FROM reservations WHERE slot = ?", (row["slot"],)).fetchone()
        ):
            db.execute("UPDATE proposals SET status = 'stale' WHERE id = ?", (action_id,))
            return False
        db.execute("INSERT INTO reservations VALUES (?, ?, ?)",
                   (row["slot"], action_id, row["activity"]))
        db.execute("UPDATE proposals SET status = 'approved' WHERE id = ?", (action_id,))
        return True

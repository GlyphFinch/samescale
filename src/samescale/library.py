"""Private, single-operator library of approved projections only."""

import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from harnesslab.traces.contracts import Data, Invalid, decode, digest, require

from .collection import initialize


def load(row: sqlite3.Row) -> Data:
    report = decode(row["payload"])
    require(
        row["id"] == digest(report)
        and row["origin"] == report["origin"]
        and row["source"] == report["source"]
        and row["format"] == report["format"]
        and row["expires"] == row["created"] + 86400 * report["retention_days"],
        "DAMAGED",
    )
    return dict(id=row["id"], report=report, created=row["created"], expires=row["expires"])


class Library:
    def __init__(self, home: Path):
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(
            not home.is_symlink()
            and home.stat().st_uid == os.getuid()
            and not home.stat().st_mode & 0o077,
            "PRIVATE_DIRECTORY_REQUIRED",
        )
        self.path = home / "library.sqlite3"
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS reports(
                id TEXT PRIMARY KEY, origin TEXT, source TEXT NOT NULL, format TEXT NOT NULL,
                created INTEGER NOT NULL, expires INTEGER NOT NULL, payload BLOB NOT NULL)""")

            initialize(db)
            db.execute("""CREATE TRIGGER IF NOT EXISTS withdraw AFTER DELETE ON reports
                BEGIN
                    DELETE FROM decisions WHERE report=OLD.id;
                    DELETE FROM suites WHERE id IN (SELECT suite FROM members WHERE report=OLD.id);
                    DELETE FROM members WHERE suite NOT IN (SELECT id FROM suites);
                END""")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        require(not self.path.is_symlink(), "UNSAFE_PATH")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone():
                db.execute("DELETE FROM reports WHERE expires <= ?", (int(time.time()),))
            yield db

    def approve(self, report: Data, approval: str) -> Data:
        require(digest(report) == approval, "SOURCE_CHANGED")
        now = int(time.time())
        with self.transaction() as db:
            conflict = db.execute(
                "SELECT 1 FROM reports WHERE origin=? AND source<>?",
                (report["origin"], report["source"]),
            ).fetchone()
            require(not conflict, "ORIGIN_CONFLICT")
            db.execute(
                "INSERT INTO reports VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (
                    approval,
                    report["origin"],
                    report["source"],
                    report["format"],
                    now,
                    now + 86400 * report["retention_days"],
                    json.dumps(report).encode(),
                ),
            )
            return load(db.execute("SELECT * FROM reports WHERE id=?", (approval,)).fetchone())

    def items(self) -> list[Data]:
        with self.transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,created,expires,format FROM reports ORDER BY created DESC,rowid DESC"
                )
            ]

    def get(self, key: str) -> Data:
        with self.transaction() as db:
            row = db.execute("SELECT * FROM reports WHERE id=?", (key,)).fetchone()
        if not row:
            raise Invalid("NOT_FOUND")
        return load(row)

    def delete(self, key: str) -> None:
        with self.transaction() as db:
            db.execute("DELETE FROM reports WHERE id=?", (key,))

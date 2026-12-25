"""One transaction binds review, draft and freeze to live approved reports."""

import json
import sqlite3
from typing import Literal

from pydantic import Field

from harnesslab.traces.contracts import Data, Pin, Strict, decode, digest, require

from .discovery import REV, discover, facts
from .regression import verify


class Decision(Strict):
    group: Pin
    report: Pin
    previous: int = Field(ge=0)
    state: Literal["confirm", "reject", "dispute", "missing", "control", "abstain", "reset"]
    category: Literal["unknown", "tool", "environment", "verification", "reporting", "other"]


class Selection(Strict):
    group: Pin
    reports: list[Pin] = Field(min_length=1, max_length=100)
    snapshot: Pin
    approval: Pin | None = None


def initialize(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS decisions(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, issue TEXT, report TEXT,
        state TEXT, category TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS suites(
        id TEXT PRIMARY KEY, payload BLOB NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS members(
        suite TEXT, report TEXT, PRIMARY KEY(suite,report))""")


def state(db: sqlite3.Connection, reports: dict[str, Data]) -> Data:
    board = discover(reports)
    histories: dict[tuple[str, str], list[Data]] = {}
    for item in db.execute("SELECT * FROM decisions ORDER BY seq"):
        histories.setdefault((item["issue"], item["report"]), []).append(dict(item))
    for group in board["groups"]:
        for row in group["rows"]:
            row["history"] = histories.get((group["id"], row["report"]), [])
    board["snapshot"] = digest(board)
    board["suites"] = []
    for item in db.execute("SELECT id,payload FROM suites ORDER BY rowid DESC"):
        pack = decode(item["payload"])
        verify(pack, item["id"])
        board["suites"].append(dict(id=item["id"], rule=pack["rule"], count=len(pack["cases"])))
    return board


def operate(db: sqlite3.Connection, reports: dict[str, Data], op: Decision | Selection) -> Data:
    board = state(db, reports)
    group = next((g for g in board["groups"] if g["id"] == op.group), None)
    require(group, "SOURCE_CHANGED")
    assert group
    rows = {x["report"]: x for x in group["rows"]}
    if isinstance(op, Decision):
        require(op.report in rows, "SOURCE_CHANGED")
        row = rows[op.report]
        latest = row["history"][-1]["seq"] if row["history"] else 0
        require(latest == op.previous, "SOURCE_CHANGED")
        if op.state == "abstain":
            require(row["state"] == "unknown", "NOT_ELIGIBLE")
        if op.state in ("confirm", "control"):
            require(row["state"] == ("hit" if op.state == "confirm" else "clear"), "NOT_ELIGIBLE")
        db.execute(
            "INSERT INTO decisions(issue,report,state,category) VALUES(?,?,?,?)",
            (op.group, op.report, op.state, op.category),
        )
        return state(db, reports)

    require(op.snapshot == board["snapshot"], "SOURCE_CHANGED")
    rule = group["rule"]
    require(rule in ("claim", "command"), "NOT_ELIGIBLE")
    require(
        len(set(op.reports)) == len(op.reports) and set(op.reports) <= rows.keys(), "NOT_ELIGIBLE"
    )
    cases = []
    for key in sorted(op.reports):
        row = rows[key]
        require(
            row["history"] and row["history"][-1]["state"] in ("confirm", "control", "abstain"),
            "NOT_ELIGIBLE",
        )
        f = facts(reports[row["key"]], rule)
        cases.append(
            dict(
                id=digest([rule, key, f]),
                report=key,
                source=row["source"],
                input=f,
                expected=dict(state=row["state"], refs=row["refs"]),
                review=row["history"][-1],
                synthetic=False,
            )
        )
    require(any(c["expected"]["state"] == "hit" for c in cases), "NOT_ELIGIBLE")
    if not any(c["expected"]["state"] == "clear" for c in cases):
        # A minimal positive-command / consistent-report control, never a real run.
        f = (
            {"results": [{"line": 1, "state": "ok", "exit": 0}], "gaps": []}
            if rule == "command"
            else {"row": 1, "claim": "PASS", "verifier": "PASS", "passed": 1, "required": 1}
        )
        key = digest(["control", rule, REV])
        cases.append(
            dict(
                id=digest([rule, key, f]),
                report=key,
                source=None,
                input=f,
                expected=dict(state="clear", refs=[1]),
                review=None,
                synthetic=True,
            )
        )
    pack: Data = dict(
        revision=REV,
        rule=rule,
        group=op.group,
        scope=group["scope"],
        split="regression",
        exposed=True,
        fresh=0,
        execution_authorized=False,
        comparison_eligible=False,
        metric="exact_state_and_refs",
        snapshot=op.snapshot,
        cases=cases,
    )
    pack["id"] = digest(pack)
    verify(pack, pack["id"])
    raw = json.dumps(pack).encode()
    require(len(raw) <= 16_000_000, "SIZE_LIMIT")
    if op.approval is not None:
        require(op.approval == pack["id"], "SOURCE_CHANGED")
        db.execute("INSERT OR IGNORE INTO suites VALUES(?,?)", (pack["id"], raw))
        db.executemany(
            "INSERT OR IGNORE INTO members VALUES(?,?)", [(pack["id"], k) for k in op.reports]
        )
    return pack

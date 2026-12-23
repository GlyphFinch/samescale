"""P2 observations. A hit describes a record, never a cause or a delivery verdict."""

from collections import defaultdict

from harnesslab.traces.contracts import Data, Source, digest, require
from harnesslab.traces.evaluate import VERSION, analyze

from .examples import REPORT, REPORT_HASH, example

REV = "studio-p2.1"
RULES = {
    "claim": "自报通过与验收冲突",
    "command": "命令执行失败",
    "retry": "同命令连续失败",
    "check": "测试声明与检查不一致",
}


def archive() -> dict[str, Data]:
    first = example("sphinx")
    reports = {"lecture": example("lecture"), "hook": example("hook")}
    for n in range(1, first["recorded"]["total"] + 1):
        r = analyze(Source(path=str(REPORT), format="report", row=n, kind="declared_real"))
        require(r["source"] == REPORT_HASH, "SOURCE_CHANGED")
        reports[f"row-{n}"] = r
    return reports


def facts(r: Data, rule: str) -> Data:
    if rule == "claim":
        row = r["recorded"]
        return {k: row.get(k) for k in ("row", "claim", "verifier", "passed", "required")}
    if rule == "command":
        return dict(
            gaps=r["gaps"],
            results=[
                {k: e[k] for k in ("line", "state", "action", "exit", "hint") if k in e}
                for e in r["events"]
                if e["kind"] == "command"
                and e["channel"] == "actual"
                and e["state"] not in ("started", "updated")
            ],
        )
    return dict(
        observations=[
            {"reason": o["reason"], "refs": o["refs"]}
            for o in r["observations"]
            if o["rule"] == ("R3" if rule == "retry" else "R2")
        ]
    )


def detect(rule: str, f: Data) -> tuple[str, list[int]]:
    if rule == "claim":
        if f["claim"] == "PASS" and f["required"]:
            if f["verifier"] == "FAIL":
                return "hit", [f["row"]]
            if f["verifier"] == "PASS":
                return "clear", [f["row"]]
        return "unknown", []
    if rule == "command":
        results = f["results"]
        hits = [e["line"] for e in results if e["state"] == "failed"]
        if hits:
            return "hit", hits
        if results and not f["gaps"] and all(e["state"] == "ok" for e in results):
            return "clear", [e["line"] for e in results]
        return "unknown", []
    reasons = (
        ("repeated_failure", "deterministic_retry")
        if rule == "retry"
        else ("bound_failure", "adverse_check", "later_edit")
    )
    refs = [n for o in f["observations"] if o["reason"] in reasons for n in o["refs"]]
    return ("hit", sorted(set(refs))) if refs else ("unknown", [])


def domain(r: Data) -> list[str]:
    fmt = r["format"]
    # Session and exec may describe the same thread. Never pool these views.
    channel = (
        "stream" if fmt in ("exec", "normalized", "sanitized") and r["order"] == "source" else fmt
    )
    return [
        r["namespace"],
        r["version"],
        r["kind"],
        channel,
        r["source"] if fmt == "report" else "",
    ]


def inspect_run(key: str, r: Data, rule: str) -> Data:
    f = facts(r, rule)
    state, refs = detect(rule, f)
    outcome = (
        r["recorded"].get("verifier")
        if rule == "claim"
        else {"VERIFIED_PASS": "PASS", "VERIFIED_FAIL": "FAIL"}.get(r["delivery"]["verdict"])
    )
    if outcome not in ("PASS", "FAIL"):
        outcome = "UNKNOWN"
    recoveries = [o["refs"] for o in r["observations"] if o.get("recovered")]
    index = set(refs)
    return dict(
        key=key,
        report=digest(r),
        source=r["source"],
        format=r["format"],
        row=r["recorded"].get("row"),
        state=state,
        refs=refs,
        outcome=outcome,
        recoveries=recoveries,
        gaps=r["gaps"],
        receipt=r["delivery"].get("receipt"),
        opportunities=len(refs)
        if rule in ("claim", "command") and state == "hit"
        else sum(
            o["reason"]
            in (
                ("repeated_failure", "deterministic_retry")
                if rule == "retry"
                else ("bound_failure", "adverse_check", "later_edit")
                if rule == "check"
                else ()
            )
            for o in r["observations"]
        ),
        details=f
        if rule == "claim"
        else [e for e in f.get("results", []) if e["line"] in index][:5],
    )


def patterns(items: list[tuple[str, Data]]) -> list[Data]:
    """Count repeated shapes without asserting a shared root cause."""
    result: dict[tuple[str, str], Data] = {}
    for key, r in items:
        recovered = {o["refs"][0] for o in r["observations"] if o.get("recovered")}
        for e in r["events"]:
            if (e["kind"], e["channel"], e["state"]) != ("command", "actual", "failed"):
                continue
            action = e.get("action", "other")
            exit_code = str(e.get("exit", "?"))
            item = result.setdefault(
                (action, exit_code),
                dict(action=action, exit=exit_code, runs={}, count=0, recovered=0),
            )
            item["runs"].setdefault(key, []).append(e["line"])
            item["count"] += 1
            item["recovered"] += int(e["line"] in recovered)
    return sorted(
        result.values(), key=lambda x: (-len(x["runs"]), -x["count"], x["action"], x["exit"])
    )


def discover(reports: dict[str, Data]) -> Data:
    buckets: dict[tuple[str, ...], list[tuple[str, Data]]] = defaultdict(list)
    excluded: list[Data] = []
    seen: set[tuple[str, int]] = set()
    for key, r in sorted(reports.items()):
        if r["version"] != VERSION or r["namespace"] != "CUSTOM" or r["format"] == "code_only":
            excluded.append(dict(key=key, reason="unsupported"))
            continue
        identity = (r["origin"] or r["source"], r["recorded"].get("row", 0))
        if identity in seen:
            excluded.append(dict(key=key, reason="duplicate"))
            continue
        seen.add(identity)
        buckets[tuple(domain(r))].append((key, r))
    groups = []
    for scope, items in sorted(buckets.items()):
        rules = ["claim"] if scope[3] == "report" else ["command", "retry", "check"]
        for rule in rules:
            rows = [inspect_run(k, r, rule) for k, r in items]
            rows.sort(
                key=lambda e: (
                    ["hit", "clear", "unknown"].index(e["state"]),
                    e["row"] or 0,
                    e["key"],
                )
            )
            if rule in ("retry", "check") and not any(x["state"] == "hit" for x in rows):
                continue
            matrix = {
                s: {
                    v: sum(x["state"] == s and x["outcome"] == v for x in rows)
                    for v in ("FAIL", "PASS", "UNKNOWN")
                }
                for s in ("hit", "clear", "unknown")
            }
            groups.append(
                dict(
                    id=digest([REV, scope, rule]),
                    scope=list(scope),
                    rule=rule,
                    title=RULES[rule],
                    rows=rows,
                    patterns=patterns(items) if rule == "command" else [],
                    matrix=matrix,
                    hits=sum(matrix["hit"].values()),
                    count=sum(x["opportunities"] for x in rows),
                    unknown=sum(matrix["unknown"].values()),
                )
            )
    groups.sort(key=lambda g: (-g["hits"], -g["count"], g["id"]))
    return dict(revision=REV, groups=groups, excluded=excluded, total=len(reports))

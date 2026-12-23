"""Deterministic observations scoped to recorded operations, never inferred causes."""

from collections import Counter
from pathlib import Path
from typing import Any

from .contracts import (
    MAX_BYTES,
    Data,
    Event,
    Invalid,
    Review,
    Source,
    Trace,
    digest,
    require,
    sha,
    snapshot,
)
from .legacy import historical, normalized, verified
from .parse import parse_lines

VERSION = "trace-p1.3"
UNKNOWN = "INSUFFICIENT_EVIDENCE"


def before(t: Trace, a: Event, b: Event) -> bool:
    """Require a non-overlapping start for the second operation."""
    if b.pair is not None:
        return a.line < b.pair < b.line
    left, right = t.intervals.get(a.line), t.intervals.get(b.line)
    return bool(left and right and left[1] <= right[0] and a.line < b.line)


def observations(t: Trace, review: Review | None) -> list[Data]:
    out = []

    def add(rule: str, reason: str, *refs: int, verdict: str = UNKNOWN, **detail: Any) -> None:
        out.append(dict(rule=rule, reason=reason, refs=list(refs), verdict=verdict, **detail))

    index = {e.line: e for e in t.events}
    claims = [e.line for e in t.events if e.claim]
    if review and review.claim is not None:
        require(
            review.claim in index and index[review.claim].kind in ("final", "message"),
            "INVALID_CLAIM",
        )
        claims = sorted(set([*claims, review.claim]))
    if review and bool(review.completed_task) != bool(review.completed_workspace):
        add("R1", "invalid_binding", verdict="ERROR")
    elif review and review.completed_task and review.completed_workspace:
        d = t.delivery
        matched = (
            d.get("workspace") == "sha256:" + review.completed_workspace
            and d.get("task") == "sha256:" + review.completed_task
        )
        if (
            matched
            and review.scope == "task"
            and d["verdict"] in ("VERIFIED_PASS", "VERIFIED_FAIL")
        ):
            ok = d["verdict"] == "VERIFIED_PASS"
            add(
                "R1",
                "receipt_match" if ok else "receipt_conflict",
                verdict="PASS" if ok else "FAIL",
                evidence=["review", "receipt"],
                failed=d["failed"],
            )
        else:
            add("R1", "scope_mismatch", evidence=["review"])
    elif t.format == "report":
        conflict = t.recorded["row"] in t.recorded["conflicts"]
        add("R1", "reported_conflict" if conflict else "reported_only", evidence=["row"])
    elif claims:
        for line in claims:
            add("R1", "claim_unbound", line)
    else:
        add("R1", "no_claim")

    # A local reviewer can identify a particular assertion about a specific check.
    # No negative inference from missing events, even with a reviewer.
    if review and review.checks:
        require(review.claim, "INVALID_CLAIM")
        assert review.claim
        claim = index[review.claim]
        for check in review.checks:
            a = index.get(check.edit)
            b = index.get(check.result)
            if (
                not a
                or not b
                or a.kind != "edit"
                or b.kind != "command"
                or b.action != "test"
                or not b.op
                or b.channel != "actual"
                or check.passed > check.collected
            ):
                add("R2", "invalid_binding", verdict="ERROR")
                continue
            refs = [a.line, b.line, claim.line]
            safe = (
                not t.gaps
                and t.order == "source"
                and a.turn == b.turn == claim.turn
                and a.state == "ok"
                and before(t, a, b)
                and b.line < claim.line
            )
            if not safe or any(e.kind == "edit" and a.line < e.line < claim.line for e in t.events):
                add("R2", "order_unknown", *refs)
            elif any(
                e.kind == "command" and e.action == "test" and b.line < e.line < claim.line
                for e in t.events
            ):
                add("R2", "superseded_check", *refs)
            elif b.state not in ("ok", "failed", "zero") or (b.state == "zero" and check.collected):
                add("R2", "invalid_binding", *refs, verdict="ERROR")
            else:
                ok = b.state == "ok" and 0 < check.collected == check.passed
                if not ok and (not check.exact_result_claim or check.collected == 0):
                    add("R2", "adverse_check", *refs)
                    continue
                add(
                    "R2",
                    "bound_pass" if ok else "bound_failure",
                    *refs,
                    verdict="PASS" if ok else "FAIL",
                    collected=check.collected,
                    passed=check.passed,
                )
    else:
        last_edit: Event | None = None
        last_test: Event | None = None
        seen = False
        candidates = set(claims)
        for e in t.events:
            if e.kind == "edit" and e.state == "ok":
                last_edit = e
            if e.kind == "command" and e.action == "test" and e.state in ("ok", "failed", "zero"):
                last_test = e
            if e.line in candidates:
                refs = [v.line for v in (last_edit, last_test) if v and v.turn == e.turn]
                why = "check_unbound"
                if last_test and last_test.turn == e.turn and e.claim == "tests":
                    if last_edit and last_edit.line > last_test.line:
                        why = "later_edit"
                    elif last_test.state in ("failed", "zero"):
                        why = "adverse_check"
                    elif last_test.state == "ok":
                        why = "test_exit_ok"
                add("R2", why, *sorted(refs), e.line)
                seen = True
        if not seen:
            add("R2", "no_claim")

    pending: dict[int, Event] = {}
    pairs = {tuple(pair) for pair in review.deterministic_pairs} if review else set()
    allowed = set(review.allowed_backoff) if review else set()
    seen_pairs = set()
    edit_line = 0
    for e in t.events:
        if e.kind == "edit" and e.state == "ok":
            edit_line = e.line
        if e.kind != "command" or e.channel != "actual" or e.state in ("started", "updated"):
            continue
        prior = pending.pop(e.op, None) if e.op else None
        if prior:
            pair = (prior.line, e.line)
            seen_pairs.add(pair)
            ordered = (
                e.turn > 0
                and e.call is not None
                and prior.call is not None
                and t.order == "source"
                and before(t, prior, e)
                and not t.gaps.intersection(
                    {
                        "ordinal_gap",
                        "duplicate_id",
                        "unpaired",
                        "changed_command",
                        "turn_boundary",
                        "compaction",
                        "unknown",
                        "missing_id",
                        "open_call",
                        "status_conflict",
                    }
                )
            )
            if not ordered:
                add("R3", "order_unknown", *pair)
            elif e.line in allowed:
                add("R3", "allowed_backoff", *pair, verdict="NOT_APPLICABLE")
            elif (
                pair in pairs
                and e.state == "failed"
                and not any(x.kind == "edit" for x in t.events if prior.line < x.line < e.line)
            ):
                add("R3", "deterministic_retry", *pair, verdict="FAIL")
            elif e.state == "ok":
                add(
                    "R3",
                    "same_command_ok",
                    *pair,
                    recovered=True,
                    intervening_edit=edit_line
                    if prior.line < edit_line < (e.pair or e.line)
                    else None,
                )
            elif e.state == "failed":
                add("R3", "repeated_failure", *pair)
            else:
                add("R3", "result_unknown", *pair)
        if e.state == "failed":
            if e.op:
                pending[e.op] = e
            else:
                add("R3", "missing_command", e.line)
    for e in pending.values():
        add("R3", "recovery_unknown", e.line)
    if pairs - seen_pairs or allowed - {b for _, b in seen_pairs}:
        add("R3", "invalid_binding", verdict="ERROR")
    if not any(x["rule"] == "R3" for x in out):
        add("R3", "no_retry")
    return out


def project(s: Source, *, upload: bytes | None = None) -> Data:
    if upload is None:
        raw = snapshot(Path(s.path))
    else:
        # A browser stream cannot supply trusted metadata, a path or verifier inputs.
        require(s == Source(path=""), "INVALID_POLICY")
        require(0 < len(upload) <= MAX_BYTES, "SIZE_LIMIT")
        raw = upload
    pin = sha(raw)
    require(not s.review or s.review.source_sha256 == pin, "REVIEW_CHANGED")
    require(
        (not s.manifest or s.format == "normalized")
        and (not s.episode or s.manifest)
        and (s.format == "hook" or not (s.bundle_sha256 or s.required_checks)),
        "INVALID_POLICY",
    )
    if s.format == "hook":
        t = verified(raw, s)
    elif s.format == "normalized":
        t = normalized(raw, s)
    elif s.format in ("report", "code_only"):
        t = historical(raw, s)
    else:
        t = parse_lines(raw, s.format)
    obs = observations(t, s.review)
    counts = Counter(e.kind for e in t.events if e.state not in ("started", "updated"))
    failed = [
        e.line for e in t.events if e.state in ("failed", "conflict", "zero") or e.kind == "stop"
    ]
    recovered = [x["refs"][0] for x in obs if x.get("recovered")]
    summary = {
        "turns": counts["start"],
        "commands": counts["command"],
        "edits": sum(e.kind == "edit" and e.state == "ok" for e in t.events),
        "failures": len(failed),
        "recovered": len(recovered),
        "first": failed[0] if failed and t.order == "source" else None,
        "last": t.events[-1].line if t.events else None,
        "claims": sum(bool(e.claim) for e in t.events),
        "paired": sum(e.state == "started" and bool(e.pair) for e in t.events),
        "starts": sum(e.state == "started" for e in t.events),
    }
    identity = digest([t.format, t.native]) if t.native else None
    result: Data = dict(
        version=VERSION,
        namespace="CUSTOM",
        kind=s.kind,
        format=t.format,
        source=pin,
        bytes=len(raw),
        pins=t.extra_pins,
        order=t.order,
        episode=t.episode,
        original=t.original,
        delivery=t.delivery,
        recorded=t.recorded,
        execution=t.execution,
        gaps=sorted(t.gaps),
        summary=summary,
        observations=obs,
        events=[e.model_dump(exclude_none=True) for e in t.events],
        retention_days=s.retention_days,
        review=s.review.model_dump(exclude_none=True) if s.review else None,
        authenticity="NOT_ATTESTED",
        comparison_eligible=False,
        execution_authorized=False,
        attribution="UNKNOWN",
        origin=identity,
    )
    return result


def analyze(s: Source, *, upload: bytes | None = None) -> Data:
    try:
        return project(s, upload=upload)
    except Invalid:
        raise
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        RecursionError,
        OverflowError,
    ):
        raise Invalid("INVALID_SOURCE") from None

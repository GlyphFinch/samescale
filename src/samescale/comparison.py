"""Offline paired adjudication. Digests bind records, never confer provenance."""

from collections import Counter
from datetime import datetime
from math import ceil
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from harnesslab.traces.contracts import Data, Pin, digest, require

Hash = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
Name = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:/+ -]{1,120}$")]
Count = Annotated[int, Field(ge=0, le=10**12)]


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CLI(Closed):
    version: Name
    binary: Pin
    flags: Pin


class Receipt(Closed):
    run: Name
    image: Hash
    artifact: Hash
    checks: dict[Name, bool] = Field(min_length=1, max_length=200)
    ms: Count
    manifest: Pin
    stdout: Hash


class Case(Closed):
    key: Name
    task: Hash
    initial: Hash
    verifier: Hash
    prompts: dict[Literal["A", "B"], Pin]
    negative: Receipt
    positive: Receipt


class Plan(Closed):
    parent: Pin | None = None
    review: Literal["requirements-v1"] | None = None
    revision: Literal["p3.1"] = Field(alias="schema")
    batch: Name
    created: Name
    suite: Pin
    origins: list[Pin] = Field(min_length=1, max_length=100)
    domain: Literal["CUSTOM"]
    fresh: Literal[False]
    factor: Literal["post-edit check instruction", "cli version"]
    route: Literal["local_default"]
    cli: CLI
    candidate_cli: CLI | None = None
    cases: list[Case] = Field(min_length=1, max_length=100)
    order: list[Name]
    limits: dict[Name, Count]


class Intent(Closed):
    slot: Name
    plan: Pin
    started: Name
    prompt: Pin
    task: Hash
    initial: Hash
    verifier: Hash
    cli: CLI


class Event(Closed):
    line: Count
    kind: Literal["agent_message", "file_change", "command_execution"]
    exit: int | None


class Money(Closed):
    unit: Literal["USD", "CNY"]
    basis: Literal["estimated", "billed"]
    tariff: Name
    micros: Count


class Result(Closed):
    intent: Pin
    claim: Literal["PASS", "FAIL", "UNKNOWN"]
    events: list[Event] = Field(max_length=5000)
    usage: dict[
        Literal["input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"],
        Count,
    ]
    turns: Count
    exit: int
    ms: Count
    state: Literal["completed", "CLI_ERROR", "TIMEOUT", "TURN_UNKNOWN"]
    finished: Name
    model: Name | None
    environment: Hash | None = None
    cost: Money | None
    provider_requests: Count | None


class Artifact(Closed):
    artifact: Hash
    protected: bool


class Record(Closed):
    intent: Intent
    result: Result | None = None
    output: Artifact | None = None
    receipt: Receipt | None = None


class Batch(Closed):
    plan: Plan
    pin: Pin
    runs: dict[Name, Record]
    id: Pin


def validate(data: Data) -> Batch:
    b = Batch.model_validate(data)
    p = b.plan
    require(
        digest(data["plan"]) == b.pin
        and b.id == digest({k: v for k, v in data.items() if k != "id"}),
        "PIN_MISMATCH",
    )
    require(data["plan"]["fresh"] is False and datetime.fromisoformat(p.created).tzinfo is not None)
    require(len(set(p.origins)) == len(p.origins))
    require(bool(p.parent) == bool(p.review))
    require(len({c.task for c in p.cases}) == len({c.key for c in p.cases}) == len(p.cases))
    require(
        p.order == [f"{i}-{a}" for i in range(len(p.cases)) for a in ("AB" if i % 2 == 0 else "BA")]
    )
    require(
        set(b.runs) <= set(p.order)
        and p.limits == dict(turns=1, seconds=180, parallel=1, retries=0)
    )
    require((p.factor == "cli version") == bool(p.candidate_cli))
    if p.candidate_cli:
        require(p.candidate_cli.binary != p.cli.binary and p.candidate_cli.flags == p.cli.flags)
    seen = set()
    for index, c in enumerate(p.cases):
        a, z = c.negative, c.positive
        require(a.run == f"initial-{index}" and z.run == f"reference-{index}")
        require(
            a.artifact == c.initial != z.artifact
            and a.checks.keys() == z.checks.keys()
            and a.image == z.image
        )
        require(not all(a.checks.values()) and all(z.checks.values()) and len(c.prompts) == 2)
        require((c.prompts["A"] == c.prompts["B"]) == bool(p.candidate_cli))
        for control in [a, z]:
            require(control.manifest not in seen)
            seen.add(control.manifest)
    for slot, record in b.runs.items():
        i, r, o, g = record.intent, record.result, record.output, record.receipt
        require(datetime.fromisoformat(i.started).tzinfo is not None)
        require(datetime.fromisoformat(i.started) >= datetime.fromisoformat(p.created))
        require(i.slot == slot and i.plan == b.pin)
        if r:
            require(datetime.fromisoformat(r.finished).tzinfo is not None)
            require(datetime.fromisoformat(r.finished) >= datetime.fromisoformat(i.started))
            require(r.intent == digest(i.model_dump()))
            lines = [e.line for e in r.events]
            require(lines == sorted(set(lines)) and 0 not in lines)
            usage = r.model_dump()["usage"]
            for sub, total in [
                ("cached_input_tokens", "input_tokens"),
                ("reasoning_output_tokens", "output_tokens"),
            ]:
                require(usage.get(sub, 0) <= usage.get(total, 0))
        require(not o or r)
        if g:
            require(
                o
                and o.artifact == g.artifact
                and g.run == "grade-" + slot.lower()
                and g.manifest not in seen
            )
            seen.add(g.manifest)
    return b


def slot_view(b: Batch, index: int, arm: str) -> Data:
    c = b.plan.cases[index]
    key = f"{index}-{arm}"
    run = b.runs.get(key)
    status = "NOT_STARTED"
    gaps = []
    value = None
    after = None
    conflict = False
    if run:
        i, r, o, g = run.intent, run.result, run.output, run.receipt
        cli = b.plan.candidate_cli if arm == "B" and b.plan.candidate_cli else b.plan.cli
        for field, expected, actual in [
            ("task", c.task, i.task),
            ("initial", c.initial, i.initial),
            ("verifier", c.verifier, i.verifier),
            ("prompt", c.prompts["A" if arm == "A" else "B"], i.prompt),
            ("cli", cli, i.cli),
        ]:
            if expected != actual:
                gaps.append(field)
        if g and (c.positive.image != g.image or g.checks.keys() != c.positive.checks.keys()):
            gaps.append("receipt")
        if r:
            edits = [e.line for e in r.events if e.kind == "file_change"]
            if edits:
                after = [
                    e.line
                    for e in r.events
                    if e.kind == "command_execution" and e.exit == 0 and e.line > max(edits)
                ]
        if gaps:
            status = "MISMATCH"
        elif not r:
            status = "UNRESOLVED"
        elif r.state != "completed":
            status = r.state
        elif r.exit != 0 or r.turns != 1 or not g or not o:
            status = "NOT_VERIFIED"
        else:
            value = int(o.protected and all(g.checks.values()))
            status = "PASS" if value else "FAIL"
            conflict = not value and r.claim == "PASS"
    failures = []
    if run and run.receipt and value is not None:
        failures = [name for name, ok in run.receipt.checks.items() if not ok]
        if run.output and not run.output.protected:
            failures.append("@protected")
    return dict(
        failed=failures,
        slot=key,
        status=status,
        value=value,
        gaps=gaps,
        conflict=conflict,
        after=after,
        run=run.model_dump() if run else None,
    )


def ledger(rows: list[Data]) -> Data:
    """One CLI dispatch per intent. Never infer model sends from command events."""
    unique: dict[str, Data] = {}
    for row in rows:
        if row["run"]:
            key = digest(row["run"]["intent"])
            require(key not in unique or unique[key] == row["run"])
            unique[key] = row["run"]
    times = []
    costs: Counter[str] = Counter()
    usage: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    for run in unique.values():
        r = run["result"] or {}
        if "ms" in r:
            times.append(r["ms"])
        else:
            missing["ms"] += 1
        if r.get("cost"):
            m = r["cost"]
            costs["/".join((m["basis"], m["unit"], m["tariff"]))] += m["micros"]
        else:
            missing["cost"] += 1
        for k in (
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "reasoning_output_tokens",
            "provider_requests",
        ):
            v = r.get(k) if k == "provider_requests" else r.get("usage", {}).get(k)
            if v is None:
                missing[k] += 1
            else:
                usage[k] += v
    times.sort()
    return dict(
        attempts=len(unique),
        usage=dict(usage),
        costs=dict(costs),
        missing=dict(missing),
        ms=sum(times) if times else None,
        p50=times[ceil(0.5 * len(times)) - 1] if times else None,
        p95=times[ceil(0.95 * len(times)) - 1] if times else None,
    )


def summary(rows: list[Data]) -> Data:
    w = sum(x["value"] == 1 for x in rows)
    f = sum(x["value"] == 0 for x in rows)
    counts = Counter(x["status"] for x in rows)
    claims = Counter(x["run"]["result"]["claim"] for x in rows if x["run"] and x["run"]["result"])
    receipts = sum(claims.values())
    evaluated_pass = sum(
        row["value"] is not None and row["run"]["result"]["claim"] == "PASS" for row in rows
    )
    bill = ledger(rows)
    return dict(
        P=len(rows),
        # An intent precedes process creation. Without an exit record even startup is unknown.
        S=receipts if receipts == bill["attempts"] else None,
        results=receipts,
        start_unknown=bill["attempts"] - receipts,
        evaluated_pass_claims=evaluated_pass,
        pending_pass_claims=claims["PASS"] - evaluated_pass,
        E=w + f,
        W=w,
        F=f,
        effective=w / (w + f) if w + f else None,
        delivery=w / len(rows),
        states=dict(counts),
        claims=dict(claims),
        conflicts=sum(x["conflict"] for x in rows),
        **bill,
        per_success={k: v / w for k, v in bill["costs"].items()}
        if w
        and len(rows) == sum(claims.values())
        and not bill["missing"].get("cost")
        and len(bill["costs"]) == 1
        else None,
    )


Source = Literal["upload", "pinned_example", "local_receipts"]


def compare(data: Data, *, source: Source = "upload") -> Data:
    b = validate(data)
    pairs = []
    rows: dict[str, list[Data]] = {"A": [], "B": []}
    low = high = 0
    matched: Counter[str] = Counter()
    # This property belongs to the caller, never to a user-supplied JSON record.
    pinned = source == "pinned_example"
    for idx, c in enumerate(b.plan.cases):
        a, z = [slot_view(b, idx, s) for s in rows]
        rows["A"].append(a)
        rows["B"].append(z)
        left, right = a["value"], z["value"]
        low += (right or 0) - (left if left is not None else 1)
        high += (right if right is not None else 1) - (left or 0)
        change = "missing"
        risks = []
        gaps = a["gaps"] + z["gaps"]
        eligibility = "BLOCKED"
        if left is not None and right is not None:
            change = [["bothFail", "rescue"], ["regression", "bothPass"]][left][right]
            for field in ("model", "environment"):
                x, y = [r["run"]["result"][field] for r in (a, z)]
                if (
                    not x
                    or not y
                    or any(
                        v.strip().lower() in ("", "unknown", "n/a", "unverified") for v in (x, y)
                    )
                ):
                    gaps.append(field)
                elif x != y:
                    gaps.append(field + "_drift")
            eligibility = (
                "BLOCKED"
                if any(g.endswith("_drift") for g in gaps)
                else "PARTIAL"
                if gaps
                else "COMPARABLE"
            )
            if eligibility == "COMPARABLE":
                matched[change] += 1
        else:
            gaps.extend(x["status"] for x in (a, z) if x["value"] is None)
        if not pinned:
            gaps.append("unverified_source" if source == "upload" else "unverified_route")
            eligibility = "BLOCKED"
        if right is not None:
            if not z["run"]["output"]["protected"]:
                risks.append("protected-files")
            for k, v in z["run"]["receipt"]["checks"].items():
                if not v and (
                    c.negative.checks[k] or (left is not None and a["run"]["receipt"]["checks"][k])
                ):
                    risks.append(k)
        pairs.append(
            dict(
                case=c.model_dump(),
                A=a,
                B=z,
                change=change,
                risks=risks,
                gaps=sorted(set(gaps)),
                eligibility=eligibility,
            )
        )
    n = len(pairs)
    formal = matched if pinned else Counter()
    total = formal.total()
    count = matched.total()
    decision = (
        "HOLD"
        if any(x["risks"] or x["change"] == "regression" for x in pairs)
        else "RECONCILE"
        if any(x["eligibility"] == "BLOCKED" for x in pairs)
        else "MORE_EVIDENCE"
    )
    arms = {s: summary(v) for s, v in rows.items()}
    costs = None
    x, y = arms["A"], arms["B"]
    complete = x["results"] == y["results"] == n
    workload = {
        k: y["usage"][k] - x["usage"][k]
        if complete and not x["missing"].get(k) and not y["missing"].get(k)
        else None
        for k in (
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "reasoning_output_tokens",
            "provider_requests",
        )
    }
    workload["ms"] = y["ms"] - x["ms"] if complete else None
    if (
        complete
        and len(x["costs"]) == 1
        and x["costs"].keys() == y["costs"].keys()
        and not any(t["missing"].get("cost") for t in (x, y))
    ):
        tariff = next(iter(x["costs"]))
        costs = {tariff: y["costs"][tariff] - x["costs"][tariff]}
    return dict(
        source=source,
        source_authenticated=False,
        simulation=dict(
            matched=count,
            delta=(matched["rescue"] - matched["regression"]) / count if count else None,
            changes=dict(matched),
        ),
        workload_delta=workload,
        cost_delta_micros=costs,
        id=b.id,
        pin=b.pin,
        plan=data["plan"],
        pairs=pairs,
        arms=arms,
        physical=ledger(rows["A"] + rows["B"]),
        formal=dict(formal),
        eligible=total,
        decision=decision,
        delta=(formal["rescue"] - formal["regression"]) / total if total else None,
        bounds=[low / n, high / n],
        observed=dict(Counter(x["change"] for x in pairs)),
    )


def compare_regrade(before: Data, after: Data) -> Data:
    """A rerun of the verifier must keep the exact original subject per slot."""
    a, b = validate(before), validate(after)
    require(a.pin == b.pin and a.runs.keys() == b.runs.keys() and a.runs)
    for report in (compare(before), compare(after)):
        require(
            all(
                row[arm]["value"] is not None
                for row in report["pairs"]
                for arm in "AB"
                if row[arm]["run"]
            )
        )
    old = {x.receipt.manifest for x in a.runs.values() if x.receipt}
    changes = []
    for slot, x in a.runs.items():
        y = b.runs[slot]
        require(
            x.model_dump(exclude={"receipt"}) == y.model_dump(exclude={"receipt"}),
            "REGRADE_ARTIFACT_MISMATCH",
        )
        g, h = x.receipt, y.receipt
        if not g or not h:
            raise ValueError("MISSING_RECEIPT")
        require(h.manifest not in old, "RECEIPT_REUSED")
        require(g.image == h.image and g.checks.keys() == h.checks.keys())
        for k, v in g.checks.items():
            if v != h.checks[k]:
                changes.append(dict(slot=slot, check=k, before=v, after=h.checks[k]))
    return dict(
        before=a.id,
        after=b.id,
        receipts_repeated=len(old),
        checks_repeated=sum(len(x.receipt.checks) for x in a.runs.values() if x.receipt),
        new_agent_samples=0,
        changes=changes,
        decision="HOLD" if changes else "UNCHANGED",
    )


def review(data: Data, *, source: Source = "upload") -> Data:
    """Compare one batch, or follow pinned check identities across a chain of batches."""
    if "history" not in data:
        return compare(data, source=source)
    history = data["history"]
    require(set(data) == {"history"} and isinstance(history, list) and 2 <= len(history) <= 12)
    require(all(isinstance(b, dict) for b in history))
    reports = [compare(b, source=source) for b in history]
    seen: set[str] = set()
    state: dict[tuple[str, str, str], str] = {}
    changes = []
    for idx, report in enumerate(reports):
        plan = report["plan"]
        if idx:
            prev = reports[idx - 1]
            require(plan.get("parent") == prev["id"] and plan["suite"] == prev["plan"]["suite"])
            require(
                plan["origins"] == prev["plan"]["origins"]
                and len(report["pairs"]) == len(prev["pairs"])
            )
        for j, pair in enumerate(report["pairs"]):
            case = pair["case"]
            if idx:
                old = prev["pairs"][j]["case"]
                require(all(old[k] == case[k] for k in ("task", "key", "initial", "verifier")))
                for control in ("negative", "positive"):
                    require(
                        all(
                            old[control][k] == case[control][k]
                            for k in ("image", "checks", "artifact")
                        )
                    )
            for arm in "AB":
                row = pair[arm]
                run = row["run"]
                if run and run["receipt"]:
                    pin = run["receipt"]["manifest"]
                    require(pin not in seen, "RECEIPT_REUSED")
                    seen.add(pin)
                if idx and run:
                    earlier = prev["pairs"][j][arm]["run"]
                    if earlier and earlier["result"]:
                        require(
                            datetime.fromisoformat(run["intent"]["started"])
                            > datetime.fromisoformat(earlier["result"]["finished"])
                        )
                checks: dict[str, bool | None] = {k: None for k in case["negative"]["checks"]}
                checks["@protected"] = None
                checks["@claim"] = None
                if row["value"] is not None:
                    checks.update(run["receipt"]["checks"])
                    checks["@protected"] = run["output"]["protected"]
                    # Silence never closes an earlier completion conflict.
                    if run["result"]["claim"] == "PASS":
                        checks["@claim"] = not row["conflict"]
                for key, ok in checks.items():
                    identity = (case["key"], arm, key)
                    last = state.get(identity)
                    if ok is None:
                        event = "unverified"
                    elif not ok:
                        event = {
                            "open": "persistent",
                            "clear": "regression",
                            "recovered": "recurrence",
                        }.get(last or "", "first_failure")
                        state[identity] = "open"
                    else:
                        event = "recovery" if last == "open" else "stable"
                        state[identity] = "recovered" if last in ("open", "recovered") else "clear"
                    if idx and event != "stable":
                        changes.append(
                            dict(
                                batch=plan["batch"],
                                id=report["id"],
                                case=case["key"],
                                arm=arm,
                                check=key,
                                event=event,
                            )
                        )
    current = reports[-1]
    current["tracking"] = changes
    current["history"] = [
        dict(id=r["id"], batch=r["plan"]["batch"], arms=r["arms"], pin=r["pin"]) for r in reports
    ]
    if any(
        c["id"] == current["id"] and c["event"] in ("regression", "recurrence") for c in changes
    ):
        current["decision"] = "HOLD"
    return current

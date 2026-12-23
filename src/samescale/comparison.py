"""Frozen trial records. Digests bind records, never confer provenance."""

from datetime import datetime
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

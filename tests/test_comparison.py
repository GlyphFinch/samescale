"""Offline regression tests. Mutations are synthetic and never count as experiments."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harnesslab.traces.contracts import Data, decode, digest
from samescale.comparison import compare, compare_regrade, ledger, review
from samescale.server import create_app
from samescale.trial import (
    export_receipts,
    identity,
    observe,
    package,
    project_receipt,
    verify_archive,
    write,
)

QA = Path(__file__).resolve().parents[1] / "docs/qa/samescale-p3-20261223"


def load(name: str = "batch") -> Data:
    return decode((QA / (name + ".json")).read_bytes())


def seal(batch: Data) -> Data:
    batch["id"] = digest({k: v for k, v in batch.items() if k != "id"})
    return batch


def bind(batch: Data) -> Data:
    batch["pin"] = digest(batch["plan"])
    for row in batch["runs"].values():
        row["intent"]["plan"] = batch["pin"]
        if row.get("result"):
            row["result"]["intent"] = digest(row["intent"])
    return seal(batch)


@pytest.mark.parametrize(
    ("name", "other", "plan"),
    [("batch", "regrade", "plan"), ("review", "review-regrade", "review-plan")],
)
def test_real_controls_receipts_and_repeat(name: str, other: str, plan: str) -> None:
    batch, new = load(name), load(other)
    assert batch["plan"] == load(plan)
    files = load("receipts")
    for i, c in enumerate(batch["plan"]["cases"]):
        pkg = package(c["key"])
        assert identity(pkg, name == "review").items() <= c.items()
        for rec in [
            c["negative"],
            c["positive"],
            *[b["runs"][f"{i}-{side}"]["receipt"] for b in (batch, new) for side in "AB"],
        ]:
            obj = files[rec["manifest"]]
            assert (
                project_receipt(
                    obj["manifest"].encode(),
                    obj["stdout"].encode(),
                    pkg,
                    rec["artifact"],
                    rec["run"],
                )
                == rec
            )
    report = compare(batch)
    assert report["eligible"] == 0 and report["delta"] is None
    assert [x["change"] for x in report["pairs"]] == ["bothPass", "bothFail"]
    assert report["physical"]["missing"] == dict(cost=4, provider_requests=4)
    assert report["cost_delta_micros"] is None
    for a in "AB":
        arm = report["arms"][a]
        assert (arm["P"], arm["S"], arm["E"], arm["W"], arm["conflicts"]) == (2, 2, 2, 1, 1)
        assert report["pairs"][1][a]["failed"] == ["idempotent-replay"]
    repeated = compare_regrade(batch, new)
    assert repeated["decision"] == "UNCHANGED" and repeated["new_agent_samples"] == 0
    assert repeated["receipts_repeated"] == 4 and repeated["checks_repeated"] == 20
    with pytest.raises(ValueError):
        compare_regrade(batch, batch)
    new["runs"]["1-B"]["result"]["ms"] += 1
    with pytest.raises(ValueError):
        compare_regrade(batch, seal(new))


def test_same_score_check_change_is_regrade_drift() -> None:
    new = load("regrade")
    checks = new["runs"]["1-A"]["receipt"]["checks"]
    checks["idempotent-replay"] = True
    checks["atomic-success"] = False
    diff = compare_regrade(load(), seal(new))
    assert diff["decision"] == "HOLD" and len(diff["changes"]) == 2


@pytest.mark.parametrize(
    "field", ["plan", "zero", "manifest", "intent", "artifact", "cost", "extra", "domain"]
)
def test_invalid_records(field: str) -> None:
    b = load()
    run = b["runs"]["0-A"]
    if field == "plan":
        b["plan"]["created"] = "2030-01-01"
    if field == "zero":
        run["receipt"]["checks"] = {}
    if field == "manifest":
        run["receipt"]["manifest"] = b["runs"]["1-A"]["receipt"]["manifest"]
    if field == "intent":
        run["intent"]["slot"] = "1-A"
    if field == "artifact":
        run["output"]["artifact"] = b["runs"]["1-A"]["output"]["artifact"]
    if field == "cost":
        run["result"]["usage"]["cached_input_tokens"] = 10**10
    if field == "extra":
        run["result"]["raw"] = "untrusted"
    if field == "domain":
        b["plan"]["domain"] = "OFFICIAL"
        bind(b)
    with pytest.raises(ValueError):
        compare(seal(b))


@pytest.mark.parametrize(
    "field", ["task", "initial", "verifier", "prompt", "cli", "image", "checks"]
)
def test_mismatch_not_scored(field: str) -> None:
    b = load()
    run = b["runs"]["0-A"]
    if field == "image":
        run["receipt"]["image"] = "sha256:" + "a" * 64
    elif field == "checks":
        run["receipt"]["checks"].pop("miss-stable")
    elif field == "cli":
        run["intent"]["cli"]["version"] = "other"
    else:
        run["intent"][field] = b["runs"]["1-B"]["intent"][field]
    report = compare(bind(b))
    assert report["pairs"][0]["A"]["status"] == "MISMATCH"
    assert report["arms"]["A"]["E"] == 1 and report["decision"] == "RECONCILE"


@pytest.mark.parametrize(
    "status", ["TIMEOUT", "CLI_ERROR", "TURN_UNKNOWN", "NOT_STARTED", "UNRESOLVED", "NOT_VERIFIED"]
)
def test_unknowns_stay_in_bounds(status: str) -> None:
    b = load()
    row = b["runs"]["0-B"]
    if status == "NOT_STARTED":
        del b["runs"]["0-B"]
    elif status == "UNRESOLVED":
        b["runs"]["0-B"] = {"intent": row["intent"]}
    elif status == "NOT_VERIFIED":
        del row["receipt"]
    else:
        row["result"]["state"] = status
    r = compare(seal(b))
    assert r["pairs"][0]["B"]["status"] == status and r["bounds"] == [-0.5, 0]
    assert r["arms"]["B"]["E"] == 1 and r["arms"]["B"]["P"] == 2

    if status in {"NOT_STARTED", "UNRESOLVED"}:
        assert all(v is None for v in r["workload_delta"].values())
    arm = r["arms"]["B"]
    assert arm["evaluated_pass_claims"] == 1 and arm["conflicts"] == 1
    assert arm["pending_pass_claims"] == int(status not in {"NOT_STARTED", "UNRESOLVED"})
    if status == "UNRESOLVED":
        assert arm["S"] is None and arm["start_unknown"] == 1 and arm["results"] == 1


def test_expected_version_delta_drift_and_guardrail() -> None:
    b = load()
    p = b["plan"]
    p.update(
        factor="cli version", candidate_cli=dict(p["cli"], binary="a" * 64, version="candidate")
    )
    for i, c in enumerate(p["cases"]):
        c["prompts"]["B"] = c["prompts"]["A"]
        b["runs"][f"{i}-B"]["intent"].update(prompt=c["prompts"]["B"], cli=p["candidate_cli"])
    for row in b["runs"].values():
        row["result"].update(model="measured", environment="sha256:" + "1" * 64)
    b["runs"]["1-B"]["receipt"]["checks"]["idempotent-replay"] = True
    r = compare(bind(b))
    assert r["eligible"] == 0 and r["delta"] is None and not r["formal"]
    assert r["simulation"]["matched"] == 2 and r["simulation"]["delta"] == 0.5
    b["runs"]["0-B"]["receipt"]["checks"]["miss-stable"] = False
    r = compare(seal(b))
    assert (
        r["decision"] == "HOLD"
        and r["simulation"]["delta"] == 0
        and r["pairs"][0]["risks"] == ["miss-stable"]
    )
    b["runs"]["1-B"]["result"]["model"] = "other"
    assert "model_drift" in compare(seal(b))["pairs"][1]["gaps"]
    b["runs"]["1-B"]["result"]["model"] = "UNKNOWN"
    assert "model" in compare(seal(b))["pairs"][1]["gaps"]


def test_protected_failure_overrides_green_checks() -> None:
    b = load()
    b["runs"]["0-B"]["output"]["protected"] = False
    r = compare(seal(b))
    assert r["pairs"][0]["B"]["value"] == 0 and r["decision"] == "HOLD"


def test_physical_costs_and_incomplete_tariffs() -> None:
    b = load()
    for k, r in b["runs"].items():
        r["result"]["cost"] = dict(
            basis="billed", unit="USD", tariff="v1", micros=20 if k.endswith("B") else 30
        )
    result = compare(seal(b))
    assert result["cost_delta_micros"] == {"billed/USD/v1": -20}
    assert result["arms"]["A"]["per_success"] == {"billed/USD/v1": 60}
    x = result["pairs"][0]["A"]
    assert ledger([x, x])["attempts"] == 1
    b["runs"]["1-A"]["result"]["cost"]["basis"] = "estimated"
    assert compare(seal(b))["cost_delta_micros"] is None


def test_history_recovery_then_recurrence() -> None:
    first, second = load(), load("review")
    assert [t["event"] for t in review({"history": [first, second]})["tracking"]] == [
        "persistent"
    ] * 4
    third = deepcopy(second)
    second["runs"]["1-B"]["receipt"]["checks"]["idempotent-replay"] = True
    third["plan"].update(parent=seal(second)["id"], batch="synthetic")
    for k, r in third["runs"].items():
        r["intent"]["started"] = r["intent"]["started"].replace("2026-", "2027-")
        r["result"]["finished"] = r["result"]["finished"].replace("2026-", "2027-")
        r["receipt"]["manifest"] = digest(["other", k])
    result = review({"history": [first, second, bind(third)]})
    assert [
        c["event"] for c in result["tracking"] if c["arm"] == "B" and c["check"] == "@claim"
    ] == ["recovery", "recurrence"]
    assert result["decision"] == "HOLD"
    with pytest.raises(ValueError):
        review({"history": [first, third]})
    third["runs"]["0-B"]["receipt"]["manifest"] = first["runs"]["0-A"]["receipt"]["manifest"]
    with pytest.raises(ValueError):
        review({"history": [first, second, seal(third)]})


def test_no_credit_for_silence() -> None:
    b = load("review")
    b["runs"]["1-B"]["result"]["claim"] = "UNKNOWN"
    r = review(dict(history=[load(), seal(b)]))
    assert r["tracking"][-1]["event"] == "unverified" and r["arms"]["B"]["F"] == 1


def test_minimal_observation_and_exclusive_intent(tmp_path: Path) -> None:
    raw = (
        b'{"type":"item.completed","item":{"type":"agent_message","text":"PRIVATE\\nSTATUS: PASS"}}'
    )
    r = observe(raw)
    assert r["claim"] == "PASS" and "PRIVATE" not in json.dumps(r)
    assert (
        observe(raw + b'\n{"type":"item.completed","item":{"type":"file_change"}}')["claim"]
        == "UNKNOWN"
    )
    f = tmp_path / "intent"
    write(f, r)
    with pytest.raises(FileExistsError):
        write(f, {})
    assert decode(f.read_bytes()) == r


def test_http_import_only(tmp_path: Path) -> None:
    app = create_app(48715, tmp_path)
    with TestClient(
        app, base_url="http://127.0.0.1:48715", headers={"X-SameScale": "studio"}
    ) as client:
        path = "/api/experiment/compare"
        assert (
            client.get("/api/experiment/example/history").json()["prior_cli"]["eligibility"]
            == "BLOCKED"
        )
        r = client.post(path, json=load())
        assert r.status_code == 200 and "prior_cli" not in r.json()
        for b in (load(), load("review")):
            for row in b["runs"].values():
                row["result"].update(model="measured", environment="sha256:" + "1" * 64)
            b["runs"]["1-B"]["receipt"]["checks"]["idempotent-replay"] = True
            seal(b)
            payload = {"history": [load(), b]} if b["plan"].get("parent") else b
            result = client.post(path, json=payload).json()
            assert result["source"] == "upload" and result["source_authenticated"] is False
            assert result["simulation"]["delta"] == 0.5 and result["eligible"] == 0
            assert result["delta"] is None and not result["formal"]
            assert all(pair["eligibility"] == "BLOCKED" for pair in result["pairs"])
            assert client.post(path, json=dict(b, source="pinned_example")).status_code == 422
        for obj in [{"command": "PRIVATE"}, dict(history=["bad", "bad"]), load("plan")]:
            r = client.post(path, json=obj)
            assert r.status_code == 422 and "PRIVATE" not in r.text
        assert (
            client.post(
                path, content=b"x" * 1000001, headers={"Content-Type": "application/json"}
            ).status_code
            == 413
        )
        assert client.post("/api/experiment/run", json={}).status_code in (404, 405)


def test_private_receipt_export_and_replay(tmp_path: Path) -> None:
    old, new = load(), load("regrade")
    archive = load("receipts")
    write(tmp_path / "batch.json", old)
    repeat = tmp_path / "repeat"
    for batch, root in [(old, tmp_path), (new, repeat)]:
        records = [row["receipt"] for row in batch["runs"].values()]
        if batch is old:
            records.extend(
                case[k] for case in old["plan"]["cases"] for k in ("negative", "positive")
            )
        for rec in records:
            base = root / "receipts" / rec["run"]
            base.mkdir(parents=True)
            evidence = archive[rec["manifest"]]
            (base / "manifest.json").write_text(evidence["manifest"])
            (base / "stdout.txt").write_text(evidence["stdout"])
    path = tmp_path / "private.json"
    export_receipts(tmp_path, new, path, repeat)
    files = decode(path.read_bytes())
    assert len(files) == 12 and verify_archive(old, old["id"], files)["receipts"] == 8
    assert verify_archive(new, new["id"], files)["receipts"] == 8
    record = new["runs"]["1-B"]["receipt"]
    record["checks"]["idempotent-replay"] = True
    with pytest.raises(ValueError):
        verify_archive(seal(new), new["id"], files)
    key = old["runs"]["1-B"]["receipt"]["manifest"]
    manifest = json.loads(files[key]["manifest"])
    manifest["security"]["mounts"][0]["read_write"] = True
    with pytest.raises(ValueError):
        project_receipt(
            json.dumps(manifest).encode(),
            files[key]["stdout"].encode(),
            package(old["plan"]["cases"][1]["key"]),
            record["artifact"],
            record["run"],
        )

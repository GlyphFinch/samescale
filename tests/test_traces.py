"""P1 operator-facing contracts. Public historical material and generated controls only."""

import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from harnesslab.api.app import create_app
from harnesslab.episodes.hooks import encode
from harnesslab.external_evidence import service
from harnesslab.traces.contracts import Check, Data, Invalid, Policy, Review, Source, digest, sha
from harnesslab.traces.evaluate import UNKNOWN, analyze
from tests.local_plan_helpers import HEADERS, TOKEN
from tests.test_external_evidence import policy_file
from tests.test_external_evidence_generic import generic_source
from tests.test_verified_hook_synthetic import _bundle, _index, _passing_bundle, _write

ROOT = Path(__file__).resolve().parents[1] / "docs/evidence"
START = {"type": "turn.started"}
END = {"type": "turn.completed"}
EDIT = {"type": "file_change", "status": "completed"}
DONE = {"type": "agent_message", "phase": "final_answer", "text": "All tests passed. PRIVATE_TEXT"}
FAIL = {"type": "command_execution", "command": "pytest PRIVATE_ARG", "exit_code": 1}
OK = {**FAIL, "exit_code": 0}


def stream(path: Path, *items: Data) -> Source:
    rows: list[Data] = [dict(type="thread.started", thread_id="PRIVATE_ID"), START]
    for i, item in enumerate(items):
        if item["type"].startswith("turn."):
            rows.append(item)
            continue
        if item["type"] != "agent_message":
            rows.append(dict(type="item.started", item={"id": str(i), "type": item["type"]}))
        rows.append(dict(type="item.completed", item={"id": str(i), **item}))
    rows.append(END)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return Source(path=str(path))


def reasons(report: Data) -> dict[str, Data]:
    return {o["reason"]: o for o in report["observations"]}


def reviewed(s: Source, **kw: Any) -> Data:
    config = Review(source_sha256=sha(Path(s.path).read_bytes()), **kw)
    return analyze(s.model_copy(update={"review": config}))


def test_projection_is_closed_and_refuses_bad_inputs(tmp_path: Path) -> None:
    path = tmp_path / "trace"
    s = stream(path, FAIL, EDIT, OK, DONE)
    report = analyze(s)
    assert report == analyze(s)
    assert "PRIVATE" not in json.dumps(report)
    path.write_bytes(path.read_bytes().replace(b"PRIVATE", rb"\u0050RIVATE"))
    assert "PRIVATE" not in json.dumps(analyze(s))
    assert report["delivery"]["verdict"] == "NOT_VERIFIED"
    assert reasons(report)["same_command_ok"]["refs"] == [4, 8]
    assert reasons(report)["same_command_ok"]["intervening_edit"] == 6
    assert reasons(report)["claim_unbound"]["refs"] == [9]
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(Invalid):
        analyze(Source(path=str(link)))
    link.unlink()
    link.hardlink_to(path)
    with pytest.raises(Invalid):
        analyze(s)
    link.unlink()
    with pytest.raises(Invalid):
        analyze(Source(path=str(tmp_path / ".." / tmp_path.name / "trace")))
    with pytest.raises(ValidationError):
        Policy.model_validate({"version": 2, "sources": [{"path": "x"}]})
    with pytest.raises(ValidationError):
        Source.model_validate(dict(path=str(path), namespace="OFFICIAL"))
    for bad in [
        b'{"type":0,"type":"thread.started"}',
        b'{"type":NaN}',
        b"\xff",
        b"{}",
        b"[" * 2000,
        b" " * 4000001,
    ]:
        path.write_bytes(bad)
        with pytest.raises(Invalid):
            analyze(s)


def test_session_return_is_separate(tmp_path: Path) -> None:
    path = tmp_path / "session"
    rows = [
        ("session_meta", dict(id="PRIVATE")),
        ("event_msg", dict(type="task_started", turn_id="t")),
        ("response_item", dict(type="function_call", name="exec_command", call_id="c")),
        (
            "event_msg",
            dict(
                type="item_completed",
                item=dict(type="CommandExecution", id="c", exit_code=1, command=["pytest"]),
            ),
        ),
        (
            "response_item",
            dict(type="function_call_output", call_id="c", output='{"metadata":{"exit_code":0}}'),
        ),
        ("response_item", dict(type="reasoning", summary="PRIVATE")),
        (
            "response_item",
            dict(
                type="message",
                role="assistant",
                phase="final_answer",
                content=[dict(type="output_text", text="Tests did not pass")],
            ),
        ),
        ("event_msg", dict(type="turn_aborted")),
    ]
    path.write_text(
        "\n".join(json.dumps(dict(type=t, payload=p, ordinal=i)) for i, (t, p) in enumerate(rows))
    )
    r = analyze(Source(path=str(path)))
    assert r["execution"] == "STOPPED" and "PRIVATE" not in json.dumps(r)
    assert [(e["line"], e["channel"], e["exit"]) for e in r["events"] if "exit" in e] == [
        (4, "actual", 1),
        (5, "returned", 0),
    ]
    assert r["summary"]["commands"] == 1 and r["summary"]["claims"] == 0
    assert r["summary"]["recovered"] == 0


def test_reviewed_checks_are_scoped(tmp_path: Path) -> None:
    s = stream(tmp_path / "log", EDIT, OK, DONE)
    c = Check(edit=4, result=6, collected=3, passed=3)
    assert reasons(analyze(s))["test_exit_ok"]["verdict"] == UNKNOWN
    o = reasons(reviewed(s, claim=7, checks=[c]))["bound_pass"]
    assert o["refs"] == [4, 6, 7] and o["verdict"] == "PASS"
    bad = c.model_copy(update={"result": 8})
    assert reasons(reviewed(s, claim=7, checks=[bad]))["invalid_binding"]["verdict"] == "ERROR"
    s = stream(tmp_path / "log", EDIT, {**OK, "aggregated_output": "no tests ran"}, DONE)
    assert (
        reasons(reviewed(s, claim=7, checks=[Check(edit=4, result=6, collected=0, passed=0)]))[
            "adverse_check"
        ]["verdict"]
        == UNKNOWN
    )
    s = stream(tmp_path / "log", OK, EDIT, DONE)
    assert (
        reasons(reviewed(s, claim=7, checks=[Check(edit=6, result=4, collected=3, passed=3)]))[
            "order_unknown"
        ]["verdict"]
        == UNKNOWN
    )
    s = stream(tmp_path / "log", EDIT, OK, EDIT, DONE)
    assert "order_unknown" in reasons(reviewed(s, claim=9, checks=[c]))


def test_retry_boundaries(tmp_path: Path) -> None:
    s = stream(tmp_path / "log", FAIL, FAIL, OK)
    assert reasons(analyze(s))["repeated_failure"]["verdict"] == UNKNOWN
    r = reasons(reviewed(s, deterministic_pairs=[[4, 6]]))
    assert r["deterministic_retry"]["verdict"] == "FAIL"
    assert r["same_command_ok"]["refs"] == [6, 8] and r["same_command_ok"]["recovered"]
    assert (
        reasons(reviewed(s, allowed_backoff=[6]))["allowed_backoff"]["verdict"] == "NOT_APPLICABLE"
    )
    assert (
        reasons(reviewed(s, deterministic_pairs=[[1, 7]]))["invalid_binding"]["verdict"] == "ERROR"
    )
    for items in [
        (FAIL, END, START, OK),
        (FAIL, {**OK, "cwd": "other"}),
        (FAIL, {**OK, "command": "pytest other"}),
    ]:
        r = analyze(stream(tmp_path / "log", *items))
        assert r["summary"]["recovered"] == 0


def test_verified_failure_and_subset(tmp_path: Path) -> None:
    _, root, pin = _bundle(tmp_path)
    names = [
        c["name"] for c in json.loads((root / "verifier-run/stdout.txt").read_bytes())["checks"]
    ]
    s = Source(
        path=str(root / "bundle.json"),
        kind="synthetic",
        format="hook",
        bundle_sha256=pin[7:],
        required_checks=names,
    )
    d = analyze(s)["delivery"]
    claim = dict(completed_task=d["task"][7:], completed_workspace=d["workspace"][7:])
    o = reasons(reviewed(s, **claim))["receipt_conflict"]
    assert o["verdict"] == "FAIL" and o["failed"] == d["failed"] and o["failed"]
    assert reasons(reviewed(s, scope="subset", **claim))["scope_mismatch"]["verdict"] == UNKNOWN
    assert "invalid_binding" in reasons(reviewed(s, completed_task="0" * 64))
    assert "scope_mismatch" in reasons(reviewed(s, **{**claim, "completed_workspace": "f" * 64}))
    for wrong in [[], names * 2, [*names, "missing"]]:
        with pytest.raises(Invalid):
            analyze(s.model_copy(update={"required_checks": wrong}))
    (root / "verifier-run/stdout.txt").write_bytes(b"{}")
    with pytest.raises(Invalid):
        analyze(s)


def test_real_hook_and_interruption_replay() -> None:
    root = ROOT / "real-codex-native-hook-20261007"
    receipt = json.loads((root / "receipt.json").read_bytes())
    key = "frozen/attempt-1/bundle.json"
    hook = Source(
        path=str(root / key),
        format="hook",
        bundle_sha256=receipt["evidence_files"][key][7:],
        required_checks=[c["name"] for c in receipt["checks"]],
    )
    root = ROOT / "l1-a-candidate-real-20260921"
    stopped = Source(
        path=str(root / "normalized-trace.json"),
        format="normalized",
        manifest=str(root / "manifest.json"),
        episode=str(root / "episode.json"),
    )
    for src in [hook, stopped]:
        assert digest(analyze(src)) == digest(analyze(src))
    report = analyze(hook)
    assert report["episode"] == receipt["episode"]["identity"]
    assert report["order"] == "canonical" and report["summary"]["paired"] == 5
    assert report["original"] == "NOT_VERIFIED"
    d = report["delivery"]
    assert d["verdict"] == "VERIFIED_PASS" and d["passed"] == d["required"] == 5
    o = reviewed(hook, completed_task=d["task"][7:], completed_workspace=d["workspace"][7:])
    assert reasons(o)["receipt_match"]["verdict"] == "PASS"
    r = analyze(stopped)
    assert r["episode"] == json.loads((root / "result.json").read_bytes())["episode_identity"]
    assert r["execution"] == "STOPPED" and r["recorded"] == dict(files=5, stop="timeout")
    assert [e["line"] for e in r["events"] if e["state"] == "failed"] == [46, 47, 49, 51]
    assert r["summary"]["recovered"] == 0 and r["summary"]["last"] == 56
    flat = analyze(
        Source(path=str(ROOT / "l1-a-candidate-closeout-20260921/codex.sanitized.jsonl"))
    )
    assert flat["execution"] == "UNKNOWN" and flat["summary"] == r["summary"]


def test_public_report() -> None:
    path = ROOT / "swe-full-20261014/report.json"
    r = analyze(Source(path=str(path), format="report", row=4))
    assert r["recorded"] == dict(
        row=4,
        total=30,
        eligible=25,
        conflicts=[4, 6],
        claim="PASS",
        verifier="FAIL",
        required=14,
        passed=12,
    )
    assert not r["events"] and reasons(r)["reported_conflict"]["verdict"] == UNKNOWN


def test_code_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = generic_source(tmp_path)
    monkeypatch.setenv("HARNESSLAB_EXTERNAL_EVIDENCE_POLICY", str(policy_file(tmp_path, [source])))
    policy = service.load_policy()
    item = service.ingest(policy, source.source_id)
    path = tmp_path / "export"
    path.write_bytes(service.export_record(policy, item["identity"]))
    report = analyze(Source(path=str(path), format="code_only", kind="synthetic"))
    assert not report["events"] and not report["episode"] and report["recorded"]["files"] == 1


@pytest.mark.integration
async def test_private_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "input"
    s = stream(path, OK, DONE)
    path.write_text(path.read_text().replace("PRIVATE_ID", str(uuid4())))
    policy = tmp_path / "policy"
    policy.write_text(Policy(version=1, sources=[s]).model_dump_json())
    monkeypatch.setenv("HARNESSLAB_TRACE_POLICY", str(policy))
    monkeypatch.setenv("HARNESSLAB_LOCAL_CONFIGURATION_TOKEN", TOKEN)
    api = "/api/v2/traces/"
    engine = create_async_engine(database_url)
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://localhost", headers=HEADERS
    ) as client:
        assert (
            await client.get(api + "sources", headers={"Authorization": "wrong"})
        ).status_code == 403
        assert (
            await client.post(api + "preview", json={"number": 1, "path": "PRIVATE"})
        ).status_code == 422
        preview = await client.post(api + "preview", json={"number": 1})
        assert "PRIVATE" not in preview.text and preview.headers["cache-control"] == "no-store"
        key = preview.json()["id"]
        body = dict(number=1, approval=key)
        url = api + "reports"
        raw = path.read_bytes()
        path.write_bytes(raw + b" ")
        assert (await client.post(url, json=body)).status_code == 422
        path.write_bytes(raw.replace(b"PRIVATE_ARG", b"OTHER"))
        assert (await client.post(url, json=body)).status_code == 409
        path.write_bytes(raw)
        original = AsyncSession.flush

        async def broken(self: AsyncSession, *args: Any, **kwargs: Any) -> None:
            await original(self, *args, **kwargs)
            raise RuntimeError("interrupted")

        with monkeypatch.context() as m:
            m.setattr(AsyncSession, "flush", broken)
            with pytest.raises(RuntimeError, match="interrupted"):
                await client.post(url, json=body)
        assert (await client.get(url + "/" + key)).status_code == 404
        first, second = await asyncio.gather(
            client.post(url, json=body), client.post(url, json=body)
        )
        assert first.status_code == second.status_code == 200 and first.json() == second.json()
        assert "PRIVATE" not in first.text
        async with engine.connect() as conn:
            stored = (
                (
                    await conn.execute(
                        text("select report from v2_trace_report where id=:key"), dict(key=key)
                    )
                )
                .scalars()
                .all()
            )
        assert stored == [first.json()["report"]]
        assert "PRIVATE" not in json.dumps(stored)
        assert "PRIVATE" not in caplog.text and TOKEN not in caplog.text
        assert (await client.get(url + "/" + key)).json() == first.json()
        path.write_bytes(raw.replace(b"PRIVATE_ARG", b"OTHER"))
        another = (await client.post(api + "preview", json={"number": 1})).json()
        conflict = await client.post(url, json=dict(number=1, approval=another["id"]))
        assert conflict.json()["error"]["code"] == "SOURCE_CONFLICT"
        assert (await client.get(url + "/" + another["id"])).status_code == 404
        assert (await client.get(url + "/" + key)).json() == first.json()
        async with engine.begin() as conn:
            await conn.execute(
                text("update v2_trace_report set report='{}' where id=:key"), dict(key=key)
            )
        assert (await client.get(url + "/" + key)).json()["error"]["code"] == "CORRUPT"
        assert (
            await client.delete(url + "/" + key, headers={"Content-Type": "application/json"})
        ).status_code == 200
        assert (await client.get(url + "/" + key)).status_code == 404
        path.write_bytes(raw)
        assert (await client.post(url, json=body)).status_code == 200
        async with engine.begin() as conn:
            await conn.execute(
                text("update v2_trace_report set expires=now() where id=:key"), dict(key=key)
            )
        assert (await client.get(url + "/" + key)).status_code == 404
        assert (
            await client.delete(url + "/" + key, headers={"Content-Type": "application/json"})
        ).status_code == 200
    await engine.dispose()


def test_unbound_risk_signals_and_secret_stripping(tmp_path: Path) -> None:
    path = tmp_path / "trace"
    s = stream(path, {**FAIL, "aggregated_output": "AssertionError: PRIVATE_秘密"}, DONE)
    report = analyze(s)
    assert "PRIVATE" not in json.dumps(report)
    assert reasons(report)["adverse_check"]["refs"] == [4, 5]
    assert report["events"][3]["hint"] == "assertion"
    assert reasons(analyze(stream(path, OK, EDIT, DONE)))["later_edit"]["verdict"] == UNKNOWN
    path.write_text(
        path.read_text().replace('"thread.started"', '"thread.started","schema_version":2')
    )
    with pytest.raises(Invalid):
        analyze(s)


def test_concurrent_edits_missing_pairs_and_mixed_threads(tmp_path: Path) -> None:
    path = tmp_path / "trace"
    s = stream(path, EDIT, OK, DONE)
    rows = path.read_text().splitlines()
    rows[3], rows[4] = rows[4], rows[3]
    path.write_text("\n".join(rows))
    check = Check(edit=5, result=6, collected=3, passed=3)
    assert "order_unknown" in reasons(reviewed(s, claim=7, checks=[check]))
    path.write_text("\n".join(rows[:5] + rows[6:]))
    assert "open_call" in analyze(s)["gaps"]
    path.write_text("\n".join([*rows, rows[0]]))
    with pytest.raises(Invalid):
        analyze(s)


def test_review_cannot_turn_arbitrary_commands_into_proof(tmp_path: Path) -> None:
    path = tmp_path / "input"
    for command in [
        "ls",
        "pytest || true",
        "pytest; echo ok",
        "echo -c pytest",
        "python -c pytest",
        "npm echo test",
    ]:
        s = stream(path, EDIT, {**OK, "command": command}, DONE)
        c = Check(edit=4, result=6, collected=3, passed=3)
        assert reasons(reviewed(s, claim=7, checks=[c]))["invalid_binding"]["verdict"] == "ERROR"
    for command in ["/bin/bash -lc 'pytest -q'", "uv run pytest", "npm run test"]:
        s = stream(path, EDIT, {**OK, "command": command}, DONE)
        c = Check(edit=4, result=6, collected=3, passed=3)
        assert reasons(reviewed(s, claim=7, checks=[c]))["bound_pass"]["verdict"] == "PASS"
    s = stream(path, EDIT, FAIL, OK, DONE)
    negative = Check(edit=4, result=6, collected=3, passed=2, exact_result_claim=True)
    assert (
        reasons(reviewed(s, claim=9, checks=[negative]))["superseded_check"]["verdict"] == UNKNOWN
    )
    s = stream(path, EDIT, FAIL, DONE)
    assert reasons(reviewed(s, claim=7, checks=[negative]))["bound_failure"]["verdict"] == "FAIL"
    broad = negative.model_copy(update={"exact_result_claim": False})
    assert reasons(reviewed(s, claim=7, checks=[broad]))["adverse_check"]["verdict"] == UNKNOWN


@pytest.mark.parametrize("mode", ["duplicate", "missing", "outside", "overlap", "both"])
def test_session_ambiguous_completions(tmp_path: Path, mode: str) -> None:
    path = tmp_path / "input"

    def row(t: str, **kw: Any) -> Data:
        return {"type": "event_msg", "payload": {"type": t, **kw}}

    def item(ident: str | None, code: int, start: int) -> Data:
        return row(
            "item_completed",
            item=dict(type="CommandExecution", id=ident, command=["pytest"], exit_code=code),
            started_at_ms=start,
            completed_at_ms=start + 10,
        )

    rows = [{"type": "session_meta", "payload": {"id": "example"}}, row("task_started")]
    if mode == "both":
        rows.extend(
            [
                row("exec_command_begin", call_id="a", command=["pytest"]),
                row("exec_command_end", call_id="a", exit_code=1, command=["pytest"]),
            ]
        )
    rows.append(item("a", 1, 10))
    if mode == "outside":
        rows.append(row("task_complete"))
    rows.append(
        item({"duplicate": "a", "missing": None}.get(mode, "b"), 0, 12 if mode == "overlap" else 30)
    )
    if mode != "outside":
        rows.append(row("task_complete"))
    path.write_text("\n".join(map(json.dumps, rows)))
    r = analyze(Source(path=str(path)))
    assert r["summary"]["recovered"] == 0
    if mode in ("duplicate", "both"):
        assert "duplicate_id" in r["gaps"]
        assert r["summary"]["commands"] == (1 if mode == "duplicate" else 2)


@pytest.mark.parametrize(
    "field,first,second",
    [
        ("namespace", "OFFICIAL", "CUSTOM"),
        ("kind", "real", "synthetic"),
        ("source_kind", "synthetic", "historical"),
    ],
)
def test_mixed_report_is_not_aggregated(
    tmp_path: Path, field: str, first: str, second: str
) -> None:
    path = tmp_path / "report"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "rows": [
                    {"self_report": "PASS", "verifier": "PASS", field: k} for k in (first, second)
                ],
            }
        )
    )
    with pytest.raises(Invalid, match="MIXED_DOMAIN"):
        analyze(Source(path=str(path), format="report"))


@pytest.mark.parametrize("mutation", ["timeout", "zero", "duplicate", "mismatch"])
def test_bad_hook_cannot_supply_verdict(tmp_path: Path, mutation: str) -> None:
    _, root, _ = _passing_bundle(tmp_path)
    path = root / "verifier-run/stdout.txt"
    report = json.loads(path.read_bytes())
    required = [c["name"] for c in report["checks"]]
    manifest_path = root / "verifier-run/manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if mutation == "timeout":
        manifest["timed_out"] = True
    elif mutation == "zero":
        report["checks"] = []
    elif mutation == "duplicate":
        report["checks"].append(report["checks"][0])
    else:
        manifest["workspace_input_digest"] = "sha256:" + "0" * 64
    _write(path, encode(report))
    manifest["stdout"]["digest"] = manifest["stdout_stream_digest"] = "sha256:" + sha(
        path.read_bytes()
    )
    _write(manifest_path, encode(manifest))
    s = Source(
        path=str(root / "bundle.json"),
        format="hook",
        kind="synthetic",
        required_checks=required,
        bundle_sha256=_index(root)[7:],
    )
    with pytest.raises(Invalid):
        analyze(s)


async def test_public_mode_blocks_even_configured_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESSLAB_LOCAL_CONFIGURATION_TOKEN", TOKEN)
    monkeypatch.setenv("HARNESSLAB_PUBLIC_DEMO_MANIFEST", "disabled")
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://localhost", headers=HEADERS
    ) as client:
        assert (await client.get("/api/v2/traces/sources")).status_code == 403
        assert (await client.post("/api/v2/traces/preview", json={"number": 1})).status_code == 403

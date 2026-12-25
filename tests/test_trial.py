"""Exercise the standalone trial boundary without sending a provider request."""

import argparse
import asyncio
from pathlib import Path

import pytest

from harnesslab.traces.contracts import Data, decode, digest
from samescale import trial

QA = Path(__file__).resolve().parents[1] / "docs/qa/samescale-p3-20261223"


def read(name: str) -> Data:
    return decode((QA / f"{name}.json").read_bytes())


def test_frozen_schedule_before_dispatch() -> None:
    plan = read("plan")
    pin = digest(plan)
    assert trial.assemble(plan, pin, {})["runs"] == {}
    with pytest.raises(ValueError):
        trial.assemble(plan, "0" * 64, {})
    for change in ({"order": sorted(plan["order"])}, {"limits": dict(plan["limits"], retries=1)}):
        altered = dict(plan, **change)
        with pytest.raises(ValueError):
            trial.assemble(altered, digest(altered), {})


def test_receipts_require_pinned_batch_and_original_output() -> None:
    batch, files = read("batch"), read("receipts")
    assert trial.verify_archive(batch, batch["id"], files)["receipts"] == 8
    with pytest.raises(ValueError):
        trial.verify_archive(batch, batch["pin"], files)
    key = batch["plan"]["cases"][0]["negative"]["manifest"]
    files[key]["stdout"] += " "
    with pytest.raises(ValueError):
        trial.verify_archive(batch, batch["id"], files)


def test_timeout_stops_after_first_intent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = read("plan")
    args = argparse.Namespace(candidate=None, pin=digest(plan))
    calls = []

    def timeout(work: Path, prompt: str, command: str) -> Data:
        assert work.is_dir() and prompt and command == "codex"
        assert read_intent()["plan"] == args.pin
        calls.append(command)
        return dict(state="TIMEOUT", ms=180000, usage={})

    def read_intent() -> Data:
        return decode((tmp_path / "0-A.intent.json").read_bytes())

    monkeypatch.setattr(trial, "executable", lambda command: plan["cli"])
    monkeypatch.setattr(trial, "launch", timeout)
    with pytest.raises(SystemExit, match="STOPPED"):
        asyncio.run(trial.execute(tmp_path, plan, args))
    assert decode((tmp_path / "0-A.exit.json").read_bytes())["intent"] == digest(read_intent())
    assert not list(tmp_path.glob("*.grade.json"))
    with pytest.raises(FileExistsError):
        asyncio.run(trial.execute(tmp_path, plan, args))
    assert calls == ["codex"]

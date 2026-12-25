import json
import secrets
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harnesslab.traces.contracts import Data, Invalid, Source, digest
from harnesslab.traces.evaluate import analyze
from samescale.discovery import archive, discover
from samescale.library import Library
from samescale.regression import inputs, verify
from samescale.server import create_app


def trace(name: str, exit_code: int = 1) -> Data:
    raw = [
        dict(type="thread.started", thread_id=name),
        dict(type="turn.started"),
        dict(
            type="item.started",
            item=dict(type="command_execution", id="a", command="pytest hidden"),
        ),
        dict(
            type="item.completed", item=dict(type="command_execution", id="a", exit_code=exit_code)
        ),
        dict(type="turn.completed"),
    ]
    return analyze(Source(path=""), upload=b"\n".join(json.dumps(x).encode() for x in raw))


def test_denominators() -> None:
    records = archive()
    board = discover(records)
    assert discover(dict(reversed(records.items()))) == board
    claim, stream, hook = board["groups"]
    assert claim["hits"] == 2 and claim["unknown"] == 8
    assert claim["matrix"]["clear"]["PASS"] == 20
    assert claim["matrix"]["unknown"] == {"FAIL": 0, "PASS": 3, "UNKNOWN": 5}
    assert [r["row"] for r in claim["rows"][:2]] == [4, 6]
    assert (stream["hits"], stream["count"]) == (1, 4)
    assert stream["rows"][0]["refs"] == [46, 47, 49, 51]
    assert hook["matrix"]["unknown"]["PASS"] == 1
    assert hook["rows"][0]["receipt"]


def test_domains_and_repeated_evidence() -> None:
    a = trace("a")
    r = discover(
        {
            "a": a,
            "b": trace("b"),
            "c": trace("c", 0),
            "d": a,
            "e": trace("e") | {"kind": "synthetic"},
            "x": trace("x") | {"namespace": "OFFICIAL"},
        }
    )
    assert len(r["excluded"]) == 2
    assert [g["hits"] for g in r["groups"]] == [2, 1]
    assert r["groups"][0]["matrix"]["clear"]["UNKNOWN"] == 1
    assert "hidden" not in json.dumps(r)


@pytest.mark.parametrize("state", ["unknown", "zero", "conflict"])
def test_missing_information(state: str) -> None:
    a = trace("a", 0)
    a["events"][3]["state"] = state
    assert discover({"a": a})["groups"][0]["unknown"] == 1


def test_review_and_freeze(tmp_path: Path) -> None:
    home = tmp_path / "library"
    db = Library(home)
    token = secrets.token_hex(24)
    with TestClient(
        create_app(48715, home, token),
        base_url="http://127.0.0.1:48715",
        headers={"X-SameScale": "studio"},
    ) as c:
        path = "/api/issues/private"
        assert c.get(path).status_code == 401
        c.headers["authorization"] = "Bearer " + token
        a, b = trace("a"), trace("b", 0)
        for item in (a, b):
            db.approve(item, digest(item))
        group = c.get(path).json()["groups"][0]
        gid = group["id"]
        req = dict(group=gid, report=digest(a), previous=0, state="reject", category="tool")
        assert c.post(path + "/review", json=req | {"refs": [1]}).status_code == 422
        assert c.post(path + "/review", json=req).status_code == 200
        assert c.post(path + "/review", json=req).status_code == 409
        draft = dict(group=gid, reports=[digest(a)], snapshot=c.get(path).json()["snapshot"])
        assert c.post(path + "/draft", json=draft).status_code == 422
        req.update(previous=1, state="confirm")
        response = c.post(path + "/review", json=req).json()
        assert len(response["groups"][0]["rows"][0]["history"]) == 2
        draft.update(snapshot=response["snapshot"])
        first = c.post(path + "/draft", json=draft).json()
        assert first["cases"][-1]["synthetic"]
        assert c.post(path + "/freeze", json=draft | {"approval": "0" * 64}).status_code == 409
        control = req | dict(report=digest(b), state="control", previous=0)
        response = c.post(path + "/review", json=control).json()
        assert c.post(path + "/freeze", json=draft | {"approval": first["id"]}).status_code == 409
        draft.update(snapshot=response["snapshot"], reports=[digest(a), digest(b)])
        pack = c.post(path + "/draft", json=draft).json()
        assert all(not case["synthetic"] for case in pack["cases"])
        pin = pack["id"]
        for _ in range(2):
            assert c.post(path + "/freeze", json=draft | {"approval": pin}).json() == pack
        assert len(c.get(path).json()["suites"]) == 1
        assert (
            c.post(path + "/review", json=req | {"previous": 2, "state": "dispute"}).status_code
            == 200
        )
        assert c.get(path + "/suite/" + pin).json() == pack
        assert verify(pack, pin)["matches"] == 2
        assert "expected" not in json.dumps(inputs(pack))
        predictions = {
            "suite": pin,
            "results": {x["id"]: deepcopy(x["expected"]) for x in pack["cases"]},
        }
        assert verify(pack, pin, predictions)["status"] == "PASS"
        predictions["results"][pack["cases"][0]["id"]]["refs"] = [100]
        assert verify(pack, pin, predictions)["status"] == "FAIL"
        with pytest.raises(Invalid):
            verify(pack, pin, {"suite": pin, "results": {}})
        with pytest.raises(Invalid):
            verify(pack | {"fresh": 2}, pin)
        db.delete(digest(b))
        assert c.get(path + "/suite/" + pin).status_code == 404
        assert c.get(path).json()["suites"] == []


def test_archive_temp_and_validation(tmp_path: Path) -> None:
    with TestClient(
        create_app(48715, tmp_path / "absent"),
        base_url="http://127.0.0.1:48715",
        headers={"X-SameScale": "studio"},
    ) as c:
        path = "/api/issues/archive"
        assert c.get(path).json()["total"] == 32
        assert c.get("/api/archive/row-6").json()["report"]["recorded"]["row"] == 6
        assert c.get("/api/archive/row-999").status_code == 404
        assert c.post(path + "/review", content=b'{"state":true,"state":true}').status_code == 422
        assert c.post(path + "/review", content=b"x" * 16001).status_code == 413
        assert c.post(path + "/execute").status_code == 404
        assert not (tmp_path / "absent").exists()


def test_shape_count_and_repeat() -> None:
    a = trace("a")
    b = trace("b")
    a["events"].append(a["events"][3] | {"line": 6})
    a["observations"].append(
        {"rule": "R3", "reason": "same_command_ok", "recovered": True, "refs": [4, 7]}
    )
    g = discover({"a": a, "b": b})["groups"][0]
    p = g["patterns"][0]
    assert p["runs"] == {"a": [4, 6], "b": [4]}
    assert (p["count"], p["recovered"], g["hits"]) == (3, 1, 2)


def test_expiry_and_invalid_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from samescale.collection import Decision, Selection, operate, state

    db = Library(tmp_path / "library")
    a = trace("a")
    pin = digest(a)
    created = db.approve(a, pin)["created"]
    with db.transaction() as conn:
        records = {pin: a}
        gid = state(conn, records)["groups"][0]["id"]
        with pytest.raises(Invalid):
            operate(
                conn,
                records,
                Decision(group=gid, report=pin, previous=0, state="abstain", category="tool"),
            )
        board = operate(
            conn,
            records,
            Decision(group=gid, report=pin, previous=0, state="confirm", category="tool"),
        )
        draft = Selection(group=gid, snapshot=board["snapshot"], reports=[pin])
        pack = operate(conn, records, draft)
        operate(conn, records, draft.model_copy(update={"approval": pack["id"]}))
        assert len(state(conn, records)["suites"]) == 1
    monkeypatch.setattr("samescale.library.time.time", lambda: created + 86400 * 30)
    with db.transaction() as conn:
        assert state(conn, {})["suites"] == []
        assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0

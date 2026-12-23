"""SameScale's independent API. No old service, database or user sessions needed."""

import json
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harnesslab.traces.contracts import Invalid, Source, digest
from harnesslab.traces.evaluate import analyze
from samescale.examples import example
from samescale.library import Library
from samescale.server import create_app

URL = "http://127.0.0.1:48715"
CLIENT = {"X-SameScale": "studio"}
FILE = {"Content-Type": "application/octet-stream"}
TOKEN = secrets.token_hex(24)
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RAW = b"""{"type":"thread.started","thread_id":"PRIVATE_ID"}
{"type":"turn.started"}
{"type":"item.started","item":{"type":"command_execution","id":"a","command":"pytest PRIVATE"}}
{"type":"item.completed","item":{"type":"command_execution","id":"a","exit_code":1}}
{"type":"turn.completed"}
"""


def client(root: Path, *, private: bool = False, policy: Path | None = None) -> TestClient:
    app = create_app(48715, root / "data", TOKEN if private else "", policy)
    return TestClient(app, base_url=URL, headers=CLIENT)


def test_start_without_library(tmp_path: Path) -> None:
    with client(tmp_path) as c:
        assert not c.get("/api/info").json()["library"]
        assert c.get("/api/library", headers=AUTH).status_code == 401
        result = c.post("/api/file", headers=FILE, content=RAW)
        assert result.status_code == 200 and "PRIVATE" not in result.text
        assert result.headers["cache-control"] == "no-store"
        report = result.json()
        assert report["id"] == digest(report["report"])
        assert report["report"]["summary"]["first"] == 4
        assert report["report"]["delivery"] == {"verdict": "NOT_VERIFIED"}
        headers = FILE | AUTH | {"X-Approve": report["id"]}
        assert c.post("/api/file", headers=headers, content=RAW).status_code == 401
    assert not (tmp_path / "data").exists()


def test_same_origin_only(tmp_path: Path) -> None:
    with client(tmp_path, private=True) as c:
        for header in (
            {"Origin": "null"},
            {"Origin": "https://example.org"},
            {"Host": "example.org"},
            {"X-SameScale": ""},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert c.get("/api/library", headers=AUTH | header).status_code == 403
        assert c.post("/api/file", content=RAW).status_code == 422
        assert c.get("/api/library").status_code == 401
        assert c.post("/api/registered/1").status_code == 401
        assert c.post("/api/file", headers=FILE, content=b'{"path":"PRIVATE"}').status_code == 422
        assert c.get("/api/examples/secret").status_code == 404
        assert c.get("/openapi.json").status_code == 404
        assert c.get("/api/library", headers=AUTH | {"Origin": URL}).json()["items"] == []


def test_projection_approval_and_deletion(tmp_path: Path) -> None:
    with client(tmp_path, private=True) as c:
        first = c.post("/api/file", headers=FILE, content=RAW).json()
        changed = RAW.replace(b'exit_code":1', b'exit_code":0')
        approval = FILE | AUTH | {"X-Approve": first["id"]}
        assert c.post("/api/file", headers=approval, content=changed).status_code == 409
        assert c.get("/api/library", headers=AUTH).json()["items"] == []
        saved = c.post("/api/file", headers=approval, content=RAW).json()
        assert saved["report"] == first["report"]
        assert saved == c.post("/api/file", headers=approval, content=RAW).json()
        newer = c.post("/api/file", headers=FILE, content=changed).json()
        assert (
            c.post(
                "/api/file", headers=approval | {"X-Approve": newer["id"]}, content=changed
            ).json()["code"]
            == "ORIGIN_CONFLICT"
        )
        assert b"PRIVATE" not in (tmp_path / "data/library.sqlite3").read_bytes()
    with client(tmp_path, private=True) as c:
        url = "/api/library/" + first["id"]
        assert c.get(url, headers=AUTH).json() == saved
        assert c.delete(url).status_code == 401
        assert c.delete(url, headers=AUTH).status_code == 204
        assert c.get(url, headers=AUTH).status_code == 404


def test_registered_preview_rechecks_bytes(tmp_path: Path) -> None:
    path = tmp_path / "PRIVATE_FILE"
    policy = tmp_path / "policy"
    policy.write_text(json.dumps(dict(version=1, sources=[dict(path=str(path))])))
    path.write_bytes(RAW)
    with client(tmp_path, private=True, policy=policy) as c:
        assert "PRIVATE_FILE" not in c.get("/api/library", headers=AUTH).text
        assert c.post("/api/registered/0", headers=AUTH).status_code == 404
        result = c.post("/api/registered/1", headers=AUTH).json()
        assert result["report"] == analyze(Source(path=str(path)))
        path.write_bytes(RAW.replace(b"PRIVATE_ID", b"CHANGED_ID"))
        approved = c.post("/api/registered/1", headers=AUTH | {"X-Approve": result["id"]})
        assert approved.status_code == 409
        policy.unlink()
        assert c.get("/api/library", headers=AUTH).json()["policyError"]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"PRIVATE",
        b'{"type":1,"type":"PRIVATE"}',
        b'{"type":"thread.started","thread_id":"PRIVATE"}\n\n',
        b"x" * 4_000_001,
        b"{}\n" * 50_001,
    ],
)
def test_reject_without_echo(tmp_path: Path, raw: bytes) -> None:
    with client(tmp_path) as c:
        response = c.post("/api/file", content=raw, headers=FILE)
        assert response.status_code in {413, 422} and "PRIVATE" not in response.text


def test_upload_cannot_claim_trusted_policy() -> None:
    with pytest.raises(Invalid, match="INVALID_POLICY"):
        analyze(Source(path="", kind="declared_real"), upload=RAW)


def test_example_contract(tmp_path: Path) -> None:
    with client(tmp_path) as c:
        results = {
            key: c.get("/api/examples/" + key).json()["report"]
            for key in ["lecture", "hook", "sphinx", "sympy"]
        }
    assert results["lecture"]["summary"]["first"] == 46
    assert results["lecture"]["summary"]["recovered"] == 0
    assert results["hook"]["delivery"]["passed"] == results["hook"]["delivery"]["required"] == 5
    assert results["hook"]["original"] == "NOT_VERIFIED"
    assert results["hook"]["order"] == "canonical"
    for key in ("sphinx", "sympy"):
        r = results[key]
        assert not r["events"] and r["delivery"]["verdict"] == "NOT_VERIFIED"
        assert r["observations"][0]["reason"] == "reported_conflict"


def test_damaged_and_expired_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Library(tmp_path)
    report = example("lecture")
    key = digest(report)
    saved = db.approve(report, key)
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE reports SET format='report'")
    with pytest.raises(Invalid, match="DAMAGED"):
        db.get(key)
    monkeypatch.setattr("samescale.library.time.time", lambda: saved["expires"])
    assert db.items() == []
    with pytest.raises(Invalid, match="NOT_FOUND"):
        db.get(key)


def test_concurrent_approvals(tmp_path: Path) -> None:
    db = Library(tmp_path)
    r = analyze(Source(path=""), upload=RAW)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: db.approve(r, digest(r)), range(8)))
    assert len(db.items()) == 1
    assert all(result == results[0] for result in results)


def test_library_requires_private_home(tmp_path: Path) -> None:
    tmp_path.chmod(0o755)
    with pytest.raises(Invalid, match="PRIVATE_DIRECTORY_REQUIRED"):
        Library(tmp_path)


def test_reading_index_outside_evidence(tmp_path: Path) -> None:
    with client(tmp_path, private=True) as c:
        case = c.get("/api/examples/lecture").json()
        assert case["keyLines"][-5:] == [46, 47, 49, 51, 56]
        assert "keyLines" not in case["report"]
        for key in ("hook", "sphinx", "sympy"):
            assert "keyLines" not in c.get("/api/examples/" + key).json()
        first = c.post("/api/file", headers=FILE, content=RAW).json()
        assert first["keyLines"] == [4]
        saved = c.post(
            "/api/file", headers=FILE | AUTH | {"X-Approve": first["id"]}, content=RAW
        ).json()
        assert saved["keyLines"] == first["keyLines"]
        assert c.get("/api/library/" + first["id"], headers=AUTH).json() == saved
        assert b"keyLines" not in (tmp_path / "data/library.sqlite3").read_bytes()

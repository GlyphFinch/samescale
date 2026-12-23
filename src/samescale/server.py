"""One browser origin. No jobs, provider clients, multipart spool or path input."""

import secrets
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from harnesslab.traces.contracts import (
    MAX_BYTES,
    Data,
    Invalid,
    Policy,
    Source,
    decode,
    digest,
    require,
    snapshot,
)
from harnesslab.traces.evaluate import analyze

from .collection import Decision, Selection, initialize, operate, state
from .discovery import archive
from .examples import CASES, ROOT, example
from .library import Library, load
from .reader import reader_view
from .regression import verify


def create_app(
    port: int,
    home: Path,
    secret: str = "",
    policy: Path | None = None,
    assets: Path = ROOT / "studio/dist",
) -> FastAPI:
    require(
        not secret or (len(secret) >= 32 and secret.isascii() and secret.isalnum()),
        "USE_32_OR_MORE_RANDOM_ALPHANUMERIC_CHARACTERS",
    )
    require(not policy or secret, "TOKEN_REQUIRED")
    library = Library(home) if secret else None
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def local(req: Request, call_next: RequestResponseEndpoint) -> Response:
        host = req.headers.get("host", "")
        origin = req.headers.get("origin")
        if (
            host not in {f"127.0.0.1:{port}", f"localhost:{port}"}
            or (origin is not None and origin != f"http://{host}")
            or (
                req.headers.get("sec-fetch-site") == "cross-site"
                and req.url.path.startswith("/api/")
            )
            or (req.url.path.startswith("/api/") and req.headers.get("x-samescale") != "studio")
        ):
            return Response(status_code=403)
        try:
            response = await call_next(req)
        except Exception:
            # Validation and parser exceptions may contain untrusted input.
            response = JSONResponse({"code": "UNAVAILABLE"}, status_code=500)
        response.headers.update(
            {
                "Cache-Control": "no-store"
                if not req.url.path.startswith("/assets/")
                else "private,max-age=86400",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; "
                "style-src 'self' 'unsafe-inline'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            }
        )
        return response

    @app.exception_handler(Invalid)
    async def invalid(req: Request, exc: Invalid) -> Response:
        code = str(exc)
        status = {
            "LOCKED": 401,
            "NOT_FOUND": 404,
            "ORIGIN_CONFLICT": 409,
            "SOURCE_CHANGED": 409,
            "SIZE_LIMIT": 413,
        }.get(code, 422)
        return JSONResponse({"code": code}, status_code=status)

    def unlock(req: Request) -> Library:
        if not library or not secrets.compare_digest(
            req.headers.get("authorization", "").encode(), f"Bearer {secret}".encode()
        ):
            raise Invalid("LOCKED")
        return library

    def sources() -> list[Source]:
        if not policy:
            return []
        try:
            return Policy.model_validate(decode(snapshot(policy, 250000))).sources
        except (ValueError, OSError, RecursionError):
            raise Invalid("INVALID_POLICY") from None

    @app.get("/api/info")
    def info() -> Data:
        return {"library": library is not None}

    @app.get("/api/examples/{key}")
    def show(key: str) -> Data:
        require(key in CASES, "NOT_FOUND")
        report = example(key)
        return reader_view(dict(id=digest(report), report=report))

    @app.get("/api/library")
    def listing(req: Request) -> Data:
        items = unlock(req).items()
        try:
            registered = [
                dict(number=i, format=s.format, kind=s.kind) for i, s in enumerate(sources(), 1)
            ]
        except Invalid:
            return dict(items=items, sources=[], policyError=True)
        return dict(items=items, sources=registered)

    @app.get("/api/library/{key}")
    def read(req: Request, key: str) -> Data:
        return reader_view(unlock(req).get(key))

    @app.delete("/api/library/{key}")
    def discard(req: Request, key: str) -> Response:
        unlock(req).delete(key)
        return Response(status_code=204)

    def process(req: Request, source: Source, raw: bytes | None) -> Data:
        approval = req.headers.get("x-approve")
        if approval is not None:
            db = unlock(req)
            return reader_view(db.approve(analyze(source, upload=raw), approval))
        report = analyze(source, upload=raw)
        return reader_view(dict(id=digest(report), report=report))

    @app.post("/api/registered/{number}")
    def registered(req: Request, number: int) -> Data:
        unlock(req)
        entries = sources()
        require(1 <= number <= len(entries), "NOT_FOUND")
        return process(req, entries[number - 1], None)

    @app.post("/api/file")
    async def upload(req: Request) -> Data:
        require(req.headers.get("content-type") == "application/octet-stream", "INVALID_TYPE")
        buf = bytearray()
        async for chunk in req.stream():
            require(len(buf) + len(chunk) <= MAX_BYTES, "SIZE_LIMIT")
            buf.extend(chunk)
        return await run_in_threadpool(process, req, Source(path=""), bytes(buf))

    memory = sqlite3.connect(":memory:", check_same_thread=False)
    memory.row_factory = sqlite3.Row
    initialize(memory)
    lock = threading.Lock()

    @contextmanager
    def workspace(req: Request, area: str) -> Iterator[tuple[sqlite3.Connection, dict[str, Data]]]:
        if area == "archive":
            with lock, memory:
                yield memory, archive()
        else:
            require(area == "private", "NOT_FOUND")
            with unlock(req).transaction() as db:
                require(
                    db.execute("SELECT count(*) FROM reports").fetchone()[0] <= 100, "SIZE_LIMIT"
                )
                require(
                    (db.execute("SELECT sum(length(payload)) FROM reports").fetchone()[0] or 0)
                    <= 64000000,
                    "SIZE_LIMIT",
                )
                reports = {
                    row["id"]: load(row)["report"] for row in db.execute("SELECT * FROM reports")
                }
                yield db, reports

    @app.get("/api/issues/{area}")
    def dashboard(req: Request, area: str) -> Data:
        with workspace(req, area) as (conn, reports):
            return state(conn, reports)

    @app.get("/api/archive/{key}")
    def original(key: str) -> Data:
        records = archive()
        require(key in records, "NOT_FOUND")
        r = records[key]
        return reader_view(dict(id=digest(r), report=r))

    @app.get("/api/issues/{area}/suite/{key}")
    def frozen(req: Request, area: str, key: str) -> Data:
        with workspace(req, area) as (conn, reports):
            item = conn.execute("SELECT payload FROM suites WHERE id=?", (key,)).fetchone()
            require(item, "NOT_FOUND")
            pack = decode(item["payload"])
            verify(pack, key)
            live = {digest(r) for r in reports.values()}
            require(
                all(c["synthetic"] or c["report"] in live for c in pack["cases"]), "SOURCE_CHANGED"
            )
            return pack

    def apply(req: Request, area: str, op: Decision | Selection) -> Data:
        with workspace(req, area) as (conn, reports):
            return operate(conn, reports, op)

    @app.post("/api/issues/{area}/{action}")
    async def change(req: Request, area: str, action: str) -> Data:
        require(action in ("review", "draft", "freeze"), "NOT_FOUND")
        if area == "private":
            unlock(req)
        buf = bytearray()
        async for part in req.stream():
            require(len(buf) + len(part) <= 16000, "SIZE_LIMIT")
            buf.extend(part)
        try:
            obj = decode(bytes(buf))
            op: Decision | Selection
            if action == "review":
                op = Decision.model_validate(obj)
            else:
                op = Selection.model_validate(obj)
                require((action == "freeze") == bool(op.approval))
        except (ValueError, RecursionError):
            raise Invalid("INVALID_REQUEST") from None
        return await run_in_threadpool(apply, req, area, op)

    if assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True))
    return app

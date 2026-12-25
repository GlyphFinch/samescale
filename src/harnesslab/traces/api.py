"""Content-addressed approval. One transaction per input, no background execution."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import delete, select, text
from starlette.concurrency import run_in_threadpool

from harnesslab.api.workbench_errors import WorkbenchAPIError
from harnesslab.db.models.trace import TraceReport
from harnesslab.local_plans.api import Private, Session

from .contracts import Data, Invalid, Pin, Policy, Strict, decode, digest, snapshot
from .evaluate import analyze

router = APIRouter(prefix="/v2/traces", dependencies=Private, tags=["private-traces"])


def error(code: str, status: int = 409) -> WorkbenchAPIError:
    return WorkbenchAPIError(status, code, "Check local trace settings, approval and integrity.")


def policy() -> Policy:
    try:
        raw = snapshot(Path(os.environ["HARNESSLAB_TRACE_POLICY"]), 250_000)
        return Policy.model_validate(decode(raw))
    except (OSError, KeyError, ValueError, RecursionError):
        raise error("TRACE_POLICY", 403) from None


def inspect(number: int) -> Data:
    try:
        return analyze(policy().sources[number - 1])
    except IndexError:
        raise error("TRACE_SOURCE", 404) from None
    except Invalid as exc:
        raise error(str(exc), 422) from None


def view(record: TraceReport) -> Data:
    if (
        digest(record.report) != record.id
        or record.source != record.report["source"]
        or record.origin != record.report["origin"]
    ):
        raise error("CORRUPT")
    return {
        "id": record.id,
        "created": record.created,
        "expires": record.expires,
        "report": record.report,
    }


class Selection(Strict):
    number: int = Field(ge=1, le=100)


class Approval(Selection):
    approval: Pin


@router.get("/sources")
def sources() -> Data:
    return {
        "items": [
            {"number": i, "format": s.format, "kind": s.kind}
            for i, s in enumerate(policy().sources, 1)
        ]
    }


@router.post("/preview")
def preview(body: Selection) -> Data:
    data = inspect(body.number)
    return {"id": digest(data), "report": data}


@router.post("/reports")
async def approve(body: Approval, session: Session) -> Data:
    data = await run_in_threadpool(inspect, body.number)
    if digest(data) != body.approval:
        raise error("PREVIEW_CHANGED")
    async with session.begin():
        # This is a single-operator store. Serialize only the short publication step.
        await session.execute(text("select pg_advisory_xact_lock(761823013)"))
        now = datetime.now(UTC)
        await session.execute(delete(TraceReport).where(TraceReport.expires <= now))
        current = await session.get(TraceReport, body.approval)
        if current:
            return view(current)
        if data["origin"] and await session.scalar(
            select(TraceReport.id)
            .where(TraceReport.origin == data["origin"], TraceReport.source != data["source"])
            .limit(1)
        ):
            raise error("SOURCE_CONFLICT")
        record = TraceReport(
            id=body.approval,
            origin=data["origin"],
            source=data["source"],
            report=data,
            created=now,
            expires=now + timedelta(days=data["retention_days"]),
        )
        session.add(record)
        await session.flush()
        return view(record)


@router.get("/reports")
async def reports(session: Session, offset: int = 0) -> Data:
    now = datetime.now(UTC)
    query = (
        select(TraceReport.id, TraceReport.created, TraceReport.expires)
        .where(TraceReport.expires > now)
        .order_by(TraceReport.created.desc(), TraceReport.id)
        .offset(max(0, offset))
        .limit(51)
    )
    rows = (await session.execute(query)).mappings().all()
    return {"items": [dict(row) for row in rows[:50]], "more": len(rows) > 50}


@router.get("/reports/{key}")
async def get_report(key: Pin, session: Session) -> Data:
    record = await session.get(TraceReport, key)
    if not record or record.expires <= datetime.now(UTC):
        raise error("TRACE_UNAVAILABLE", 404)
    return view(record)


@router.delete("/reports/{key}")
async def revoke(key: Pin, session: Session) -> Data:
    async with session.begin():
        await session.execute(delete(TraceReport).where(TraceReport.id == key))
    return {"removed": True}

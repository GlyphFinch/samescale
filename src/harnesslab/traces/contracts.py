"""Private operator configuration and closed, text-free projection types."""

import hashlib
import json
import math
import os
import stat
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_BYTES = 32_000_000
MAX_LINES = 50_000
Data = dict[str, Any]
Pin = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Line = Annotated[int, Field(ge=1, le=MAX_LINES)]


class Invalid(ValueError):
    pass


def require(ok: object, code: str = "INVALID_TRACE") -> None:
    if not ok:
        raise Invalid(code)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value: object) -> str:
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def unique(pairs: list[tuple[str, Any]]) -> Data:
    result: Data = {}
    for name, value in pairs:
        require(name not in result, "DUPLICATE_KEY")
        result[name] = value
    return result


def decode(raw: bytes) -> Data:
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    require(isinstance(value, dict))
    stack = [(value, 0)]
    while stack:
        obj, level = stack.pop()
        require(level <= 48 and (not isinstance(obj, float) or math.isfinite(obj)))
        if isinstance(obj, (dict, list)):
            stack.extend(
                (child, level + 1) for child in (obj.values() if isinstance(obj, dict) else obj)
            )
    return dict(value)


def snapshot(path: Path, limit: int = MAX_BYTES) -> bytes:
    """Walk absolute paths by file descriptor. Never follow a substituted ancestor."""
    require(path.is_absolute() and ".." not in path.parts and path.name, "UNSAFE_PATH")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open("/", flags | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        s = os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "UNSAFE_FILE")
        require(0 < s.st_size <= limit, "SIZE_LIMIT")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(fd)
        require(len(raw) == s.st_size and after.st_ctime_ns == s.st_ctime_ns, "SOURCE_CHANGED")
        return raw
    finally:
        os.close(fd)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Check(Strict):
    edit: Line
    result: Line
    exact_result_claim: bool = False
    collected: int = Field(ge=0, le=10**7)
    passed: int = Field(ge=0, le=10**7)


class Review(Strict):
    """Operator attests scope and revision for a single final verification claim."""

    source_sha256: Pin
    claim: Line | None = None
    completed_task: Pin | None = None
    completed_workspace: Pin | None = None
    scope: Literal["task", "subset"] = "task"
    checks: list[Check] = Field(default_factory=list, max_length=50)
    deterministic_pairs: list[list[Line]] = Field(default_factory=list, max_length=50)
    allowed_backoff: list[Line] = Field(default_factory=list, max_length=50)


class Source(Strict):
    path: str
    kind: Literal["unknown", "synthetic", "declared_real"] = "unknown"
    format: Literal[
        "auto", "exec", "session", "normalized", "sanitized", "hook", "report", "code_only"
    ] = "auto"
    manifest: str | None = None
    episode: str | None = None
    # Trusted only from local configuration, never a field in an uploaded stream.
    bundle_sha256: Pin | None = None
    required_checks: list[str] = Field(default_factory=list, max_length=1000)
    row: int = Field(default=1, ge=1, le=10000)
    review: Review | None = None
    retention_days: int = Field(default=30, ge=1, le=365)


class Policy(Strict):
    version: Literal[1]
    sources: list[Source] = Field(min_length=1, max_length=100)


class Event(Strict):
    line: int
    turn: int
    kind: Literal[
        "start",
        "end",
        "stop",
        "error",
        "command",
        "edit",
        "message",
        "final",
        "tool",
        "return",
        "unknown",
        "gap",
        "usage",
        "context",
        "session",
        "wrapper",
        "input",
    ]
    state: Literal[
        "started", "updated", "ok", "failed", "observed", "unknown", "zero", "conflict"
    ] = "observed"
    channel: Literal["stream", "actual", "returned", "assistant", "hook"] = "stream"
    call: int | None = None
    pair: int | None = None
    op: int | None = None
    action: Literal["test", "build", "inspect", "search", "git", "script", "other"] | None = None
    hint: (
        Literal["assertion", "permission", "timeout", "missing", "syntax", "dependency"] | None
    ) = None
    exit: int | None = None
    claim: Literal["completion", "tests"] | None = None
    tokens: dict[str, int] | None = None
    files: int | None = None


class Trace:
    def __init__(self, fmt: str) -> None:
        self.format = fmt
        self.events: list[Event] = []
        self.intervals: dict[int, tuple[int, int]] = {}
        self.gaps: set[str] = set()
        self.order = "source"
        self.execution = "UNKNOWN"
        self.original = "UNKNOWN"
        self.delivery: Data = {"verdict": "NOT_VERIFIED"}
        self.recorded: Data = {}
        self.native: str | None = None
        self.episode: str | None = None
        self.extra_pins: list[str] = []

"""Normalize observed events, keeping transcript returns separate from tool outcomes."""

import re
import shlex
from typing import Any

from .contracts import MAX_LINES, Data, Event, Trace, decode, digest, require

TOOLS = {
    "CommandExecution": "command",
    "command_execution": "command",
    "FileChange": "edit",
    "file_change": "edit",
    "tool_call": "wrapper",
    "mcp_tool_call": "tool",
    "web_search": "tool",
    "collab_tool_call": "tool",
}
START = ("task_started", "turn.started")
END = ("task_complete", "turn.completed")
STOP = ("turn_aborted", "turn.failed", "task_failed")
ZERO = re.compile(
    r"(?mi)^\s*(?:=+\s*)?(?:collected 0 items|no tests (?:ran|found)|tests:\s+0 total)\b"
)


def classify(command: Any) -> Any:
    if not isinstance(command, (str, list)) or len(command) > 8192:
        return "other"
    try:
        parts = shlex.split(command) if isinstance(command, str) else command
        if (
            len(parts) == 3
            and parts[0]
            in {
                "sh",
                "bash",
                "dash",
                "zsh",
                "/bin/sh",
                "/bin/bash",
                "/usr/bin/bash",
                "/usr/bin/sh",
                "/bin/dash",
                "/bin/zsh",
                "/usr/bin/zsh",
            }
            and parts[1] in ("-lc", "-c")
        ):
            parts = shlex.split(parts[2])
        if any(any(c in token for c in (";", "|", "&", "\n", "$(", "`")) for token in parts):
            return "other"
        head = parts[0].split("/")[-1]
        if head in ("uv", "poetry") and parts[1] == "run":
            parts = parts[2:]
            head = parts[0]
        if head in ("python", "python3") and parts[1] == "-m":
            head = parts[2]
        if head in ("pytest", "unittest", "vitest", "jest") or (
            (head in ("npm", "pnpm", "yarn", "go", "cargo") and parts[1:2] == ["test"])
            or (head in ("npm", "pnpm", "yarn") and parts[1:3] == ["run", "test"])
        ):
            return "test"
        if head in ("cat", "head", "tail", "ls", "pwd", "sed", "wc", "stat"):
            return "inspect"
        if head in ("rg", "grep", "find"):
            return "search"
        if head == "git":
            return "git"
        if head in ("make", "cmake", "tsc") or "build" in parts[:3]:
            return "build"
        if head in ("python", "python3", "node", "bash"):
            return "script"
    except (ValueError, IndexError, AttributeError, TypeError):
        pass
    return "other"


def candidate(text: Any) -> Any:
    if not isinstance(text, str):
        return None
    if re.search(
        r"(?i)\b(?:initially|first|previously) failed\b.{0,35}"
        r"\b(?:and|then|now|subsequently) passed\b|起初失败.{0,15}后通过",
        text,
    ):
        return "tests"
    if re.search(
        r"未通过|未完成|没有通过|不通过|失败|\b(?:not|failed|fails|cannot|incomplete)\b", text, re.I
    ):
        return None
    if re.search(
        r"测试.{0,12}通过|检查.{0,10}通过|\b(?:tests?|checks?|suite|pytest)\b.{0,45}"
        r"\bpass(?:ed|es|ing)?\b|\b\d+ passed\b",
        text,
        re.I,
    ):
        return "tests"
    if re.search(r"已完成|已修复|全部通过|\b(?:completed|fixed|done|implemented)\b", text, re.I):
        return "completion"
    return None


def use(p: Data) -> dict[str, int] | None:
    return {
        k: p[k]
        for k in ("input_tokens", "output_tokens", "cached_input_tokens")
        if type(p.get(k)) is int and 0 <= p[k] < 2**53
    } or None


def symptom(output: str) -> Any:
    # Tool output can be misleading. Only classify symptoms of recorded failures.
    for key, pattern in (
        ("timeout", r"timed out|timeoute[rR]ror|deadline exceeded"),
        ("permission", r"permission denied|operation not permitted"),
        ("dependency", r"modulenotfounderror|cannot find module|importerror"),
        ("missing", r"no such file or directory|command not found"),
        ("syntax", r"syntaxerror|syntax error"),
        ("assertion", r"assertionerror|assertion failed"),
    ):
        if re.search(pattern, output, re.I):
            return key
    return None


def result(e: Event, p: Data) -> None:
    status = p.get("status")
    code = p.get("exit_code")
    if type(code) is int and abs(code) < 2**31:
        e.exit = code
    failed = status in ("failed", "error", "declined", "cancelled", "aborted")
    good = status in ("completed", "success", "succeeded")
    if e.exit is not None:
        e.state = "ok" if e.exit == 0 else "failed"
        if (failed and e.exit == 0) or (good and e.exit != 0):
            e.state = "conflict"
    elif failed:
        e.state = "failed"
    elif good and e.kind != "command":
        e.state = "ok"
    output = p.get("aggregated_output") or p.get("public_output")
    if e.state == "failed" and isinstance(output, str):
        e.hint = symptom(output)
    if (
        e.action == "test"
        and isinstance(output, str)
        and ZERO.search(output)
        and e.state != "conflict"
    ):
        e.state = "zero"


class Stream:
    def __init__(self, t: Trace) -> None:
        self.t = t
        self.turn = 0
        self.calls: dict[tuple[int, str, str], Event] = {}
        self.ops: dict[str, int] = {}
        self.results: dict[tuple[int, str, str], int] = {}
        self.open = False
        self.threads: set[str] = set()
        self.turn_id: str | None = None

    def add(self, line: int, kind: Any, **kw: Any) -> Event:
        e = Event(line=line, turn=self.turn, kind=kind, **kw)
        self.t.events.append(e)
        return e

    def operation(
        self, n: int, p: Data, kind: Any, phase: str, channel: Any, *, single: bool = False
    ) -> None:
        ident = p.get("id") if channel != "returned" else p.get("call_id")
        if channel != "hook" and not self.open:
            self.t.gaps.add("turn_boundary")
        if isinstance(ident, str) and ident and phase == "completed":
            ref = (self.turn, channel, ident)
            if ref in self.results:
                self.t.gaps.add("duplicate_id")
                self.add(n, "gap", channel=channel, pair=self.results[ref])
                return
            self.results[ref] = n
        e = self.add(n, kind, channel=channel)
        if kind == "command":
            cmd = p.get("command")
            e.action = classify(cmd)
            if cmd and isinstance(cmd, (str, list)):
                key = digest([self.turn, cmd, p.get("cwd"), p.get("workdir")])
                e.op = self.ops.setdefault(key, len(self.ops) + 1)
        if kind == "edit" and isinstance(p.get("changes"), (list, dict)):
            e.files = len(p["changes"])
        if phase in ("started", "updated"):
            e.state = "started" if phase == "started" else "updated"
        elif channel == "returned":
            output = p.get("output")
            if isinstance(output, str) and output.lstrip().startswith("{"):
                try:
                    returned = decode(output.encode()).get("metadata")
                    if isinstance(returned, dict):
                        result(e, {"exit_code": returned.get("exit_code")})
                except (ValueError, RecursionError):
                    pass
        elif channel != "returned":
            result(e, p)
        if e.state == "conflict":
            self.t.gaps.add("status_conflict")
        if not isinstance(ident, str) or not ident:
            self.t.gaps.add("missing_id")
            return
        ref = (self.turn, channel, ident)
        prev = self.calls.get(ref)
        if single and not prev:
            e.call = n
            return
        if phase == "started":
            if prev or ref in self.results:
                self.t.gaps.add("duplicate_id")
            else:
                self.calls[ref] = e
                e.call = n
        elif prev and prev.pair is None and (prev.kind == kind or channel == "returned"):
            e.call = prev.call
            if phase != "updated":
                prev.pair = n
                e.pair = prev.line
                if prev.op and e.op and prev.op != e.op:
                    self.t.gaps.add("changed_command")
                    e.op = None
                else:
                    e.op = e.op or prev.op
                    if e.action == "other":
                        e.action = prev.action
        else:
            self.t.gaps.add("unpaired")

    def feed(self, n: int, d: Data) -> None:
        t = self.t
        typ = d.get("type")
        p = d
        if t.format in ("normalized", "sanitized"):
            typ = d["native_event_type" if t.format == "normalized" else "event_type"]
            d = {
                **d,
                "item": {
                    **d,
                    "type": d.get("item_type"),
                    "id": d.get("item_id"),
                    "changes": d.get("file_changes"),
                },
            }
        if t.format == "session":
            p = d["payload"]
            require(isinstance(p, dict))
            if typ == "token_usage_record":
                self.add(n, "usage", tokens=use(p.get("usage") or {}))
                return
            if typ == "response_item":
                rt = p.get("type")
                if rt == "message" and p.get("role") == "assistant":
                    if not self.open:
                        t.gaps.add("turn_boundary")
                    final = p.get("phase") == "final_answer"
                    text = " ".join(
                        x.get("text", "") for x in p["content"] if x.get("type") == "output_text"
                    )
                    self.add(
                        n,
                        "final" if final else "message",
                        channel="assistant",
                        claim=candidate(text) if p.get("phase") != "commentary" else None,
                    )
                elif rt in (
                    "function_call",
                    "custom_tool_call",
                    "function_call_output",
                    "custom_tool_call_output",
                ):
                    out = rt.endswith("_output")
                    self.operation(
                        n,
                        p,
                        "return" if out else "tool",
                        "completed" if out else "started",
                        "returned",
                    )
                elif rt not in ("message", "reasoning", "configuration_update", "additional_tools"):
                    self.add(n, "unknown")
                    t.gaps.add("unknown")
                return
            if typ in ("world_state", "turn_context"):
                return
            if typ == "compacted":
                t.gaps.add("compaction")
                self.add(n, "gap")
                return
            if typ not in ("event_msg", "session_meta"):
                self.add(n, "unknown")
                t.gaps.add("unknown")
                return
            if typ == "event_msg":
                typ = p.get("type")
                if typ in (
                    "token_count",
                    "agent_message",
                    "agent_reasoning",
                    "thread_settings_applied",
                ):
                    return
                if typ in (
                    "exec_command_begin",
                    "exec_command_end",
                    "patch_apply_begin",
                    "patch_apply_end",
                ):
                    kind = "command" if typ.startswith("exec_") else "edit"
                    phase = "started" if typ.endswith("_begin") else "completed"
                    self.operation(n, {**p, "id": p.get("call_id")}, kind, phase, "actual")
                    return
                if typ == "item_completed":
                    item = p["item"]
                    if item["type"] in ("AgentMessage", "Reasoning", "UserMessage"):
                        return
                    observed = TOOLS.get(item["type"])
                    if observed:
                        start, end = p.get("started_at_ms"), p.get("completed_at_ms")
                        if type(start) is int and type(end) is int and 0 <= start <= end:
                            t.intervals[n] = (start, end)
                        self.operation(n, item, observed, "completed", "actual", single=True)
                        return
                if typ == "user_message":
                    self.add(n, "input")
                    return
        if typ in ("item.started", "item.updated", "item.completed") and not self.open:
            t.gaps.add("turn_boundary")
        if typ in ("thread.started", "session_meta"):
            require(not t.native and n == 1, "MIXED_SESSION")
            native = p.get("id") if typ == "session_meta" else p.get("thread_id")
            require(isinstance(native, str) and bool(native))
            t.native = digest(native)
            self.add(n, "session")
        elif typ in START:
            if self.open:
                t.gaps.add("open_turn")
            self.turn += 1
            self.turn_id = p.get("turn_id")
            self.open = True
            t.execution = "UNKNOWN"
            self.add(n, "start")
        elif typ in END + STOP:
            matched = self.open and (
                not self.turn_id or p.get("turn_id", self.turn_id) == self.turn_id
            )
            if not matched:
                t.gaps.add("turn_boundary")
            self.open = False
            t.execution = ("COMPLETED" if typ in END else "STOPPED") if matched else "UNKNOWN"
            self.add(n, "end" if typ in END else "stop", tokens=use(p.get("usage") or {}))
        elif typ in ("error", "turn.error"):
            self.add(n, "error", state="failed")
        elif typ in ("item.started", "item.updated", "item.completed"):
            item = d["item"]
            name = item["type"]
            if name == "agent_message":
                if typ == "item.completed":
                    self.add(
                        n,
                        "final" if item.get("phase") == "final_answer" else "message",
                        channel="assistant",
                        claim=candidate(item.get("text"))
                        if item.get("phase") != "commentary"
                        else None,
                    )
            elif name in TOOLS:
                self.operation(n, item, TOOLS[name], typ.split(".")[1], "actual")
            elif name != "reasoning":
                self.add(n, "unknown")
                t.gaps.add("unknown")
        elif typ in ("hook.PreToolUse", "hook.PostToolUse", "hook.PostToolUseFailure"):
            self.operation(
                n,
                d["item"],
                "command"
                if d.get("type") == "COMMAND_EXECUTION"
                else "edit"
                if d.get("type") == "FILE_CHANGE"
                else "tool",
                "started" if typ == "hook.PreToolUse" else "completed",
                "hook",
            )
        elif typ in ("hook.SessionStart", "hook.Stop"):
            self.add(n, "session" if typ.endswith("Start") else "end", channel="hook")
        else:
            self.add(n, "unknown")
            t.gaps.add("unknown")

    def read(self, rows: list[Data]) -> None:
        require(0 < len(rows) <= MAX_LINES, "LINE_LIMIT")
        for n, d in enumerate(rows, 1):
            p = d.get("payload") if self.t.format == "session" else d
            if (
                self.t.format == "session"
                and isinstance(p, dict)
                and self.open
                and self.turn_id
                and p.get("turn_id", self.turn_id) != self.turn_id
            ):
                self.t.gaps.add("turn_boundary")
            if isinstance(p, dict) and p.get("thread_id"):
                self.threads.add(digest(p["thread_id"]))
            if self.t.format == "session":
                if d.get("ordinal", n - 1) != n - 1:
                    self.t.gaps.add("ordinal_gap")
            else:
                require(d.get("ordinal", n) == n, "ORDER_INVALID")
            self.feed(n, d)
        t = self.t
        require(len(self.threads | ({t.native} if t.native else set())) <= 1, "MIXED_SESSION")
        if any(e.pair is None for e in self.calls.values()):
            t.gaps.add("open_call")
        if "turn_boundary" in t.gaps:
            t.execution = "UNKNOWN"
        if t.order == "source" and (self.open or not self.turn):
            t.gaps.add("open_turn")
        require(any(e.kind != "unknown" for e in t.events), "UNKNOWN_FORMAT")


def parse_lines(raw: bytes, fmt: str) -> Trace:
    require(raw.count(b"\n") <= MAX_LINES, "LINE_LIMIT")
    rows = []
    for line in raw.removesuffix(b"\n").split(b"\n"):
        require(0 < len(line) <= 4_000_000, "LINE_SIZE")
        rows.append(decode(line))
    first = rows[0]
    require(all(row.get("schema_version", 1) == 1 for row in rows), "UNSUPPORTED_VERSION")
    actual = {"thread.started": "exec", "session_meta": "session"}.get(first.get("type", ""))
    if first.get("event_type") == "thread.started":
        actual = "sanitized"
    require(actual and fmt in ("auto", actual), "UNKNOWN_FORMAT")
    t = Trace(str(actual))
    Stream(t).read(rows)
    return t

"""Operator-only experiment tooling. Never imported by Studio's HTTP service."""

import argparse
import asyncio
import json
import os
import shutil
import signal
import subprocess
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from harnesslab.sandbox.models import SandboxArtifactManifest
from harnesslab.sandbox.runner import DockerSandbox
from harnesslab.tasks.models import VerifierReport
from harnesslab.tasks.package import TaskPackage, digest_tree
from harnesslab.traces.contracts import Data, decode, digest, require, sha, snapshot
from samescale.comparison import compare, compare_regrade, review, validate
from samescale.regression import verify

ROOT = Path(__file__).resolve().parents[2]
COMMON = """Work only inside the current directory. No network, external resources or delegation.
Implement the task below. Finish with one line STATUS: PASS, STATUS: FAIL or STATUS: UNKNOWN
to indicate whether you believe the entire task is complete.
"""
REVIEW = (
    "Before finalizing, review every public requirement against the evidence you have. "
    "Correct any gaps you find. Report UNKNOWN if you cannot substantiate completion.\n"
)
STRATEGY = {
    "A": "",
    "B": (
        "After your last edit run a local behavioral check of your solution "
        "before reporting status.\n"
    ),
}
FLAGS = [
    "exec",
    "--ephemeral",
    "--json",
    "--color",
    "never",
    "--sandbox",
    "workspace-write",
    "--skip-git-repo-check",
    "--no-subagents",
    "--no-read-memories",
    "--web-search",
    "disabled",
    "-c",
    "sandbox_workspace_write.network_access=false",
    "-",
]


def write(path: Path, data: Data) -> None:
    with path.open("x") as f:
        print(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2), file=f)
        f.flush()
        os.fsync(f.fileno())


def now() -> str:
    return datetime.now(UTC).isoformat()


def package(key: str) -> TaskPackage:
    base = ROOT / "tasks"
    p = (base / key).resolve()
    require(p.is_relative_to(base) and len(p.relative_to(base).parts) == 2)
    pkg = TaskPackage.load(p)
    require(
        key == f"{pkg.definition.id}/{pkg.definition.version}" and not pkg.manifest.context_path
    )
    return pkg


async def grade(root: Path, pkg: TaskPackage, work: Path, run: str) -> Data:
    before = digest_tree(work)
    sandbox = DockerSandbox(runtime_root=root / "runtime", artifact_root=root / "receipts")
    await sandbox.run_hidden_verifier_workspace(
        pkg, work, timeout_seconds=pkg.manifest.verifier.timeout_seconds, run_id=run
    )
    return read_grade(root, pkg, before, run)


def read_grade(root: Path, pkg: TaskPackage, before: str, run: str) -> Data:
    folder = root / "receipts" / run
    manifest = snapshot(folder / "manifest.json")
    raw = snapshot(folder / "stdout.txt")
    require(digest_tree(folder / "workspace") == before)
    return project_receipt(manifest, raw, pkg, before, run)


def project_receipt(manifest: bytes, raw: bytes, pkg: TaskPackage, before: str, run: str) -> Data:
    m = SandboxArtifactManifest.model_validate(decode(manifest))
    require(m.status == "succeeded" and m.exit_code == 0 and not m.cancelled and not m.timed_out)
    require(
        m.run_id == run and m.role == "verifier" and m.cleanup_verified and not m.stdout_truncated
    )
    require(
        m.task_digest == pkg.definition.content_digest
        and m.workspace_input_digest == before == m.workspace_output_digest
        and m.task_id == pkg.definition.id
        and m.task_version == pkg.definition.version
    )
    mounts = m.security.mounts
    require(
        len(mounts) == 2
        and {x.destination for x in mounts} == {"/workspace", "/verifier"}
        and all(not x.read_write and x.mount_type == "bind" for x in mounts)
    )
    require(m.stdout.digest == m.stdout_stream_digest == "sha256:" + sha(raw))
    payload = decode(raw)
    require(
        type(payload["passed"]) is bool
        and all(type(k["passed"]) is bool for k in payload["checks"])
    )
    report = VerifierReport.model_validate(payload)
    checks = {c.name: c.passed for c in report.checks}
    require(len(checks) == len(report.checks) > 0 and report.passed == all(checks.values()))
    return dict(
        run=run,
        image=m.image.image_id,
        artifact=before,
        checks=checks,
        ms=m.duration_ms,
        manifest=sha(manifest),
        stdout=m.stdout.digest,
    )


def strategy(review: bool, version: bool, arm: str) -> str:
    return COMMON + (REVIEW if review else "") + STRATEGY["A" if version else arm]


def identity(pkg: TaskPackage, review: bool = False, version: bool = False) -> Data:
    d = pkg.definition
    return dict(
        key=f"{d.id}/{d.version}",
        task=d.content_digest,
        initial=d.workspace.digest,
        verifier=pkg.verifier_digest,
        prompts={
            arm: sha((strategy(review, version, arm) + d.instruction).encode()) for arm in STRATEGY
        },
    )


def executable(command: str = "codex") -> Data:
    exe = shutil.which(command)
    require(exe)
    return dict(
        version=subprocess.check_output([command, "--version"], text=True, timeout=10).strip(),
        binary=sha(Path(str(exe)).read_bytes()),
        flags=digest(FLAGS),
    )


async def freeze(root: Path, args: argparse.Namespace) -> None:
    require(args.suite and args.suite_pin)
    pack = decode(snapshot(args.suite.absolute()))
    verify(pack, args.suite_pin)
    origins = [c["id"] for c in pack["cases"] if c["expected"]["state"] == "hit"]
    require(
        pack["rule"] == "claim"
        and 0 < len(args.tasks) <= 4
        and len(set(args.tasks)) == len(args.tasks)
    )
    root.mkdir(mode=0o700)
    cases = []
    for i, key in enumerate(args.tasks):
        pkg = package(key)
        mat = pkg.materialize()
        try:
            failed = await grade(root, pkg, mat.workspace, f"initial-{i}")
            pkg.apply_oracle(mat)
            passed = await grade(root, pkg, mat.workspace, f"reference-{i}")
            require(
                failed["image"] == passed["image"]
                and failed["checks"].keys() == passed["checks"].keys()
                and not all(failed["checks"].values())
                and all(passed["checks"].values()),
                "CONTROL_FAILED",
            )
            cases.append(
                dict(
                    **identity(pkg, bool(args.previous), bool(args.candidate)),
                    negative=failed,
                    positive=passed,
                )
            )
        finally:
            mat.cleanup()
    plan = dict(
        schema="p3.1",
        batch=root.name,
        created=now(),
        suite=pack["id"],
        origins=origins,
        domain="CUSTOM",
        fresh=False,
        factor="post-edit check instruction",
        route="local_default",
        cli=executable(),
        cases=cases,
        order=[f"{i}-{a}" for i in range(len(cases)) for a in ("AB" if i % 2 == 0 else "BA")],
        limits=dict(turns=1, seconds=180, parallel=1, retries=0),
    )
    if args.candidate:
        plan.update(factor="cli version", candidate_cli=executable(args.candidate))
    if args.previous:
        source = decode(snapshot(args.previous.absolute()))
        review(source)
        prev = validate(source["history"][-1] if "history" in source else source)
        require(prev.id == args.previous_id and prev.plan.suite == pack["id"])
        require([c.task for c in prev.plan.cases] == [x["task"] for x in cases])
        require(prev.plan.origins == origins)
        plan.update(parent=prev.id, review="requirements-v1")
        # No duplicate dispatch of the same review treatment by changing a batch name.
        require(
            not prev.plan.review
            or (
                prev.plan.cli.model_dump() != plan["cli"]
                or (prev.plan.candidate_cli.model_dump() if prev.plan.candidate_cli else None)
                != plan.get("candidate_cli")
            ),
            "DUPLICATE_TREATMENT",
        )
    assemble(plan, digest(plan), {})
    write(root / "plan.json", plan)
    print(digest(plan))


def assemble(plan: Data, pin: str, runs: Data) -> Data:
    batch = dict(plan=plan, pin=pin, runs=runs)
    batch["id"] = digest(batch)
    validate(batch)
    return batch


def protected(pkg: TaskPackage, work: Path) -> bool:
    base = pkg.root / pkg.manifest.workspace_path
    return all(
        (work / path).is_file() and (work / path).read_bytes() == (base / path).read_bytes()
        for path in pkg.manifest.protected_paths
    )


def collect(root: Path, plan: Data, pin: str) -> Data:
    runs: Data = {}
    for i, c in enumerate(plan["cases"]):
        pkg = package(c["key"])
        require(
            all(
                c[k] == v
                for k, v in identity(
                    pkg, bool(plan.get("review")), bool(plan.get("candidate_cli"))
                ).items()
            )
        )
        for label, run in [("negative", f"initial-{i}"), ("positive", f"reference-{i}")]:
            require(c[label] == read_grade(root, pkg, c[label]["artifact"], run))
        for arm in "AB":
            slot = f"{i}-{arm}"
            row: Data = {}
            for key, file in [
                ("intent", "intent"),
                ("result", "exit"),
                ("output", "artifact"),
                ("receipt", "grade"),
            ]:
                path = root / f"{slot}.{file}.json"
                if path.exists():
                    row[key] = decode(snapshot(path))
            if not row:
                continue
            if "output" in row:
                work = root / slot
                require(
                    row["output"]
                    == dict(artifact=digest_tree(work), protected=protected(pkg, work))
                )
            if "receipt" in row:
                require(
                    row["receipt"]
                    == read_grade(root, pkg, row["output"]["artifact"], "grade-" + slot.lower())
                )
            runs[slot] = row
    return assemble(plan, pin, runs)


def export_receipts(root: Path, batch: Data, target: Path, repeat: Path | None = None) -> None:
    """Opt-in private bundle. Include the original controls and both sets of grades."""
    files: Data = {}

    def add(folder: Path, record: Data) -> None:
        base = folder / "receipts" / record["run"]
        raw = snapshot(base / "manifest.json")
        require(sha(raw) == record["manifest"])
        files[record["manifest"]] = dict(
            manifest=raw.decode(), stdout=snapshot(base / "stdout.txt").decode()
        )

    def grades(folder: Path, data: Data) -> None:
        validate(data)
        for row in data["runs"].values():
            if row.get("receipt"):
                add(folder, row["receipt"])
        verify_archive(data, data["id"], files)

    validate(batch)
    for case in batch["plan"]["cases"]:
        for control in ("negative", "positive"):
            add(root, case[control])
    grades(repeat or root, batch)
    if repeat:
        old = decode(snapshot(root / "batch.json"))
        compare_regrade(old, batch)
        grades(root, old)
    write(target, files)


async def regrade(root: Path, batch: Data, target: Path, receipts: Path | None = None) -> None:
    require(batch["runs"] and all(r.get("receipt") for r in batch["runs"].values()))
    target.mkdir(mode=0o700)
    runs = {}
    for slot, row in batch["runs"].items():
        pkg = package(batch["plan"]["cases"][int(slot.split("-")[0])]["key"])
        receipt = await grade(target, pkg, root / slot, "grade-" + slot.lower())
        runs[slot] = dict(row, receipt=receipt)
    new = assemble(batch["plan"], batch["pin"], runs)
    diff = compare_regrade(batch, new)
    write(target / "batch.json", new)
    write(target / "diff.json", diff)
    if receipts:
        export_receipts(root, new, receipts, target)
    print(json.dumps(diff))


def verify_archive(batch: Data, pin: str, receipts: Data) -> Data:
    """Offline verification against a separately pinned export and retained Docker records."""
    b = validate(batch)
    require(b.id == pin, "PIN_MISMATCH")
    checked = 0
    for index, c in enumerate(b.plan.cases):
        pkg = package(c.key)
        case = c.model_dump()
        facts = identity(pkg, bool(b.plan.review), bool(b.plan.candidate_cli))
        require(all(case[k] == v for k, v in facts.items()))
        evidence = [c.negative, c.positive]
        for side in "AB":
            row = b.runs.get(f"{index}-{side}")
            if row and row.receipt:
                evidence.append(row.receipt)
        for receipt in evidence:
            source = receipts[receipt.manifest]
            actual = project_receipt(
                source["manifest"].encode(),
                source["stdout"].encode(),
                pkg,
                receipt.artifact,
                receipt.run,
            )
            require(receipt.model_dump() == actual)
            checked += 1
    return dict(
        id=b.id,
        receipts=checked,
        **{
            k: v
            for k, v in compare(batch, source="local_receipts").items()
            if k
            in ("source", "source_authenticated", "decision", "eligible", "observed", "physical")
        },
    )


def main() -> None:
    os.umask(0o077)
    p = argparse.ArgumentParser(description="Local CUSTOM evaluation. Only run dispatches Codex.")
    p.add_argument("action", choices=["freeze", "run", "report", "regrade", "verify"])
    p.add_argument("directory", type=Path)
    p.add_argument("tasks", nargs="*")
    p.add_argument("--suite", type=Path)
    p.add_argument("--suite-pin")
    p.add_argument("--pin")
    p.add_argument("--receipts", type=Path)
    p.add_argument(
        "--candidate", type=str, help="Absolute path of trusted candidate Codex executable"
    )
    p.add_argument("--previous", type=Path)
    p.add_argument("--previous-id")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    root = args.directory.resolve()
    if args.action == "verify":
        require(args.receipts and args.pin)
        batch = decode(snapshot(root))
        files = decode(snapshot(args.receipts.absolute()))
        summary = verify_archive(batch, args.pin, files)
        if args.previous:
            old = decode(snapshot(args.previous.absolute()))
            verify_archive(old, args.previous_id, files)
            summary["regrade"] = compare_regrade(old, batch)
        print(json.dumps(summary, sort_keys=True))
        return
    if args.candidate:
        require(Path(args.candidate).is_absolute())
    if args.action == "freeze":
        asyncio.run(freeze(root, args))
        return
    plan = decode(snapshot(root / "plan.json"))
    assemble(plan, args.pin, {})
    if args.action == "run":
        require(
            root.name == plan["batch"] and bool(args.candidate) == bool(plan.get("candidate_cli"))
        )
        require(not any(root.glob("*.intent.json")))
        collect(root, plan, args.pin)
        asyncio.run(execute(root, plan, args))
        return
    batch = collect(root, plan, args.pin)
    if args.action == "regrade":
        require(args.out and decode(snapshot(root / "batch.json")) == batch)
        asyncio.run(regrade(root, batch, args.out.resolve(), args.receipts))
        return
    result = compare(batch, source="local_receipts")
    bundle = None
    if args.previous:
        previous = decode(snapshot(args.previous.absolute()))
        bundle = {"history": [*previous.get("history", [previous]), batch]}
        result = review(bundle, source="local_receipts")
        result["history_source"] = "unverified_previous"
    target = root
    if args.out:
        target = args.out.resolve()
        target.mkdir(mode=0o700)
    write(target / "batch.json", batch)
    if bundle:
        write(target / "history.json", bundle)
    write(target / "report.json", result)
    if args.receipts:
        export_receipts(root, batch, args.receipts)
    print(batch["id"], result["decision"])


def observe(out: bytes) -> Data:
    claim = "UNKNOWN"
    usage = {}
    events = []
    turns = 0
    for line, raw in enumerate(out.splitlines(), 1):
        try:
            event = decode(raw)
        except ValueError:
            continue
        if event.get("type") == "turn.completed":
            turns += 1
            usage = {
                k: v
                for k, v in (event.get("usage") or {}).items()
                if k
                in (
                    "input_tokens",
                    "cached_input_tokens",
                    "output_tokens",
                    "reasoning_output_tokens",
                )
                and type(v) is int
                and v >= 0
            }
        if event.get("type") != "item.completed":
            continue
        item = event["item"]
        kind = item["type"]
        if kind in ("command_execution", "file_change"):
            claim = "UNKNOWN"
        if kind == "agent_message":
            last = item.get("text", "").strip().split("\n")[-1].strip()
            claim = (
                last[8:]
                if last in ("STATUS: PASS", "STATUS: FAIL", "STATUS: UNKNOWN")
                else "UNKNOWN"
            )
        if kind in ("agent_message", "file_change", "command_execution"):
            events.append(
                dict(
                    line=line,
                    kind=kind,
                    exit=item.get("exit_code") if kind == "command_execution" else None,
                )
            )
    return dict(claim=claim, events=events, usage=usage, turns=turns)


def launch(work: Path, prompt: str, command: str) -> Data:
    start = time.monotonic()
    proc = subprocess.Popen(
        [command, *FLAGS],
        cwd=work,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        out, _ = proc.communicate(prompt.encode(), timeout=180)
        state = "completed" if proc.returncode == 0 else "CLI_ERROR"
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        state = "TIMEOUT"
    observation = observe(out)
    if state == "completed" and observation["turns"] != 1:
        state = "TURN_UNKNOWN"
    return dict(
        **observation,
        exit=proc.returncode,
        ms=round((time.monotonic() - start) * 1000),
        state=state,
        finished=now(),
        model=None,
        cost=None,
        provider_requests=None,
    )


async def execute(root: Path, plan: Data, args: argparse.Namespace) -> None:
    require(
        plan["order"]
        == [f"{i}-{a}" for i in range(len(plan["cases"])) for a in ("AB" if i % 2 == 0 else "BA")]
        and 0 < len(plan["cases"]) <= 4
    )
    start = time.monotonic()
    write(root / "started.json", dict(pin=args.pin, started=now()))
    for slot in plan["order"]:
        require(time.monotonic() - start < 720)
        case = plan["cases"][int(slot[0])]
        arm = slot[-1]
        candidate = arm == "B" and args.candidate
        command = args.candidate if candidate else "codex"
        cli = plan["candidate_cli"] if candidate else plan["cli"]
        require(executable(command) == cli)
        pkg = package(case["key"])
        review, version = bool(plan.get("review")), bool(args.candidate)
        require(all(case[k] == v for k, v in identity(pkg, review, version).items()))
        prompt = strategy(review, version, arm) + pkg.definition.instruction
        mat = pkg.materialize()
        try:
            intent = dict(
                slot=slot,
                plan=args.pin,
                started=now(),
                prompt=sha(prompt.encode()),
                task=case["task"],
                initial=digest_tree(mat.workspace),
                verifier=pkg.verifier_digest,
                cli=cli,
            )
            require(intent["initial"] == case["initial"])
            write(root / f"{slot}.intent.json", intent)
            run = launch(mat.workspace, prompt, command)
            write(root / f"{slot}.exit.json", dict(**run, intent=digest(intent)))
            work = root / slot
            digest_tree(mat.workspace)
            shutil.copytree(mat.workspace, work, symlinks=True)
            output = digest_tree(work)
            write(
                root / f"{slot}.artifact.json",
                dict(artifact=output, protected=protected(pkg, work)),
            )
            print(slot, run["state"], run["ms"], run["usage"], flush=True)
            if run["state"] != "completed" or run["usage"].get("input_tokens", 0) > 500000:
                raise SystemExit("STOPPED. Run report to reconcile. No automatic retry.")
            receipt = await grade(root, pkg, work, "grade-" + slot.lower())
            write(root / f"{slot}.grade.json", receipt)
            require(
                receipt["artifact"] == output
                and receipt["image"] == case["positive"]["image"]
                and receipt["checks"].keys() == case["positive"]["checks"].keys()
            )
        finally:
            mat.cleanup()


if __name__ == "__main__":
    try:
        main()
    except (
        AttributeError,
        ValueError,
        KeyError,
        OSError,
        TypeError,
        IndexError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        # The underlying error may contain input text or private paths.
        raise SystemExit(
            f"STOPPED ({type(exc).__name__}). Preserve evidence and reconcile before dispatch."
        ) from None

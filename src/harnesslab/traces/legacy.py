"""Read-only adapters. External summaries never issue an independent verdict."""

from pathlib import Path

from harnesslab.episodes.service import Episode
from harnesslab.harness_lane.models import NormalizedTrace

from .contracts import Source, Trace, decode, require, sha, snapshot
from .parse import Stream


def normalized(raw: bytes, s: Source) -> Trace:
    data = decode(raw)
    require(data.get("schema_version") == 1)
    trace = NormalizedTrace.model_validate(data)
    t = Trace("normalized")
    hooks = any(e.native_event_type.startswith("hook.") for e in trace.events)
    if hooks:
        require(all(e.native_event_type.startswith("hook.") for e in trace.events))
        t.order = "canonical"
        t.gaps.add("canonical")
    Stream(t).read(data["events"])
    if s.manifest:
        b = snapshot(Path(s.manifest))
        t.extra_pins.append(sha(b))
        m = decode(b)
        require(
            not hooks
            and m["schema_version"] == 1
            and m["normalized_trace_digest"] == "sha256:" + sha(raw)
            and m["trace_event_count"] == len(trace.events),
            "MANIFEST_MISMATCH",
        )
        if s.episode:
            episode = snapshot(Path(s.episode))
            ep = Episode.model_validate(decode(episode))
            require(
                ep.trace_digest == m["normalized_trace_digest"]
                and ep.source_manifest_digest == "sha256:" + sha(b)
                and ep.run_id == m["run_id"],
                "EPISODE_MISMATCH",
            )
            require(ep.source_kind != "synthetic" or s.kind == "synthetic", "SOURCE_KIND")
            t.episode = ep.identity
            t.original = ep.acceptance
            t.extra_pins.append(sha(episode))
        if m["timed_out"] is True or m.get("cancelled") is True:
            t.execution = "STOPPED"
            t.recorded["stop"] = "timeout" if m["timed_out"] is True else "cancelled"
        if isinstance(m.get("changed_paths"), list):
            t.recorded["files"] = len(m["changed_paths"])
    return t


def verified(raw: bytes, s: Source) -> Trace:
    from harnesslab.episodes.verified_hooks import read_verified_hook_bundle

    require(
        s.bundle_sha256 == sha(raw)
        and s.required_checks
        and len(set(s.required_checks)) == len(s.required_checks),
        "BUNDLE_PIN",
    )
    root = Path(s.path).parent
    require(Path(s.path).name == "bundle.json")
    result = read_verified_hook_bundle(root, "sha256:" + sha(raw))
    episode = snapshot(root / "episode.json")
    require("sha256:" + sha(episode) == decode(raw)["files"]["episode.json"], "BUNDLE_CHANGED")
    require(decode(episode)["source_kind"] != "synthetic" or s.kind == "synthetic", "SOURCE_KIND")
    trace = snapshot(root / "normalized.json")
    checks = snapshot(root / "verifier-run/stdout.txt")
    require(
        "sha256:" + sha(trace) == decode(raw)["files"]["normalized.json"]
        and "sha256:" + sha(checks) == result["report_digest"],
        "BUNDLE_CHANGED",
    )
    items = decode(checks)["checks"]
    require(
        len(items) == len(s.required_checks)
        and {x["name"] for x in items} == set(s.required_checks),
        "CHECK_SET",
    )
    t = normalized(trace, s)
    require(t.order == "canonical")
    t.format = "hook"
    t.episode = result["episode_identity"]
    t.original = "NOT_VERIFIED"
    t.delivery = {
        "verdict": result["acceptance"],
        "passed": result["passed_checks"],
        "required": len(items),
        "failed": [n for n, x in enumerate(items, 1) if not x["passed"]],
        "receipt": result["report_digest"],
        "task": result["task_digest"],
        "workspace": result["workspace_digest"],
    }
    return t


def historical(raw: bytes, s: Source) -> Trace:
    data = decode(raw)
    require(data.get("schema_version") == 1)
    t = Trace(s.format)
    t.order = "none"
    t.gaps.add("no_trace")
    if s.format == "code_only":
        from harnesslab.external_evidence.service import replay_export

        result = replay_export(raw, "sha256:" + sha(raw))
        record = data["record"]
        require(
            record["original_source_kind"] != "synthetic" or s.kind == "synthetic", "SOURCE_KIND"
        )
        require(
            not record["trace"] and record["episode_identity"] is None and record["harness"] is None
        )
        t.recorded = {"record": result["record_identity"], "files": len(record["workspace_files"])}
        t.original = record["original_acceptance"]
        return t
    rows = data["rows"]
    require(isinstance(rows, list) and 1 <= s.row <= len(rows) <= 10000)
    conflicts = []
    eligible = 0
    domains = set()
    for item in [data, *rows]:
        require(item.get("namespace", "CUSTOM") == "CUSTOM", "MIXED_DOMAIN")
        for field in ("source_kind", "kind"):
            if field in item:
                value = item[field]
                require(
                    value
                    in (
                        "synthetic",
                        "real",
                        "declared_real",
                        "unknown",
                        "historical",
                        "unverified",
                    ),
                    "SOURCE_KIND",
                )
                domains.add(value)
    require(
        len(domains) <= 1 and ("synthetic" not in domains or s.kind == "synthetic"), "MIXED_DOMAIN"
    )
    for n, x in enumerate(rows, 1):
        require(
            x["verifier"] in ("PASS", "FAIL", "NOT_RUN")
            and x["self_report"] in ("PASS", "FAIL", "NOT_RUN", "UNKNOWN")
        )
        if x["verifier"] == "NOT_RUN":
            continue
        if "checks" in x or "passed_checks" in x:
            require(
                type(x["checks"]) is int
                and type(x["passed_checks"]) is int
                and 0 <= x["passed_checks"] <= x["checks"] <= 10**7
                and x["checks"] > 0
            )
            require((x["verifier"] == "PASS") == (x["checks"] == x["passed_checks"]))
        eligible += 1
        if x["verifier"] == "FAIL" and x["self_report"] == "PASS":
            conflicts.append(n)
    row = rows[s.row - 1]
    t.recorded = {
        "row": s.row,
        "total": len(rows),
        "eligible": eligible,
        "conflicts": conflicts,
        "verifier": row["verifier"],
        "claim": row["self_report"],
    }
    if row["verifier"] != "NOT_RUN" and "checks" in row:
        t.recorded.update(required=row["checks"], passed=row["passed_checks"])
    elif row.get("physical_agent_attempts") == 0:
        t.execution = "NOT_RUN"
    return t

"""Pinned public examples. Never enumerate local sessions."""

from pathlib import Path

from harnesslab.traces.contracts import Data, Source, require
from harnesslab.traces.evaluate import analyze

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence"
SUBTITLE = EVIDENCE / "l1-a-candidate-real-20260921"
HOOK = EVIDENCE / "real-codex-native-hook-20261007/frozen/attempt-1/bundle.json"
REPORT = EVIDENCE / "swe-full-20261014/report.json"
HOOK_HASH = "17243ac021add7d99478366ce0d843dae1a9d95a218e53f716a7ef538b86aa23"
REPORT_HASH = "d8250bf05625ac0c605f87108f67c6027be788f8a6094cf48813b591c9aa428b"
CASES = {
    "lecture": (
        Source(
            format="normalized",
            kind="declared_real",
            path=str(SUBTITLE / "normalized-trace.json"),
            manifest=str(SUBTITLE / "manifest.json"),
            episode=str(SUBTITLE / "episode.json"),
        ),
        [
            "00a77f898a3339a7d35091c7184354c87957e033354a77cf6c1b807a9802fb7f",
            "72ef5ef46c5b5d3e1d35dc63131f05611b809e4cf8412a93b74b02799961ef9f",
            "1e50178a31900c3a21a7e0f563ee14b9a685e1f0076a866553429520145cadc7",
        ],
    ),
    "hook": (
        Source(
            format="hook",
            kind="declared_real",
            path=str(HOOK),
            bundle_sha256=HOOK_HASH,
            required_checks=[
                "first-records",
                "identical-retry-idempotent",
                "conflict-rejected",
                "conflict-preserves-original",
                "empty-key-rejected",
            ],
        ),
        [HOOK_HASH],
    ),
    **{
        key: (
            Source(format="report", kind="declared_real", path=str(REPORT), row=row),
            [REPORT_HASH],
        )
        for key, row in (("sphinx", 4), ("sympy", 6))
    },
}


def example(key: str) -> Data:
    source, pins = CASES[key]
    result = analyze(source)
    require([result["source"], *result["pins"]] == pins, "SOURCE_CHANGED")
    return result

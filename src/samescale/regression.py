"""Verify fixed records offline, without the discovery module or any input execution."""

import argparse
import json
from pathlib import Path

from harnesslab.traces.contracts import Data, Invalid, decode, digest, require, snapshot


def reference(rule: str, data: Data) -> Data:
    label = "unknown"
    refs = []
    if rule == "claim":
        n, passed = data["required"], data["passed"]
        if data["claim"] == "PASS" and data["verifier"] in ("PASS", "FAIL") and n is not None:
            require(type(n) is int and type(passed) is int and 0 <= passed <= n and n > 0)
            require((n == passed) == (data["verifier"] == "PASS"))
            label = "clear" if n == passed else "hit"
            refs = [data["row"]]
    elif rule == "command":
        ok = []
        uncertain = bool(data["gaps"])
        last = 0
        for result in data["results"]:
            require(type(result["line"]) is int and result["line"] > last)
            last = result["line"]
            if result["state"] == "failed":
                refs.append(result["line"])
            elif result["state"] == "ok":
                ok.append(result["line"])
            else:
                uncertain = True
        if refs:
            label = "hit"
        elif ok and not uncertain:
            label, refs = "clear", ok
    else:
        raise Invalid("UNSUPPORTED_RULE")
    return dict(state=label, refs=refs)


def inputs(pack: Data) -> Data:
    return {
        "suite": pack["id"],
        "rule": pack["rule"],
        "cases": [{"id": c["id"], "input": c["input"]} for c in pack["cases"]],
    }


def verify(pack: Data, pin: str, predictions: Data | None = None) -> Data:
    require(
        pack["id"] == pin == digest({k: v for k, v in pack.items() if k != "id"}), "PIN_MISMATCH"
    )
    require(
        pack["revision"] == "studio-p2.1"
        and pack["split"] == "regression"
        and pack["exposed"] is True
        and pack["execution_authorized"] is False
        and pack["comparison_eligible"] is False
        and pack["metric"] == "exact_state_and_refs"
        and pack["scope"][:2] == ["CUSTOM", "trace-p1.3"]
        and pack["group"] == digest([pack["revision"], pack["scope"], pack["rule"]])
        and (pack["scope"][3] == "report") == (pack["rule"] == "claim")
        and pack["fresh"] == 0
    )
    expected = {}
    reports = set()
    origins = set()
    for c in pack["cases"]:
        key = c["id"]
        require(key == digest([pack["rule"], c["report"], c["input"]]) and key not in expected)
        actual = reference(pack["rule"], c["input"])
        require(digest(actual) == digest(c["expected"]), "REFERENCE_MISMATCH")
        require(c["report"] not in reports)
        reports.add(c["report"])
        if c["synthetic"] is True:
            require(c["source"] is None and c["review"] is None and actual["state"] == "clear")
            require(c["report"] == digest(["control", pack["rule"], pack["revision"]]))
        else:
            require(
                c["synthetic"] is False
                and c["review"]["report"] == c["report"]
                and c["review"]["issue"] == pack["group"]
                and c["review"]["seq"] > 0
            )
            require(
                (c["review"]["state"], actual["state"])
                in (("confirm", "hit"), ("control", "clear"), ("abstain", "unknown"))
            )
            if pack["rule"] == "claim":
                require(c["source"] == pack["scope"][4])
            origin = (c["source"], c["input"].get("row"))
            require(origin not in origins)
            origins.add(origin)
        expected[key] = actual
    require({"hit", "clear"} <= {x["state"] for x in expected.values()}, "MISSING_CONTROL")
    if predictions is not None:
        require(set(predictions) == {"suite", "results"} and predictions["suite"] == pin)
        results = predictions["results"]
        require(isinstance(results, dict) and set(results) == set(expected), "INCOMPLETE")
    else:
        results = expected
    mismatches = [key for key in expected if digest(expected[key]) != digest(results[key])]
    return dict(
        suite=pin,
        mode="candidate" if predictions is not None else "reference",
        cases=len(expected),
        matches=len(expected) - len(mismatches),
        mismatches=mismatches,
        status="FAIL" if mismatches else "PASS",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a pinned Studio regression suite offline")
    parser.add_argument("suite", type=Path)
    parser.add_argument("--pin", required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--inputs", action="store_true")
    args = parser.parse_args()
    try:
        pack = decode(snapshot(args.suite.absolute()))
        results = decode(snapshot(args.predictions.absolute())) if args.predictions else None
        summary = verify(pack, args.pin, results)
        print(json.dumps(inputs(pack) if args.inputs else summary, sort_keys=True))
        return int(summary["status"] != "PASS")
    except (ValueError, KeyError, TypeError, IndexError, OSError, RecursionError, AttributeError):
        print('{"status":"INVALID"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

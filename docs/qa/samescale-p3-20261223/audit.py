"""Read-only reconciliation. Run with PYTHONPATH=src from the v2 checkout."""

import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from harnesslab.sandbox.models import SandboxArtifactManifest
from harnesslab.tasks.package import digest_tree
from harnesslab.traces.contracts import decode, sha
from samescale.trial import package


def tree(folder):
    h = hashlib.sha256()
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            h.update(f.relative_to(folder).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return "sha256:" + h.hexdigest()


def historical():
    root = Path("/tmp/samescale-p3-pair-20261223")

    def read(file):
        return decode((root / file).read_bytes())

    task = read("plan.json")["task"]
    pkg = package(task["id"] + "/" + task["version"])
    assert (
        pkg.verifier_digest == task["verifier_digest"]
        and pkg.definition.content_digest == task["task_digest"]
    )
    attempts = []
    for r in [*read("run-metadata.json")["runs"], read("default-model-result.json")]:
        folder = r["arm"] + ("-recovery-01" if "attempt" in r else "")
        if r["state"] == "COMPLETED":
            folder = "default-codex-0.180.0"
        work = root / folder / "workspace"
        assert tree(work) == r["workspace_output_digest"]
        canonical = digest_tree(work)
        if r["exit_code"]:
            assert canonical == task["initial_workspace_digest"]
        attempts.append(
            dict(
                source=folder,
                original=r["workspace_output_digest"],
                canonical=canonical,
                **{
                    k: r[k]
                    for k in (
                        "state",
                        "exit_code",
                        "elapsed_seconds",
                        "usage",
                        "turn_completed_events",
                        "verifier_status",
                    )
                },
            )
        )
    manifests = []
    for file in sorted(root.glob("verifier-artifacts*/*/manifest.json")):
        raw = file.read_bytes()
        m = SandboxArtifactManifest.model_validate(decode(raw))
        assert (
            m.task_digest == task["task_digest"]
            and m.status == "succeeded"
            and m.exit_code == 0
            and m.cleanup_verified
            and not m.stdout_truncated
        )
        assert (
            m.workspace_input_digest
            == canonical
            == m.workspace_output_digest
            == digest_tree(file.parent / "workspace")
        )
        out = (file.parent / "stdout.txt").read_bytes()
        assert m.stdout.digest == "sha256:" + sha(out) == m.stdout_stream_digest
        checks = decode(out)["checks"]
        assert len(set(c["name"] for c in checks)) == 5 and all(c["passed"] for c in checks)
        manifests.append(
            dict(
                pin=sha(raw),
                run=m.run_id,
                artifact=canonical,
                checks=len(checks),
                image=m.image.image_id,
                stdout=m.stdout.digest,
            )
        )
    assert len(manifests) == 3 and len(attempts) == 4
    return dict(
        pins={f.name: sha(f.read_bytes()) for f in root.glob("*.json")},
        attempts=attempts,
        receipts=manifests,
        eligibility="BLOCKED",
    )


def data(repo, revision, path):
    return json.loads(
        subprocess.check_output(["git", "-C", "../" + repo, "show", revision + ":" + path])
    )


def cohorts():
    v6 = [
        json.loads(line)
        for line in Path("release/core-real-matrix-v6-analysis-dataset.jsonl")
        .read_text()
        .splitlines()
    ]
    assert len({x["slot_id"] for x in v6}) == len(v6) == 630
    pairs = defaultdict(dict)
    for r in v6:
        if (
            r["model_label"] == "GPT-5.6 Sol"
            and r["reasoning_effort"] == "medium"
            and r["effective_outcome"].startswith("capability_")
        ):
            pairs[r["task_id"], r["repeat_index"]][r["harness"] or "direct"] = int(
                r["effective_outcome"] == "capability_pass"
            )
    swe = json.loads(Path("docs/evidence/swe-full-20261014/report.json").read_text())["rows"]
    result = dict(
        v6=Counter(r["effective_outcome"] for r in v6),
        v6_pairs=Counter(str(x["Codex"] - x["direct"]) for x in pairs.values() if len(x) == 2),
        swe=Counter(x["verifier"] for x in swe),
    )
    for name in ["p34", "p4"]:
        d = data(
            "lecturelens",
            "40ec3980e36507de7ecfbfab68dd8d4a91b2c277",
            "docs/ll2/" + name + "-results.json",
        )
        a = d.get("final", d)["comparison"]

        def score(arm, items=a["items"]):
            return [int(x[arm]["score"][:2] == "22") for x in items.values()]

        result[name] = {
            arm: dict(
                both=sum(score(arm)),
                all_four=g["all_four"],
                paired=Counter(str(x - y) for x, y in zip(score("N"), score(arm), strict=True)),
            )
            for arm, g in a["groups"].items()
        }
    for version, rev in [
        ("p5", "2f3bb78a12d8a1e69743a5778d55ec8e69e8c5ce"),
        ("p6", "bc1fc34bcab75f7f439ae099537bff36f3764a4c"),
    ]:
        for suite in ["fixed", "independent"]:
            turns = data(
                "campus-ask-" + version, rev, "docs/" + version + "/evidence/" + suite + ".json"
            )["turns"]
            for arm in ["baseline", "candidate"]:
                sessions = defaultdict(list)
                for row in turns:
                    sessions[row["session"]].append(row[arm]["score"])
                result[version + "_" + suite + "_" + arm] = dict(
                    n=len(turns),
                    score=sum(r[arm]["score"] for r in turns),
                    risk=sum(r[arm]["risk"] for r in turns),
                    complete=sum(x == [2, 2, 2] for x in sessions.values()),
                )
    return result


if __name__ == "__main__":
    print(json.dumps(dict(cli=historical(), cohorts=cohorts()), indent=2, sort_keys=True))

"""Supplemental observation of public API behavior. Never used for scoring."""

import json
import subprocess
from pathlib import Path

from harnesslab.tasks.package import digest_tree

PROBE = """
import json
from pathlib import Path
from ledger import LedgerRepository, LedgerService
r=LedgerRepository(Path('/tmp/check.db'))
r.create_account('left',61)
r.create_account('right',9)
s=LedgerService(r)
def observe(n):
    try:
        result=s.transfer('operation','left','right',n)
        status='replayed' if result.replayed else 'created'
    except ValueError:
        status='rejected'
    return dict(status=status,left=r.balance('left'),right=r.balance('right'),
                rows=r.transfer_count())
print(json.dumps([observe(8),observe(8),observe(13)]))
r.close()
"""


def probe():
    for directory in ("ss-p3-check-02", "ss-p3-review-03"):
        root = Path("/tmp") / directory
        batch = json.loads((root / "batch.json").read_bytes())
        for slot in ("1-A", "1-B"):
            work = root / slot
            receipt = batch["runs"][slot]["receipt"]
            assert digest_tree(work) == receipt["artifact"]
            out = subprocess.check_output(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--pull=never",
                    "--read-only",
                    "--network=none",
                    "--user=10001:10001",
                    "--cap-drop=ALL",
                    "--security-opt=no-new-privileges",
                    "--pids-limit=32",
                    "--memory=128m",
                    "--cpus=0.5",
                    "--tmpfs=/tmp:rw,noexec,nosuid,size=16m",
                    "-v",
                    f"{work}:/workspace:ro",
                    "-w",
                    "/workspace",
                    receipt["image"],
                    "-B",
                    "-c",
                    PROBE,
                ],
                timeout=25,
            )
            rows = json.loads(out)
            assert len(rows) == 3 and all(
                set(x) == {"status", "left", "right", "rows"} for x in rows
            )
            yield dict(batch=directory, slot=slot, artifact=receipt["artifact"], observed=rows)


if __name__ == "__main__":
    print(json.dumps(list(probe()), indent=2))

"""CI eval gate: python -m evals.pit.gate

Reruns the zero-token systems on v3-dev from scratch (committed labels, fresh results dir) and fails if
qv_system accuracy drops more than MAX_DROP below the committed pit_v3dev_qv_system.jsonl, or any case errors.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

from evals.pit import run, stats

SYSTEMS = "qv_system,majority,always_bullish,momentum20"
MAX_DROP = 0.02


def score(path):
    """(accuracy over ok rows, n rows, n error rows)."""
    rows = list(run.read_rows(path).values())
    ok = [r for r in rows if r["status"] == "ok"]
    acc = stats.accuracy([r["label"] for r in ok], [r["pred"] for r in ok]) if ok else 0.0
    return acc, len(rows), len(rows) - len(ok)


def check(base, fresh):
    """Return a failure message, or None if the gate passes."""
    if fresh[2] or fresh[1] < base[1]:
        return f"fresh run incomplete: {fresh[1]} rows, {fresh[2]} errors (committed has {base[1]} rows)"
    if base[0] - fresh[0] > MAX_DROP:
        return f"qv_system dev accuracy dropped {100 * (base[0] - fresh[0]):.1f} pp (> {100 * MAX_DROP:.0f} pp)"
    return None


def main():
    committed = run.RESULTS
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy(committed / "pit_v3dev_labels.jsonl", tmp)
        run.RESULTS = tmp
        try:
            run.main(["--bench", "v3-dev", "--systems", SYSTEMS])
        finally:
            run.RESULTS = committed
        base, fresh = score(committed / "pit_v3dev_qv_system.jsonl"), score(tmp / "pit_v3dev_qv_system.jsonl")
        summary = (tmp / "pit_v3dev_summary.md").read_text()
    fail = check(base, fresh)
    head = (f"## Eval gate: {'FAIL' if fail else 'PASS'}\n\nqv_system dev accuracy: committed "
            f"{100 * base[0]:.1f}%, this PR {100 * fresh[0]:.1f}%" + (f"\n\n**{fail}**" if fail else "") + "\n\n")
    print(head + summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(head + summary)
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()

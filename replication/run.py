"""Offline replay from benchmark projections and fixed synthetic tables."""
from collections import Counter
from pathlib import Path
from statistics import mean
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / name) for name in ("analysis", "tables", "paper")]
import audit
import final_check
import limits
import outcomes
import refit
import snapshot
import verify


def main():
    if not __debug__:
        raise SystemExit("Enable assertions")
    runs = outcomes.reconstruct()
    assert Counter(r["label"] for r in runs) == {"APPROVE": 150, "REVISE": 8, "control": 56}
    assert len({r["look"] for r in outcomes.read("looks.csv")}) == 249
    assert sum(r["degree"] for r in runs) == 295
    assert sum(r["left"] > 0 for r in runs if r["label"] == "APPROVE") == 23
    print("Cross-Review Bench. Final tested workspaces, grouped by latest completed verdict")
    outcomes.describe(runs)
    audit.run()
    verify.data()
    final_check.timing()
    print("Synthetic recorder example")
    snapshot.demo()
    print("Synthetic forecast results")
    verify.methods()
    final_check.ratio()
    draws = verify.rows("split")
    share = mean(float(r["pool_timing"]) for r in draws) / mean(float(r["pool_joint"]) for r in draws)
    assert round(100 * share, 1) == 77.6
    print("Timing share against pooling", round(100 * share, 1), "percent of mean joint gain")
    with TemporaryDirectory() as folder:
        out = Path(folder)
        limits.laws(out)
        limits.limits(out)
        refit.run(out)
        for name in ("retention.csv", "caps.csv", "scores.csv"):
            verify.against(outcomes.D / name, out / name, 1e-7)


if __name__ == "__main__":
    main()

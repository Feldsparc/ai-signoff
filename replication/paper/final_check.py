"""Offline checks of the timing qualification, excluded cells and Equation 12."""
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import csv


ROOT = Path(__file__).resolve().parents[1]


def rows(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as src:
        return list(csv.DictReader(src))


def timing():
    looks = defaultdict(list)
    for entry in rows("analysis/looks.csv"):
        looks[entry["task"]].append(entry)
    grid = set(product(looks, ("claude", "codex"), ("agy", "claude", "codex", "none")))
    events = {r["run_id"]: r["latest_completed"] for r in rows("tables/verdicts.csv")}
    starts = {}
    for r in rows("analysis/repairs.csv"):
        task, bug, run = r["task"], r["bug"], r["run"]
        missed = [q for q in looks[task] if q["bug"] == bug and q["missed"] == "1"]
        start = int(r["started_ms"])
        # S4 pools systems. A single system may have no available look.
        assert bool(missed) == any(int(q["ended_ms"]) < start for q in missed)
        if run not in starts:
            grid.remove((task, r["fixer"], r["reviewer"]))
            starts[run] = (task, start, r["reviewer"])
    assert len(starts) == 214 and len(grid) == 10
    assert all(system != "none" for _, _, system in grid)
    ever = {t for t, group in looks.items() if any(q["missed"] == "1" for q in group)}
    assert len(ever) == 6 and sum(t in ever for t, _, _ in grid) == 2

    counts = Counter()
    for r in rows("analysis/repairs.csv"):
        if events.get(r["run"]) != "APPROVE":
            continue
        task, start, assigned = starts[r["run"]]
        systems = {q["system"] for q in looks[task]
                   if q["bug"] == r["bug"] and q["missed"] == "1"}
        if not systems:
            continue
        own = assigned in systems
        left = int(r["left"])
        counts["all", own, left] += 1
        earlier = [q for q in looks[task] if int(q["ended_ms"]) < start]
        if len(earlier) == len(looks[task]):
            counts["complete", own, left] += 1
        if not any(q["system"] == assigned for q in earlier):
            counts["unavailable", own, left] += 1
    for group, expected in [("all", (13, 19, 4, 10)), ("complete", (12, 17, 4, 9)),
                            ("unavailable", (1, 2, 0, 0))]:
        def cell(own):
            return counts[group, own, 1], counts[group, own, 1] + counts[group, own, 0]
        assert (*cell(True), *cell(False)) == expected
        print(group, "assigned and others only (retained, total)", cell(True), cell(False))
    # Endpoints by monotonicity. The minimum gap needs all missing slots
    # clean in the first group and affected in the second.
    assert F(17,31) - F(14,129) == F(1759,3999)
    print("Hypothetical only. Ten exclusions split 2 and 8. Approval risk bounds",
          F(23,160), F(33,160), "minimum gap", F(17,31) - F(14,129))


def ratio():
    # Conditional on one hit per look. The two orders of different hits
    # have the same totals, so only the three unordered cases are needed.
    p, q = F(4,5), F(1,5)
    half = F(1,2)
    cases = [(p*p, half, half+2*q), (2*p*q, half+2, half+1), (q*q, half, half+2*p)]
    assert sum(w for w, _, _ in cases) == 1
    assert sum(w*n for w,n,d in cases) == sum(w*d for w,n,d in cases) == F(57,50)
    assert sum(w*n/d for w,n,d in cases) == F(283,315)
    print("Equation 12. E[N] = E[D] = 57/50 and E[N/D] = 283/315.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    timing()
    ratio()

"""Direct checks of manuscript claims without importing the analyses."""
from collections import defaultdict
import csv
from fractions import Fraction as F
from itertools import product
from math import fsum, prod
from pathlib import Path


ROOT = Path(__file__).resolve().parent / "replication"


def rows(name):
    with (ROOT / (name + ".csv")).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def empirical():
    events = rows("tables/verdicts")
    approved = {e["run_id"] for e in events if e["latest_completed"] == "APPROVE"}
    assert len(events) == len({e["run_id"] for e in events}) == 158 and len(approved) == 150
    keys = defaultdict(set)
    for r in rows("analysis/looks"):
        if r["missed"] == "1":
            keys[r["task"]].add(r["bug"])
    assert len(keys) == 6 and all(len(group) == 1 for group in keys.values())
    repairs = defaultdict(list)
    for r in rows("analysis/repairs"):
        if r["run"] in approved:
            repairs[r["run"]].append(r)
    assert set(repairs) == approved
    affected = {k for k, group in repairs.items() if any(r["left"] == "1" for r in group)}
    exposed = {k for k, group in repairs.items() if group[0]["task"] in keys}
    assert (len(affected), len(exposed), len(affected & exposed)) == (23, 29, 17)
    for k in affected & exposed:
        assert any(r["left"] == "1" and r["bug"] in keys[r["task"]] for r in repairs[k])
    multiple = [repairs[k] for k in exposed if len(repairs[k]) > 1]
    assert len(multiple) == 24
    for missed, expected in ((True, (15, 24)), (False, (1, 33))):
        outcomes = [int(r["left"]) for group in multiple for r in group
                    if (r["bug"] in keys[r["task"]]) == missed]
        assert (sum(outcomes), len(outcomes)) == expected
    # Sensitivity only. Suppose all ten excluded grid cells had been approvals.
    grid = set(product({r["task"] for r in events}, ("claude", "codex"), ("agy", "claude", "codex")))
    grid.difference_update((e["task"], e["fixer"], e["reviewer"]) for e in events)
    missing = sum(task in keys for task, _, _ in grid)
    assert (missing, len(grid) - missing) == (2, 8)
    total = len(approved) + len(grid)
    bounds = (F(len(affected), total), F(len(affected) + len(grid), total))
    gap = F(len(affected & exposed), len(exposed) + missing) - F(
        len(affected - exposed) + len(grid) - missing, total - len(exposed) - missing)
    assert bounds == (F(23, 160), F(33, 160)) and gap == F(1759, 3999)
    linkage = rows("tables/linkage")
    assert len(linkage) == 158 and all(x["same_version"] == "unknown" for x in linkage)
    assert {x["run_id"] for x in linkage if x["verdict"] == "APPROVE"} == approved
    paper = (ROOT / "paper/manuscript.tex").read_text(encoding="utf-8")
    for phrase in ("158 scored repairs", r"23 (15.3\%)", "all 17 affected", "15 of 24",
                   "one of 33", "defect rate on approved versions remains unknown"):
        assert phrase in paper, phrase
    print("23/150 approving runs affected. No verified approved-version denominator.")


def methods():
    keep = {r["work"]: F(int(r["p1000"]), 1000) for r in rows("analysis/retention")}
    works = rows("analysis/works")
    assert len(works) == 81 and len(keep) == 19 and set(keep) <= {r["work"] for r in works}
    assert all(0 < q < 1 for q in keep.values())
    expected = sum(F(w["adverse"]) + keep.get(w["work"], 1) *
                   (F(w["observed"]) - F(w["adverse"])) for w in works)
    mass = prod(keep.values())
    assert expected < 0 and mass > F(1, 80) and round(float(100 * mass), 4) == 2.5698
    panels = [r for r in rows("tables/panels") if r["world"] == "reference"]
    caps = [r for r in rows("analysis/caps") if r["support"] == "bound"]
    assert len(panels) == len(caps) == 32 and sum(int(r["mix"]) for r in panels) == 13
    assert {r["seed"] for r in caps} == {r["seed"] for r in panels}
    assert round(fsum(float(r["pass_cap"]) for r in caps), 2) == 21.23 < 26
    paper = (ROOT / "paper/methods.tex").read_text(encoding="utf-8")
    for phrase in (r"2.5698\%", r"1.25\%", "13 of 32", "21.23", "target of 26", r"77.6\%"):
        assert phrase in paper, phrase
    print("19-work null mass 2.5698%. Mixture 13/32, upper bound 21.23 expected passes.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    empirical()
    methods()

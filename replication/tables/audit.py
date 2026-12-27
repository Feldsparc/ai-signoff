"""Reconstruct the approved-run table, prior-miss split, and sensitivity bounds."""
import csv, json, math
from collections import Counter, defaultdict
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
from statistics import mean

if not __debug__:
    raise SystemExit("enable assertions")
D = Path(__file__).resolve().parent
P = D.parent/"benchmark"


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def residual(r):
    return int(int(r["unfixed"]) > 0)


def change_rate(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["task"]].append(residual(r))
    return mean(mean(g) for g in groups.values())


def run():
    rows = table(D/"verdicts.csv")
    pairs = {(r["task"],r["fixer"],r["reviewer"]): r for r in table(P/"outside_loops.csv")
             if r["reviewer"]!="none"}
    changes = {t for t,_,_ in pairs}
    earlier = {r["task"] for r in table(P/"outside_repeats.csv")
               if set(r["key"].split())-set(r["found"].split())}
    assert len(rows)==len(pairs)==len({r["run_id"] for r in rows})==158
    assert len(changes)==28 and len(changes & earlier)==6
    for r in rows:
        p = pairs.pop((r["task"],r["fixer"],r["reviewer"]))
        assert int(r["keyed"]) == len(p["key"].split())
        assert int(r["unfixed"]) == len(set(p["key"].split())-set(p["fixed"].split()))
        assert int(r["prior_miss_task"])==int(r["task"] in earlier)
        assert r["latest_meta"] in ("absent",r["latest_completed"])
    assert not pairs
    print("Multiple sessions, overlap, conflicting, missing last metadata",
          sum(int(r["sessions"])>1 for r in rows),
          sum(int(r["overlap"]) for r in rows),
          sum(int(r["mixed_last_labels"]) for r in rows),
          Counter(r["latest_completed"] for r in rows if r["latest_meta"]=="absent"))
    a = [r for r in rows if r["latest_completed"]=="APPROVE"]
    b = [r for r in rows if r["latest_completed"]=="REVISE"]
    assert (len(a),len(b),sum(map(residual,a)),sum(map(residual,b)))==(150,8,23,4)
    assert len({r["task"] for r in a})==28
    print("filter, runs, runs with residual, bugs left, changes, affected changes, run mean, change mean")
    for label,g in [
        ("all", rows), ("approve", a), ("revise", b),
        ("one_session", [r for r in a if r["sessions"]=="1"]),
        ("agree", [r for r in a if r["mixed_last_labels"]=="0"]),
        ("no_issues", [r for r in a if r["latest_issues"]=="0"]),
        ("strict", [r for r in a if r["strict_trace_subset"]=="1"]),
        ("first_also_approve", [r for r in a if r["first_completed"]=="APPROVE"]),
        ("first_revise", [r for r in a if r["first_completed"]=="REVISE"]),
        ("prior_miss", [r for r in a if r["task"] in earlier]),
        ("never_missed", [r for r in a if r["task"] not in earlier])]:
        print(label,len(g),sum(map(residual,g)),sum(int(r["unfixed"]) for r in g),
              len({r["task"] for r in g}),len({r["task"] for r in g if residual(r)}),
              round(mean(map(residual,g)),6),round(change_rate(g),6))
    groups = [[r for r in a if (r["task"] in earlier)==k] for k in (True,False)]
    assert [(sum(map(residual,g)),len(g)) for g in groups]==[(17,29),(6,121)]
    for label in ("task","repo"):
        out = []
        for key in {r[label] for r in a}:
            u,v = [[residual(r) for r in g if r[label]!=key] for g in groups]
            out.append(mean(u)-mean(v))
        print("Drop one",label,len(out),"min max run-weighted difference",round(min(out),6),round(max(out),6))
    # Flips are changes in binary defect presence between a reviewed snapshot and the
    # final workspace. Group membership and verdict labels stay fixed.
    for k in (0,5,15,16):
        lower = min(Q(17-i,29)-Q(6+j,121) for i in range(18) for j in range(116) if i+j<=k)
        print(k,"hypothetical flips, risk interval",max(23-k,0),min(23+k,150),"of 150, smallest gap",lower)
        assert (lower<=0)==(k>=16)
    # If later edits only fix bugs, the approved version can have extra positives.
    # Every extra positive in the prior-miss group increases the gap.
    first_flip = min(j for j in range(116) if Q(6+j,121) > Q(17,29))
    assert first_flip == 65 and Q(6+first_flip-1,121) < Q(17,29)
    print("Minimum discrepancies for reversal if later edits only fix",first_flip)
    print("First and last verdicts",sorted(Counter((r["first_completed"],r["latest_completed"]) for r in rows).items()))

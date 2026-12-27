"""Recompute timing, key identity and the matched comparisons. Standard library only."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import csv

if not __debug__:
    raise SystemExit("enable assertions")
D = Path(__file__).resolve().parent


def read(name):
    with (D/name).open() as f:
        return list(csv.DictReader(f))


def reconstruct():
    standalone = defaultdict(list)
    for r in read("looks.csv"):
        standalone[r["task"],r["bug"]].append(r)
    assert len(standalone)==39
    labels = {r["run_id"]:r for r in read("../tables/verdicts.csv")}
    runs = {}
    for row in read("repairs.csv"):
        rid, task, bug = (row[k] for k in ("run","task","bug"))
        start,end = (int(row[k]) for k in ("started_ms","ended_ms"))
        looks = standalone[task,bug]
        first = [v for v in looks if int(v["ended_ms"])<start]
        last = [v for v in looks if int(v["ended_ms"])>end]
        assert len(first)+len(last)==len(looks)==len({v["look"] for v in looks})
        assert bool(sum(int(v["missed"]) for v in first))==any(int(v["missed"]) for v in looks)
        if last:
            assert (len(first),len(last))==(6,3) and {r["system"] for r in last}=={"agy"}
        reviewed = row["reviewer"]!="none"
        assert reviewed==(rid in labels)
        label = labels[rid]["latest_completed"] if reviewed else "control"
        if reviewed:
            old = labels[rid]
            assert all(row[k]==old[k] for k in ("task","fixer","reviewer"))
        signature = (task,row["fixer"],row["reviewer"],label,start,end,len(first),len(last))
        group = runs.setdefault(rid,{"fields":signature,"items":{}})
        assert group["fields"]==signature and bug not in group["items"]
        rates = {s:mean(int(v["missed"]) for v in looks if v["system"]==s)
                 for s in ("agy","claude","codex")}
        pooled = mean(rates.values())
        group["items"][bug] = (int(row["left"]),pooled,rates.get(row["reviewer"],pooled)-pooled)
    assert len(runs)==214 and len(labels)==158
    for rid,r in runs.items():
        task,fixer,reviewer,label,start,end,before,after = r.pop("fields")
        missed = [k for k,(_,m,_) in r["items"].items() if m>0]
        assert len(missed)<=1
        left = sum(y for y,_,_ in r["items"].values())
        same = sum(r["items"][k][0] for k in missed)
        if rid in labels:
            assert (len(r["items"]),left)==tuple(int(labels[rid][k]) for k in ("keyed","unfixed"))
        r.update(run=rid,task=task,fixer=fixer,reviewer=reviewer,label=label,degree=len(r["items"]),
                 before=before,after=after,miss=int(bool(missed)),same=same,left=left)
    return list(runs.values())


def describe(runs):
    late = [r for r in runs if r["after"]]
    assert (len(late),len({r["task"] for r in late}))==(11,4)
    assert Counter(r["label"] for r in late)=={"APPROVE":7,"control":4}
    print("Repairs started before all standalone looks finished",len(late),"on four changes, seven approvals and four controls")
    for label in ("APPROVE","control"):
        arm = [r for r in runs if r["label"]==label]
        for complete in (False,True):
            sample = [r for r in arm if not complete or not r["after"]]
            counts = []
            for m in (1,0):
                g = [r for r in sample if r["miss"]==m]
                if m:
                    assert all(r["same"]==int(r["left"]>0) for r in g)
                counts.append((sum(r["left"]>0 for r in g),len(g)))
            print(label,"all earlier" if complete else "all",counts)
            if label=="APPROVE":
                assert counts==([(16,26),(6,117)] if complete else [(17,29),(6,121)])
        multi = [r for r in arm if r["degree"]>1 and r["miss"]]
        groups = {r["task"] for r in multi}
        pairs = Counter((r["same"],r["left"]-r["same"]) for r in multi)
        def contrast(rows):
            return (sum(r["same"] for r in rows),len(rows),
                    sum(r["left"]-r["same"] for r in rows),sum(r["degree"]-1 for r in rows))
        print(label,"multiple keys",len(groups),"changes",contrast(multi),"joint counts",dict(pairs))
        by_work = [contrast([r for r in multi if r["task"]==k]) for k in sorted(groups)]
        print("change totals",by_work)
        print("Equal-change average of within-change differences",
              round(mean(a/n-b/m for a,n,b,m in by_work),6))
        if label=="APPROVE":
            assert contrast(multi)==(15,24,1,33) and len(groups)==5
            assert pairs=={(1,0):14,(1,1):1,(0,0):9}
            # Independently recover the missed identifiers from the previous public projection.
            original=set()
            for v in read("../benchmark/outside_repeats.csv"):
                for bug in set(v["key"].split())-set(v["found"].split()):
                    original.add((v["task"],bug,v["reviewer"]))
            assigned=Counter()
            for r in arm:
                if r["miss"]:
                    # Pooled rate plus assigned deviation is that system's rate.
                    bug, = [b for b,v in r["items"].items() if v[1]>0]
                    residual,pooled,delta=r["items"][bug]
                    flag=(r["task"],bug,r["reviewer"]) in original
                    assert flag==(pooled+delta>0)
                    assigned[flag,residual]+=1
            assert assigned=={(True,1):13,(True,0):6,(False,1):4,(False,0):6}
            print("Assigned system ever missed, same key retained",dict(assigned))
            assert sum(r["same"] for r in arm)==17
            assert sum(r["left"] for r in arm if r["miss"])==18
            assert len({r["task"] for r in arm if r["same"]})==6
            assert all(a/n>b/m for a,n,b,m in by_work)
            assert round(mean(a/n-b/m for a,n,b,m in by_work),6)==.563333
        else:
            assert contrast(multi)==(5,10,0,14) and len(groups)==5
    print("Changes by standalone miss, multiple keys",
          Counter({(m,d):len({r["task"] for r in runs if r["miss"]==m and (r["degree"]>1)==d})
                   for d in [True,False] for m in [1,0]}))

"""Reduce the two pinned public inputs to labelled outcomes and recorded clocks."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import json
import subprocess
import sys
import tarfile

SCORES = "74643f06ad0a3411592c84ca8399168e2daad2e77932c2dea58c125c17a0a705"
RUNS = "56531fdb5c2677fb7119078d7172e7b1a1ce111a71b2554d64c52dbe3f3d5899"


def save(path, columns, rows):
    with path.open("x", newline="") as out:
        w = csv.writer(out,lineterminator="\n")
        w.writerow(columns.split())
        w.writerows(rows)


def main(scores, runs, dest):
    assert sha256(scores.read_bytes()).hexdigest()==SCORES
    assert sha256(runs.read_bytes()).hexdigest()==RUNS
    records = [json.loads(s) for s in scores.read_bytes().splitlines()]
    repairs = {r["run_id"]:r for r in records if r["track"]=="C"}
    tasks = {r["task"] for r in repairs.values()}
    looks = {r["run_id"]:r for r in records if r["track"]=="A"
             and r["task"] in tasks and r["class"]=="ok"}
    assert (len(repairs),len(tasks),len(looks))==(214,28,249)
    data = defaultdict(dict)
    with subprocess.Popen(["zstd","-qdc","--",str(runs)], stdout=subprocess.PIPE) as z:
        with tarfile.open(fileobj=z.stdout,mode="r|") as archive:
            for node in archive:
                if not node.isfile():
                    continue
                parts = node.name.split("/")
                run, kind = "/".join(parts[:6]), "/".join(parts[6:])
                if (kind=="run.json" and run in looks) or (run in repairs and kind in ("run.json","tests.json")):
                    assert kind not in data[run] and node.size<4_000_000
                    data[run][kind] = json.load(archive.extractfile(node))
        assert z.wait()==0
    assert set(data)==set(looks)|set(repairs)
    keys = {}
    standalone, final = [], []
    for run,r in sorted(looks.items()):
        meta = data[run]["run.json"]
        assert meta["id"]==run and meta["task"]==r["task"]
        k = set(b["id"] for b in r["bugs"] if not b["pooled"])
        assert k==keys.setdefault(r["task"],k)
        for b in sorted(k):
            standalone.append([run,r["task"],r["reviewer"],meta["ended_ms"],b,int(b not in r["bugs_found"])])
    for run,r in sorted(repairs.items()):
        meta, tests = (data[run][name] for name in ("run.json","tests.json"))
        assert meta["id"]==run and meta["started_ms"]<meta["ended_ms"]
        assert all(meta[k]==r[k] for k in ("task","cell","orchestrator","bugs_fixed"))
        assert tests["bugs_fixed"]==r["bugs_fixed"]
        assert {b["id"] for b in tests["bugs"]}==keys[r["task"]]
        for b in sorted(tests["bugs"],key=lambda v:v["id"]):
            assert b["testable"] and not b["interrupted"]
            assert b["fixed"]==(b["id"] in r["bugs_fixed"])
            final.append([run,r["task"],r["orchestrator"],r["cell"],meta["started_ms"],
                          meta["ended_ms"],b["id"],int(not b["fixed"])])
    save(dest/"looks.csv","look task system ended_ms bug missed",standalone)
    save(dest/"repairs.csv","run task fixer reviewer started_ms ended_ms bug left",final)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    main(*map(Path,sys.argv[1:]))

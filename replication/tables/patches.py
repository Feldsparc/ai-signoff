"""Search for verbatim patch text in recorded event fields. Retain only counts."""
from collections import Counter
from pathlib import Path
import hashlib, csv, json, re, subprocess, sys, tarfile
from records import RUNS

if not __debug__:
    raise SystemExit("enable assertions")


def fields(x):
    if isinstance(x,str):
        yield x
    elif isinstance(x,(dict,list)):
        for y in (x.values() if isinstance(x,dict) else x):
            yield from fields(y)


def review(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==RUNS
    with Path(__file__).with_name("verdicts.csv").open() as f:
        rows = {r["run_id"]:r for r in csv.DictReader(f)}
    outputs, files, latest = {}, {}, {}
    with subprocess.Popen(["zstd","-qdc","--",str(path)],stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout,mode="r|") as stream:
            for member in stream:
                parts = member.name.split("/")
                rid = "/".join(parts[:6])
                if rid not in rows or not member.isfile():
                    continue
                name = parts[-1]
                if parts[6:]==["workspace.diff"]:
                    files[rid] = stream.extractfile(member).read().decode().rstrip("\n")
                if len(parts)!=9 or parts[6]!="sessions":
                    continue
                if name=="rounds.json":
                    for q in json.load(stream.extractfile(member)):
                        if (q["status"]=="completed" and q["verdict"]==rows[rid]["latest_completed"]
                                and q["completed_at"]==int(rows[rid]["last_completed_time"])):
                            assert rid not in latest
                            latest[rid] = parts[7]
                if name=="output.jsonl":
                    outputs[rid,parts[7]] = [s for line in stream.extractfile(member)
                                            for s in fields(json.loads(line)) if "diff --git " in s]
        assert p.wait()==0
    assert rows.keys()==files.keys()==latest.keys()
    counts=Counter()
    for rid,r in rows.items():
        events = outputs[rid,latest[rid]]
        patch = files[rid]
        assert patch.startswith("diff --git ")
        sections = re.split(r"\n(?=diff --git )",patch)
        exact = any(patch in s for s in events)
        allparts = all(any(piece in s for s in events) for piece in sections)
        assert not exact or allparts
        counts[r["latest_completed"],exact,allparts]+=1
    print("Verdict, full diff in one field, all file sections present, runs")
    for key,n in sorted(counts.items()):
        print(*key,n)


if __name__=="__main__":
    review(Path(sys.argv[1]))

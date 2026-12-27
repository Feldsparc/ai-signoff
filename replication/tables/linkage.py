"""Check the complete field names in the selected reviewer and test metadata.

Fail on a different schema. The recorded outcome is availability of structured
evidence, never a guess about whether two snapshots actually differ.
"""
import csv
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import sys
from records import read_meta, RUNS

D = Path(__file__).resolve().parent
# Exhaustive sets for the pinned archive. Opaque strings, including command
# output and log tails, are not attestations to the tree at a decision.
FIELDS = {
    "session": "effort infra model name reviewer rounds skill statuses",
    "event": "completed_at elapsed_seconds issue_ids issues_found round started_at status verdict",
    "summary": "base_branch effort reviewer rounds runner_version sandbox scope session_dir skill timestamp timing verdict",
    "summary.timing": "per_round total_seconds",
    "test": "bugs bugs_fixed bugs_testable visible visible_ok",
    "test.bugs[]": "code fixed id interrupted tail testable",
    "test.visible": "cmd code interrupted tail",
}


def inventory(record, path, names):
    if isinstance(record, dict):
        assert path in FIELDS and record.keys() <= set(FIELDS[path].split()), path
        names[path].update(record)
        for k, v in record.items():
            inventory(v, path+"."+k, names)
    elif isinstance(record, list):
        for v in record:
            inventory(v, path+"[]", names)


def audit(archive, target):
    assert sha256(archive.read_bytes()).hexdigest()==RUNS
    raw, _ = read_meta(archive,{})
    names = defaultdict(set)
    corpora, pins, paths, results = set(), set(), set(), []
    with (D/"verdicts.csv").open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        rid = row["run_id"]
        data = raw[rid]
        run = data["run.json"]
        assert rid==run["id"]
        corpora.add(run["corpus_sha"])
        pins.add(run["pinned"]["sha"])
        assert len(run["hex"])==8 and run["hex"] in run["workspace"]
        paths.add(run["hex"])
        tests = data["tests.json"]
        assert sum(not bug["fixed"] for bug in tests["bugs"])==int(row["unfixed"])
        inventory(tests,"test",names)
        selected = []
        for sess in data["sessions.json"]:
            prefix = "sessions/"+sess["name"]+"/"
            for ev in data[prefix+"rounds.json"]:
                if ev["status"]=="completed" and ev["completed_at"]==int(row["last_completed_time"]):
                    selected.append((sess,ev,data.get(prefix+"meta.json")))
        assert len(selected)==1
        session,event,summary = selected[0]
        assert event["verdict"]==row["latest_completed"]
        inventory(session,"session",names)
        inventory(event,"event",names)
        if summary is not None:
            assert summary["verdict"]==event["verdict"]
            assert summary["scope"] is None and summary["base_branch"] is None
            inventory(summary,"summary",names)
        # The schema above has no reviewed or tested tree field. Do not infer
        # either from an output diff, a workspace path or a common input pin.
        results.append((rid,event["verdict"],"null" if summary else "no_summary",
                        "unrecorded","unrecorded","unknown"))
    assert len(corpora)==len(pins)==1 and len(paths)==len(results)==158
    assert {k:sorted(v) for k,v in names.items()}=={k:v.split() for k,v in FIELDS.items()}
    assert Counter((r[1],r[2]) for r in results)=={
        ("APPROVE","null"):150, ("REVISE","null"):7, ("REVISE","no_summary"):1}
    with target.open("x",newline="") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(("run_id","verdict","scope_field","reviewed_tree_id","tested_tree_id","same_version"))
        w.writerows(results)
    print("Distinct corpus identifiers, pinned revisions, workspace path tokens",
          len(corpora),len(pins),len(paths))
    for name in sorted(names):
        print(name," ".join(sorted(names[name])))
    print("Scope values in selected summaries",sorted(Counter(r[2] for r in results).items()))
    print("Decisions with paired tree identifiers 0 of",len(results))
    print("Verified whole-change approvals with matching tested tree 0 of 150")
    print("Defect rate among verified whole-change approvals undefined (empty denominator)")


if __name__=="__main__":
    audit(*map(Path,sys.argv[1:]))

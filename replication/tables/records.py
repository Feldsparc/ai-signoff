"""Read only selected metadata from the pinned public release. No extraction or code execution."""
from pathlib import Path
from hashlib import sha256
from collections import Counter, defaultdict
from itertools import combinations
import json, csv, subprocess, sys, tarfile

if not __debug__:
    raise SystemExit("enable assertions")

SCORES = "74643f06ad0a3411592c84ca8399168e2daad2e77932c2dea58c125c17a0a705"
RUNS = "56531fdb5c2677fb7119078d7172e7b1a1ce111a71b2554d64c52dbe3f3d5899"


def trace(fp, fixer):
    """Filter by tool type only. No prompts, command arguments or output are retained."""
    calls = []
    for line in fp:
        entry = json.loads(line)
        kind = entry["type"]
        if fixer == "claude" and kind == "assistant":
            calls.extend((v["name"].split("__")[-1], True)
                         for v in entry["message"]["content"]
                         if isinstance(v,dict) and v.get("type") == "tool_use")
        if fixer == "codex" and kind in ("item.started", "item.completed"):
            it = entry["item"]
            if it["type"] != "agent_message":
                calls.append((it.get("tool", it["type"]), kind == "item.started"))
    requests = [j for j,(tool,start) in enumerate(calls)
                if start and tool in ("review_begin","review_reply")]
    tail = [tool for tool,_ in calls[requests[-1]+1:]] if requests else []
    return (len(requests), "review_end" in tail,
            set(tail) <= {"review_begin","review_reply","review_wait","review_end"})


def read_meta(archive, scores):
    wanted = {"run.json", "tests.json", "sessions.json", "rounds.json", "meta.json"}
    records, actions = defaultdict(dict), {}
    with subprocess.Popen(["zstd","-qdc","--",str(archive)], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout,mode="r|") as stream:
            for member in stream:
                parts = member.name.split("/")
                if not member.isfile() or parts[:3] != ["final","C","high"]:
                    continue
                rid, key = "/".join(parts[:6]), "/".join(parts[6:])
                if key == "orchestrator.jsonl" and rid in scores and scores[rid]["cell"]!="none":
                    assert rid not in actions
                    actions[rid] = trace(stream.extractfile(member), scores[rid]["orchestrator"])
                if parts[-1] in wanted:
                    assert key not in records[rid] and member.size < 4_000_000
                    records[rid][key] = json.load(stream.extractfile(member))
        assert proc.wait() == 0
    return records, actions


def project(score_path, archive, output):
    buf = score_path.read_bytes()
    assert sha256(buf).hexdigest() == SCORES and sha256(archive.read_bytes()).hexdigest() == RUNS
    scores = list(map(json.loads,buf.splitlines()))
    c = [s for s in scores if s["track"] == "C"]
    index = {s["run_id"]:s for s in c}
    assert len(c) == len(index) == 214
    standalone = [s for s in scores if s["track"]=="A" and s["class"]=="ok"]
    former, keyed = set(), {}
    for s in standalone:
        bugs = {b["id"] for b in s["bugs"] if not b["pooled"]}
        assert bugs == keyed.setdefault(s["task"], bugs)
        if bugs - set(s["bugs_found"]):
            former.add(s["task"])
    users = [s for s in standalone if s["verdict"]=="APPROVE"]
    print("Standalone readable, approved, approval with key, approval with findings",
          len(standalone),len(users),sum(bool(keyed[x["task"]]) for x in users),
          sum(bool(x["findings"]) for x in users))
    raw, actions = read_meta(archive,index)
    assert len(raw)==224 and index.keys() <= raw.keys()
    excluded = Counter(raw[k]["run.json"]["class"] for k in raw.keys()-index.keys())
    assert excluded == {"contaminated":10}
    print("Public runs, contaminated, scored, no reviewer",len(raw),sum(excluded.values()),
          len(c),sum(s["cell"]=="none" for s in c))
    projected = []
    for rid,s in sorted(index.items()):
        data = raw[rid]
        run, tests = data["run.json"], data["tests.json"]
        assert run["id"] == rid and run["class"] == s["class"] == "ok"
        assert run["turn_completed"] and not run["timed_out"]
        assert all(s[k]==run[k] for k in ["task","orchestrator","cell","bugs_fixed"])
        assert tests["bugs_fixed"] == s["bugs_fixed"]
        assert s["bugs_testable"] == len(tests["bugs"]) == len(keyed[s["task"]])
        left = sum(not b["fixed"] for b in tests["bugs"])
        assert left == len(keyed[s["task"]]-set(s["bugs_fixed"]))
        if s["cell"]=="none":
            continue
        sessions = data["sessions.json"]
        assert len(sessions)==s["sessions"]
        intervals, events, labels = [], [], []
        for session in sessions:
            name = "sessions/"+session["name"]+"/"
            rounds = data[name+"rounds.json"]
            meta = data.get(name+"meta.json", {})
            assert session["reviewer"]==s["cell"] and session["rounds"]==len(rounds)
            done = [r for r in rounds if r["status"]=="completed"
                    and r.get("verdict") in ("APPROVE","REVISE")]
            if not done:
                continue
            done.sort(key=lambda x:x["completed_at"])
            labels.append(done[-1]["verdict"])
            intervals.append((done[0]["started_at"],done[-1]["completed_at"]))
            events.extend((q,meta) for q in done)
        events.sort(key=lambda pair:pair[0]["completed_at"])
        end, meta = events[-1]
        assert len(events)==1 or events[-2][0]["completed_at"] < end["completed_at"]
        assert run["started_ms"]//1000 <= end["completed_at"] <= run["ended_ms"]//1000+1
        assert meta.get("verdict","absent") in ("absent",end["verdict"])
        # No nonempty scope or matching version pair in these event/test records.
        assert not meta.get("scope")
        for record in (meta, end, tests):
            assert not set(record).intersection({"commit","tree","tree_sha","snapshot","hash","digest","workspace_hash"})
        triggers, ended, only = actions[rid]
        projected.append(dict(run_id=rid,task=s["task"],repo=s["repo"],fixer=s["orchestrator"],
            reviewer=s["cell"],sessions=len(sessions),completed_verdicts=len(events),
            overlap=int(any(a<d and c<b for (a,b),(c,d) in combinations(intervals,2))),
            mixed_last_labels=int(len(set(labels))>1),first_completed=events[0][0]["verdict"],
            latest_completed=end["verdict"],latest_issues=end.get("issues_found"),
            latest_meta=meta.get("verdict","absent"),last_completed_time=end["completed_at"],
            runner_end_ms=run["ended_ms"],keyed=s["bugs_testable"],unfixed=left,
            regression=int(not tests["visible_ok"]),prior_miss_task=int(s["task"] in former),
            strict_trace_subset=int(len(sessions)==1 and end["verdict"]=="APPROVE"
                and triggers==len(events) and ended and only)))
    assert len(actions)==len(projected)==158
    print("Unique latest decisions, metadata present, nonempty last scope, paired version IDs",
          len(projected),sum(r["latest_meta"]!="absent" for r in projected),0,0)
    with output.open("x",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=projected[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(projected)


if __name__ == "__main__":
    project(*map(Path,sys.argv[1:]))

"""Offline reference format for *future* paired evidence. No participant or archive inputs.

Call the two writers at the respective events, each with its complete frozen
file map. The map is relative POSIX path -> (executable bit, raw bytes).
Only plain-file input trees are supported. No live directory is traversed.
"""
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",",":")).encode("ascii")


def pack(files):
    if not isinstance(files,dict) or not files:
        raise ValueError("need a nonempty tree")
    entries = []
    for path,(executable,data) in sorted(files.items()):
        p = PurePosixPath(path)
        if (not p.parts or p.is_absolute() or str(p)!=path or ".." in p.parts
                or "\x00" in path or any(str(parent) in files for parent in p.parents)):
            raise ValueError("invalid file path")
        if type(executable) is not bool or type(data) is not bytes:
            raise ValueError("need an executable flag and bytes for every file")
        entries.append([path,executable,base64.b64encode(data).decode("ascii")])
    return entries


def persist(path, run, decision, files, **info):
    if not all(isinstance(x,str) and x.strip() for x in (run,decision)):
        raise ValueError("missing run or decision")
    entries = pack(files)
    record = dict(run=run, decision=decision, files=entries,
                  tree=hashlib.sha256(canonical(entries)).hexdigest(), **info)
    with Path(path).open("xb") as out:
        out.write(canonical(record))
    return record["tree"]


def review(path, run, decision, files, scope, verdict):
    if not isinstance(scope,str) or not scope.strip() or verdict not in ("APPROVE","REVISE"):
        raise ValueError("need explicit scope and verdict")
    return persist(path,run,decision,files,event="review",scope=scope,verdict=verdict)


def test_result(path, run, decision, files, residual):
    if type(residual) is not bool:
        raise ValueError("need an observed test result")
    return persist(path,run,decision,files,event="test",residual=residual)


def read(path):
    record = json.loads(Path(path).read_bytes())
    entries = record["files"]
    files = {k:(x,base64.b64decode(data,validate=True)) for k,x,data in entries}
    if pack(files)!=entries or hashlib.sha256(canonical(entries)).hexdigest()!=record["tree"]:
        raise ValueError("inconsistent tree")
    return record


def outcome(decision_record, test_record):
    """Return the binary residual only for an eligible, byte-verified pair."""
    a,b = read(decision_record), read(test_record)
    if (a["event"]!="review" or b["event"]!="test" or a["scope"]!="whole_change"
            or a["verdict"]!="APPROVE" or type(b["residual"]) is not bool
            or not all(isinstance(a[k],str) and a[k].strip() for k in ("run","decision"))
            or any(a[k]!=b[k] for k in ("run","decision","tree","files"))):
        raise ValueError("unmatched decision, tree or scope")
    return b["residual"]


def demo():
    """Synthetic fixtures only. Missing or mismatched evidence never becomes a clean result."""
    with TemporaryDirectory() as d:
        a,b = Path(d)/"approval",Path(d)/"test"
        files = {"src/a.txt":(False,b"one"),"b.txt":(False,b"two")}
        review(a,"run","r2",files,"whole_change","APPROVE")
        test_result(b,"run","r2",dict(reversed(list(files.items()))),True)
        assert outcome(a,b) is True
        clean = Path(d)/"clean"
        test_result(clean,"run","r2",files,False)
        assert outcome(a,clean) is False
        rejected = 0
        for i,(run,key,tree) in enumerate([
            ("other","r2",files), ("run","r1",files),
            ("run","r2",dict(files,extra=(False,b""))),
            ("run","r2",{**files,"b.txt":(True,b"two")}),
            ("run","r2",{**files,"b.txt":(False,b"three")})]):
            dest=Path(d)/str(i)
            test_result(dest,run,key,tree,False)
            try:
                outcome(a,dest)
            except ValueError:
                rejected+=1
        for scope,verdict in [("","APPROVE"),("one_issue","APPROVE"),("whole_change","REVISE")]:
            dest=Path(d)/(scope+"-review")
            try:
                review(dest,"run","r2",files,scope,verdict)
                outcome(dest,b)
            except ValueError:
                rejected+=1
        assert rejected==8
        print("Synthetic snapshot check only. Two binary outcomes recovered. Eight invalid pairs excluded.")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    demo()

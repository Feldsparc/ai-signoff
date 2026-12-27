"""Verify the recorded tables offline, optionally compare them with a fresh replay."""
import csv, math, sys, re
from pathlib import Path
from fractions import Fraction as Q
from collections import defaultdict
from statistics import mean
import audit
import snapshot

if not __debug__:
    raise SystemExit("enable assertions")
D = Path(__file__).resolve().parent


def rows(k):
    return audit.table(D/(k+".csv"))


def against(old, new, tol=1e-6):
    # Exact categorical, integer and branch fields. Roundoff is allowed only on real values.
    def load(p):
        lines = p.read_text().splitlines()
        if p.suffix==".txt":
            return [line.split() for line in lines]
        return list(csv.reader(lines))
    left,right = load(old),load(new)
    assert len(left)==len(right)>1 and left[0]==right[0],new.name
    error=0.
    for x,y in zip(left[1:],right[1:]):
        assert len(x)==len(y)
        for key,a,b in zip(left[0],x,y):
            if a==b:
                continue
            assert not re.fullmatch(r"[+-]?\d+",a) and key!="bits", (new.name,key,a,b)
            delta=abs(float(a)-float(b))
            assert delta<=tol,(new.name,key,a,b)
            error=max(error,delta)
    print(old.name,len(left)-1,"rows, max absolute difference",f"{error:.2g}")


def data():
    linked = rows("linkage")
    assert len(linked)==158
    for r,v in zip(linked,rows("verdicts")):
        assert (r["run_id"],r["verdict"])==(v["run_id"],v["latest_completed"])
        assert r["scope_field"]==("no_summary" if v["latest_meta"]=="absent" else "null")
        assert r["reviewed_tree_id"]==r["tested_tree_id"]=="unrecorded"
        assert r["same_version"]=="unknown"
    print("Linked by run",len(linked),"verified scope and tree pairs 0, version rate undefined")
    x = rows("reviewed")
    y = rows("unreviewed")
    assert len(x)==217 and len(y)==78
    ids=defaultdict(list)
    for r in x:
        ids[r["task"],r["reviewer"],r["fixer"]].append(int(r["left"]))
    for r in rows("verdicts"):
        v=ids.pop((r["task"],r["reviewer"],r["fixer"]))
        assert (len(v),sum(v))==(int(r["keyed"]),int(r["unfixed"]))
    assert not ids
    for group in [x,y]:
        print("Mean held-out gain over A",len(group),{n:round(mean(float(r[n])-float(r["A"])
              for r in group),7) for n in ("B","any","C","others","separate") if n in group[0]})
    u = rows("omit")
    assert len(u)==15 and sum(float(r["deviation"])<0 for r in u)==3
    for k in ("pool","deviation"):
        v=[float(r[k]) for r in u]
        print("Pair deletion",k,min(v),max(v))


def nine_works():
    # Recover the threshold directly from the printed excesses. If exactly m
    # gaps exceed the threshold, the m largest share the remaining budget.
    rows3 = audit.table(D.parent/"examples/seed3.csv")
    observed = [Q(r["observed_excess"]) for r in rows3]
    alternate = [Q(r["alternative_excess"]) for r in rows3]
    gaps = [s-a for s,a in zip(observed,alternate)]
    assert len(gaps)==81 and min(gaps)>=0 and sum(observed)>0>sum(alternate)
    ordered = sorted(gaps,reverse=True)
    for m in range(1,len(gaps)+1):
        cap = (-sum(alternate)-sum(ordered[m:]))/m
        if cap>0 and sum(min(d,cap) for d in gaps)==-sum(alternate):
            break
    else:
        raise AssertionError("no admissible threshold")
    probs = [Q(min(1000,(1000*cap)//d) if d else 1000,1000) for d in gaps]
    assert sum(p<1 for p in probs)==9
    assert all(p==Q(int(r["observed_per_thousand"]),1000) for r,p in zip(rows3,probs))
    excess = sum(alternate)+sum(p*d for p,d in zip(probs,gaps))
    mass = math.prod(probs)
    assert excess<0 and mass>Q(1,80)
    print("Seed 3 threshold, rounded-law excess, passing mass bound",float(cap),float(excess),float(mass))


def methods():
    nine_works()
    works,loops,draws = map(rows,("six_works","six_loops","six_draws"))
    assert len(works)==81 and sum(int(w["scored"]) for w in works)==701
    assert len(loops)==62 and sum(int(l["kept"])==0 for l in loops)==55
    assert len(draws)==64 and {r["bits"] for r in draws}=={f"{i:06b}" for i in range(64)}
    assert all(r["scored"]=="701" and r["clear"]=="537" for r in draws)
    u,v = [sum(Q(w[k]) for w in works) for k in ("observed","alternate")]
    assert (u+v)<0
    for d in draws:
        assert (min(float(d[k]) for k in ("lower_pooled","lower_alike","lower_clear"))>.01)==bool(int(d["pass"]))
    assert [d["bits"] for d in draws if d["pass"]=="1"]==["000000"]
    print("Six-coin expected excess",float((u+v)/2),"expected gain",float(Q(1,100)+(u+v)/1402))
    hold = (D/"holdouts.txt").read_text().splitlines()
    split = rows("split")
    assert len(split)==len(hold)-1==16
    assert [int(s["seed"]) for s in split]==list(range(16))
    text = (D.parent/"paper"/"audits.tex").read_text().splitlines()
    registry = rows("seed_map")
    assert len(registry)==16*81
    for s in split:
        selected = [r for r in registry if r["seed"]==s["seed"]]
        old = [r for r in selected if r["role"]=="calibration"]
        new = [r for r in selected if r["role"]=="held_out"]
        assert len({r["work"] for r in selected})==len(selected)==81
        assert (len(old),len(new))==(23,58)
        assert all(r["scored"]==r["clear_scored"]=="0" for r in old)
        assert all(r["blocked"]==r["scored"] for r in new)
        assert sum(int(r["purpose_omitted"]) for r in selected)==282
        for col,key in [("scored","scored"),("clear_scored","clear")]:
            assert sum(int(r[col]) for r in new)==int(s[key])
        if s["seed"]=="3":
            assert sum(int(r["blocked"]) for r in old)==169
            assert sum(int(r["scored"]) for r in new)==532
        values = [s[k] for k in ("seed","scored","clear")]
        values += [f"${float(s['lower_'+k]):.4f}$" for k in ("pool","alike","subset","refit")]
        assert " & ".join(values)+" "+chr(92)*2 in text
    print("Seed map verified for 16 x (23 calibration + 58 held out). Seed 3 blocks 169 + 532 = 701.")
    assert [sum(float(s["lower_"+k])>.01 for s in split)
            for k in ("pool","alike","subset","refit")]==[15,15,7,8]
    assert sum(int(x.split()[2]) for x in hold[1:])==8
    assert sum(int(x.split()[6]) for x in hold[1:])==0
    for s,l in zip(split,hold[1:]):
        h = l.split()
        assert (s["seed"],s["scored"],s["clear"])==(h[0],h[1],h[7])
        for j,key in enumerate(("pool","alike","refit")):
            assert abs(float(s["lower_"+key])-float(h[8+j]))<1e-7
        for name in ("pool","alike","clear"):
            assert abs(float(s[name+"_joint"])-float(s[name+"_timing"])-float(s[name+"_count_given_time"]))<2e-10
    for key in ("pool","alike","subset","refit"):
        print(key,"cleared .01 on",[s["seed"] for s in split if float(s["lower_"+key])>.01])
    for name in ("pool","alike","clear"):
        print(name,"panel averages",*(round(mean(float(s[name+"_"+k]) for s in split),6)
              for k in ("joint","timing","count_given_time","any_given_approval")))
    panels,edits=rows("panels"),rows("first_edit")
    assert len(panels)==len({(r["world"],r["seed"]) for r in panels})==80
    ref=[r for r in panels if r["world"]=="reference"]
    assert len(ref)==len(edits)==32
    assert {s["seed"] for s in ref}=={s["seed"] for s in edits}
    for k,n in (("mix",13),("bound",16),("named",16),("h2",20),("jackknife",26)):
        assert sum(int(s[k]) for s in ref)==n
    for key,total in [("fixed",1),("one_fix",8),("fixes",13),("damage",4),("named_only",13)]:
        for s in edits:
            v=min(float(s[key+"_"+j]) for j in ("pool","alike","clear"))
            assert int(v<math.log(80))==int(s[key])
        assert sum(int(s[key]) for s in edits)==total

"""Offline work-level bounds and randomization limits from saved numerical inputs."""
import math
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations, product
from pathlib import Path
import sys
from outcomes import read
from extract import save


def laws(dest=None):
    work = read("works.csv")
    assert len(work)==len({r["work"] for r in work})==81
    count = [int(r["scored"]) for r in work]
    assert count.count(0)==5 and sum(count)==701
    before = [F(r["observed"]) for r in work]
    gaps = [x-F(r["adverse"]) for x,r in zip(before,work)]
    assert min(gaps)==0
    initial = sum(before)
    order = sorted(range(81),key=lambda i:-gaps[i])
    assert {i for i,r in enumerate(work) if int(r["fair"])}==set(order[:6])
    assert sum(gaps[i] for i in order[:5])<2*initial<sum(gaps[i] for i in order[:6])
    fair = initial-sum(gaps[i] for i in order[:6])/2
    assert round(float(fair),6)==-1.046189
    print("Six coins. Initial, alternative, expected excess, mean gain",
          *(round(float(x),9) for x in (initial,2*fair-initial,fair,F(1,100)+fair/701)))
    endings = read("endings.csv")
    assert len(endings)==len({r["loop"] for r in endings})==701
    old = {r["loop"]:r for r in read("../tables/six_loops.csv")}
    differences = []
    for r in endings:
        if r["kept"]=="0":
            assert int(r["start"])-int(r["hits"])<=int(r["new_left"])<=int(r["start"])
            assert 2<=int(r["new_round"])<=9 and float(r["adverse"])<float(r["observed"])
        else:
            assert (r["old_round"],r["old_left"])==(r["new_round"],r["new_left"])
        if r["loop"] in old:
            a=old[r["loop"]]
            if (r["new_round"],r["new_left"])!=(a["alt_round"],a["alt_left"]):
                differences.append((r["work"],r["new_round"],r["new_left"]))
    assert differences==[("cal-solutions-5","2","0")]*2
    assert sum(count[i] for i in order[:6])==len(old)==62
    assert sum(int(work[i]["changed"]) for i in order[:6])==55
    for r in work:
        g=[e for e in endings if e["work"]==r["work"]]
        assert (len(g),sum(e["kept"]=="0" for e in g))==(int(r["scored"]),int(r["changed"]))
        for k in ("observed","adverse"):
            assert abs(sum(F(e[k]) for e in g)-F(r[k]))<F(1,10**9)
    draws=read("fair.csv")
    assert len(draws)==64 and {d["bits"] for d in draws}=={"".join(b) for b in product("01",repeat=6)}
    assert all((min(float(d["lower_"+k]) for k in ("pool","equal","clear"))>.01)==
               (d["passed"]=="1")== (d["bits"]=="000000") for d in draws)
    # Solve the active-set equation using exact rational arithmetic on printed inputs.
    for n in range(1,82):
        c=(sum(gaps[i] for i in order[:n])-initial)/n
        if c>0 and sum(max(d-c,0) for d in gaps)==initial:
            break
    else:
        raise AssertionError("no solution")
    p=[min(F(1),c/d) if d else F(1) for d in gaps]
    # Check the factor identity and the unrounded attaining law on stored totals.
    minimum=[x-d for x,d in zip(before,gaps)]
    target=[a+min(d,c) for a,d in zip(minimum,gaps)]
    assert sum(target)==sum(a+q*d for a,q,d in zip(minimum,p,gaps))==0
    values=[1+(x-t)/c for x,t in zip(before,target)]
    low=[1+(a-t)/c for a,t in zip(minimum,target)]
    assert min(low)>=0 and all(v*q==1 for v,q in zip(values,p))
    assert all(l==0 or q==1 for l,q in zip(low,p))
    assert math.prod(values)*math.prod(p)==1
    print("Exact target sum and reciprocal factors verified on 81 printed work totals.")
    rounded=[F(int(u*1000),1000) for u in p]
    expected=initial-sum((1-r)*d for r,d in zip(rounded,gaps))
    switched=[i for i,r in enumerate(rounded) if r<1]
    mass=math.prod(rounded)
    assert len(switched)==19 and mass>F(2,80) and expected<0
    assert min(gaps[i] for i in switched)*5>initial
    print("19 works. Threshold, unrounded maximum mass, rounded mass, expected excess, mean gain",
          *(round(float(x),11) for x in (c,math.prod(p),mass,expected,F(1,100)+expected/701)))
    strata=defaultdict(list)
    for i,r in enumerate(work):
        strata[r["material"],r["bad"]].append(i)
    assert len(strata)==8 and all(len(g)>1 for g in strata.values())
    # Delete each work and give the other works in its stratum equal shares of
    # its weight. Two standard errors is less than the required t multiplier.
    def bound(changes):
        X=real.copy()
        for i in changes:
            X[i]-=loss[i]
        total=math.fsum(X)
        variance=0.
        for g in strata.values():
            n=len(g)
            sx=math.fsum(X[i] for i in g)
            sk=sum(count[i] for i in g)
            leave=[(total-X[i]+(sx-X[i])/(n-1))/(701-count[i]+(sk-count[i])/(n-1)) for i in g]
            avg=math.fsum(leave)/n
            variance+=(n-1)/n*math.fsum((v-avg)**2 for v in leave)
        return .01+total/701-2*math.sqrt(variance)
    real,loss=list(map(float,before)),list(map(float,gaps))
    assert bound([])>.01
    for k in range(1,5):
        values=[bound(g) for g in combinations(switched,k)]
        assert len(values)==math.comb(19,k) and max(values)<.00461
        print("Switches, number of subsets, largest upper bound",k,len(values),round(max(values),9))
    if dest is not None:
        save(dest/"retention.csv","work p1000",[[work[i]["work"],int(1000*rounded[i])] for i in switched])


def limits(dest=None):
    base={r["seed"]:r for r in read("../tables/panels.csv") if r["world"]=="reference"}
    edit={r["seed"]:r for r in read("../tables/first_edit.csv")}
    assert set(base)==set(edit)==set(map(str,range(271200,271232)))
    rows=[]
    for tag,n in zip(("fixed","one_fix","fixes","named_only","named","bound"),(1,8,13,13,16,16)):
        q=[]
        binding=Counter()
        for seed,b in sorted(base.items()):
            def exponent(k):
                return float(b[k+"_"+tag] if tag in ("named","bound") else edit[seed][tag+"_"+k])
            value,key=min((exponent(k),k) for k in ("pool","alike","clear"))
            prob=math.exp(min(0.,value-math.log(80)))
            if prob<1:
                binding[key]+=1
            if tag=="bound" and int(b["mix"]):
                assert prob==1
            q.append(prob)
            rows.append([seed,tag,key,f"{value:.11f}",f"{prob:.12f}"])
        # Collect success counts 26 and above into an absorbing state.
        pmf=[1.]+[0.]*26
        for p in q:
            pmf[26]+=p*pmf[25]
            for j in range(25,0,-1):
                pmf[j]+=p*(pmf[j-1]-pmf[j])
            pmf[0]*=1-p
        assert abs(sum(pmf)-1)<1e-12 and sum(binding.values())==n
        q.sort(reverse=True)
        dep=min(1.,min(math.fsum(q[m:])/(26-m) for m in range(26)))
        assert math.isclose(sum(min(x,dep) for x in q),26*dep) or dep==1.
        assert pmf[26]<=dep+1e-12
        print(tag,n,binding["clear"],*(f"{x:.10f}" for x in (math.fsum(q),pmf[26],dep)))
    if dest is not None:
        save(dest/"caps.csv","seed support binding negative_log_mass pass_cap",rows)


if __name__=="__main__":
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else None
    laws(dest)
    limits(dest)

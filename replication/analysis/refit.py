"""Leave out whole changes. Unit ridge on all slopes. No numerical packages required."""
from math import exp, log1p, fsum
from statistics import mean
from pathlib import Path
import sys
from outcomes import reconstruct
from extract import save

if not __debug__:
    raise SystemExit("enable assertions")


def dot(x,y):
    return sum(a*b for a,b in zip(x,y))


def solve(a,b):
    # Positive definite Hessian from the intercept and strictly penalised slopes.
    n=len(b)
    for i in range(n):
        assert a[i][i]>0
        for j in range(i+1,n):
            v=a[j][i]/a[i][i]
            b[j]-=v*b[i]
            for k in range(i+1,n):
                a[j][k]-=v*a[i][k]
    for i in reversed(range(n)):
        b[i]=(b[i]-dot(a[i][i+1:],b[i+1:]))/a[i][i]
    return b


def fit(data):
    n=len(data[0][0])
    coef=[0.]*n
    for _ in range(80):
        h=[[float(i==j and i>0) for j in range(n)] for i in range(n)]
        g=[0.]+coef[1:]
        for x,y in data:
            p=1/(1+exp(-dot(x,coef)))
            for i,u in enumerate(x):
                if u:
                    g[i]+=u*(p-y)
                    v=u*p*(1-p)
                    for j,z in enumerate(x):
                        h[i][j]+=v*z
        if max(map(abs,g))<1e-10:
            return coef
        step=solve(h,g)
        coef=[a-b for a,b in zip(coef,step)]
    raise ArithmeticError("ridge fit failed to converge")


def predict(rows, assigned):
    design=[]
    for r in rows:
        base=[1,int(r["fixer"]=="claude"),int(r["fixer"]=="codex")]
        if assigned:
            base.extend(int(r["reviewer"]==k) for k in ("agy","claude","codex"))
        base.append(r["degree"])
        for key,(y,m,d) in sorted(r["items"].items()):
            design.append((r["task"],r["run"],key,y,[base,base+[m],base+[int(m>0)]]+
                           ([base+[m,d]] if assigned else [])))
    groups=sorted(set(r[0] for r in design))
    assert len(groups)==28
    predictions=[]
    for task in groups:
        models=[fit([(x[i],y) for t,_,_,y,x in design if t!=task])
                for i in range(3+assigned)]
        for t,r,k,y,x in design:
            if task==t:
                score=[-log1p(exp((1-2*y)*dot(v,w))) for v,w in zip(x,models)]
                predictions.append([r,k,y,*score])
    return predictions


def run(dest):
    data=reconstruct()
    out=[]
    for separate in (True,False):
        for earlier in (False,True):
            sample=[r for r in data if (r["reviewer"]!="none")==separate and (not earlier or not r["after"])]
            rows=predict(sample,separate)
            def gain(i,j):
                return mean(r[i]-r[j] for r in rows)
            print("separate",int(separate),"earlier",int(earlier),len(sample),len(rows),
                  "B-A",round(gain(4,3),8),"C-B",round(gain(6,4),8) if separate else "NA",
                  "any-A",round(gain(5,3),8))
            for r in rows:
                out.append(["complete" if earlier else "all",*r[:3],*[f"{s:.11f}" for s in r[3:]],
                            *([] if separate else [""])])
    save(dest/"scores.csv","subset run bug y A B binary C",out)


if __name__=="__main__":
    run(Path(sys.argv[1]))

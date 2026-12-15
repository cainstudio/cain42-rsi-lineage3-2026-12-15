"""HO-38: hierarchical selection (top-50 singles + exhaustive pairs) and offset grammar."""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def _d(a,b): return int(a)//int(b) if b else 0
BASE={
 "sum": lambda x: sum(x), "len": lambda x: len(x), "sum_sq": lambda x: sum(v*v for v in x),
 "max": lambda x: max(x) if x else 0, "min": lambda x: min(x) if x else 0,
 "range": lambda x: (max(x)-min(x)) if x else 0, "sum_abs": lambda x: sum(abs(v) for v in x),
 "n_pos": lambda x: sum(1 for v in x if v>0), "n_neg": lambda x: sum(1 for v in x if v<0),
 "n_zero": lambda x: sum(1 for v in x if v==0),
 "sum_pos": lambda x: (sum(x)+sum(abs(v) for v in x))//2,
 "sum_neg": lambda x: (sum(abs(v) for v in x)-sum(x))//2,
}
BN=sorted(BASE)
def cands():
    out=[]
    for n in BN: out.append((n,BASE[n]))
    for n in BN: out.append((f"{n}*{n}", lambda x,_f=BASE[n]: _f(x)*_f(x)))
    for a,b in itertools.combinations(BN,2):
        out.append((f"{a}*{b}", lambda x,_a=BASE[a],_b=BASE[b]: _a(x)*_b(x)))
    for a in BN:
        for b in BN:
            if a==b: continue
            out.append((f"{a}//{b}", lambda x,_a=BASE[a],_b=BASE[b]: _d(_a(x),_b(x))))
    for a in BN:
        for b in BN:
            out.append((f"{a}//({b}*{b})", lambda x,_a=BASE[a],_b=BASE[b]: _d(_a(x),_b(x)*_b(x))))
    for a in BN:
        for b in BN:
            for c in (-2,-1,1,2):
                out.append((f"{a}//({b}{c:+d})", lambda x,_a=BASE[a],_b=BASE[b],_c=c: _d(_a(x),_b(x)+_c)))
    return out
CANDS=cands()
def attempt_hier(full_task, mech, engine_budget=250, extra_budget=20000,
                 rng=None, evaluator=None, blind_id="UNBLINDED", topk=50):
    res=attempt_empty_library_discovery_v4(full_task,mech,engine_budget,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    task=strip_hidden_for_candidate(full_task)
    x0,y0=task["train"][0]
    if not isinstance(x0,(list,tuple)) or not isinstance(y0,int): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0)); limit=engine_budget+extra_budget
    train=list(task["train"]); hold=list(task.get("adv",[]))+list(task.get("test",[])); visible=train+hold
    if len(train)<2 or len(hold)<2:
        return {"solved":False,"program_name":None,"fn":None,"total_ops":ops+1,"false_positives":fps}
    M=np.array([[f(x) for _,f in CANDS] for x,_ in visible],dtype=float)
    y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)

    def fit(cols):
        nonlocal ops
        if ops>=limit: return None
        Xtr=M[:ntr][:,cols]
        try: coef,*_=np.linalg.lstsq(Xtr,y[:ntr],rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci): return None
        if int(np.abs(ci).max())>3: return None
        res_tr=int(np.abs(np.rint(Xtr@ci)-y[:ntr]).sum())
        pred=np.rint(M[:,cols]@ci).astype(int)
        return res_tr, np.array_equal(pred[ntr:],y[ntr:].astype(int)), ci

    names=sorted(range(len(CANDS)),key=lambda k:(len(CANDS[k][0]),CANDS[k][0]))
    # singles
    scored=[]
    for k in names:
        if ops>=limit: break
        r=fit([k])
        if r is None: continue
        res_tr,hold_ok,ci=r
        if res_tr==0 and hold_ok:
            return _pack([k],ci,ops,fps,full_task,evaluator,blind_id)
        scored.append((res_tr,k))
    scored.sort()
    keep=[k for _,k in scored[:topk]]
    # pairs among keep
    for i in range(len(keep)):
        for j in range(i+1,len(keep)):
            if ops>=limit: break
            cols=[keep[i],keep[j]]
            r=fit(cols)
            if r is None: continue
            res_tr,hold_ok,ci=r
            if res_tr==0 and hold_ok:
                return _pack(cols,ci,ops,fps,full_task,evaluator,blind_id)
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":fps}
def _pack(cols,ci,ops,fps,full_task,evaluator,blind_id):
    terms=[(CANDS[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
    name="h:"+"+".join(f"{c}*{n}" for n,c in terms)
    fns=[(CANDS[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
    def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
    if evaluator is not None:
        ev=evaluator.score_candidate(blind_id,fn,full_task,reported_ops=ops,observed_ops=ops)
        if ev["false_positive"]: fps+=1
        if not ev["accepted"]:
            return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":fps}
    return {"solved":True,"program_name":name,"fn":fn,"total_ops":ops,"false_positives":fps}
SPECS=[
 {"id":"pos_minus_neg","fn":lambda x: sum(1 for v in x if v>0)-sum(1 for v in x if v<0)},
 {"id":"zero_count","fn":lambda x: sum(1 for v in x if v==0)},
 {"id":"sum_pos_minus_neg","fn":lambda x: sum(x)},
 {"id":"mean_pos","fn":lambda x: _d((sum(x)+sum(abs(v) for v in x))//2, sum(1 for v in x if v>0))},
 {"id":"pos_over_zero_plus1","fn":lambda x: _d(sum(1 for v in x if v>0), sum(1 for v in x if v==0)+1)},
 {"id":"abs_mean","fn":lambda x: _d(sum(abs(v) for v in x),len(x))},
]
def gen(r,n,Lmin,Lmax,vmax): return [[r.randint(-vmax,vmax) for _ in range(r.randint(Lmin,Lmax))] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"h|tr|{spec['id']}|{seed}"); r2=random.Random(f"h|te|{spec['id']}|{seed}")
    r3=random.Random(f"h|adv|{spec['id']}|{seed}"); r4=random.Random(f"h|sh|{spec['id']}|{seed}")
    r5=random.Random(f"h|HI|{spec['id']}|{seed+1414}")
    fn=spec["fn"]; tr=gen(r1,6,8,16,9); te=gen(r2,8,8,16,9); adv=gen(r3,8,8,16,9); sh=gen(r4,8,24,40,50); hi=gen(r5,8,24,40,50)
    return {"task_id":spec["id"],"domain":"hier","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("h")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_hier(inst,ALL,250,20000,random.Random(f"ho38|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho38"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+7400000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho38.hier.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Top-50 hierarchical pair search plus offset-denominator grammar reaches >=0.90 on the duality suite.",
         "tasks":[s["id"] for s in SPECS],"topk":50,"offsets":[-2,-1,1,2],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.90,"require_zero_fp":True}}
    pp=OUT/"RSI_HO38_HIER_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho38.hier.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"HIER_SELECTION_ROBUST" if solve>=0.90 else "HIER_SELECTION_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO38_HIER_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

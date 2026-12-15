"""HO-40: guaranteed base-pair coverage before composite search.

Stage A: test every single base feature and every pair of the 12 base features
(66 pairs) under the same fit/validation rules. This guarantees pairs such as
n_pos - n_neg are examined regardless of their single-term residual rank.
Stage B: if Stage A fails, fall back to the HO-38 hierarchical composite search.
"""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.ho38_hier import BASE, BN, SPECS, attempt_hier
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
FEATS=[(n,BASE[n]) for n in BN]
def _d(a,b): return a//b if b else 0
EXTRA_SPECS=[
 {"id":"neg_minus_zero","fn":lambda x: sum(1 for v in x if v<0)-sum(1 for v in x if v==0)},
 {"id":"sum_pos_plus_neg","fn":lambda x: (sum(x)+sum(abs(v) for v in x))//2 + (sum(abs(v) for v in x)-sum(x))//2},
]
ALL_SPECS=SPECS+EXTRA_SPECS
def attempt_paircov(inst, mech, rng, evaluator, blind_id):
    from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
    res=attempt_empty_library_discovery_v4(inst,mech,150,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0))
    task=strip_hidden_for_candidate(inst)
    x0,y0=task["train"][0]
    if not isinstance(x0,(list,tuple)) or not isinstance(y0,int): return res
    train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in FEATS] for x,_ in visible],dtype=float)
    y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
    def check(cols):
        nonlocal ops
        X=M[:ntr][:,cols]
        coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci): return None
        if int(np.abs(ci).max())>3: return None
        if not np.array_equal(np.rint(X@ci).astype(int),y[:ntr].astype(int)): return None
        pred=np.rint(M[:,cols]@ci).astype(int)
        if not np.array_equal(pred[ntr:],y[ntr:].astype(int)): return None
        return ci
    def pack(cols,ci):
        terms=[(FEATS[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        fns=[(FEATS[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        name="pc:"+"+".join(f"{c}*{n}" for n,c in terms)
        def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
        if evaluator is not None:
            ev=evaluator.score_candidate(blind_id,fn,inst,reported_ops=ops,observed_ops=ops)
            if ev["false_positive"]: fps2[0]+=1
            if not ev["accepted"]: return None
        return {"solved":True,"program_name":name,"fn":fn,"total_ops":ops,"false_positives":fps2[0]}
    fps2=[fps]
    for k in range(len(FEATS)):
        ci=check([k])
        if ci is not None:
            p=pack([k],ci)
            if p: return p
    for i,j in itertools.combinations(range(len(FEATS)),2):
        ci=check([i,j])
        if ci is not None:
            p=pack([i,j],ci)
            if p: return p
    # Stage B fallback
    r=attempt_hier(inst,mech,150,20000,random.Random(rng.random()),evaluator,blind_id)
    r["total_ops"]=int(r.get("total_ops",0))+ops
    r["false_positives"]=int(r.get("false_positives",0))+fps2[0]
    return r
def gen(r,n,Lmin,Lmax,vmax): return [[r.randint(-vmax,vmax) for _ in range(r.randint(Lmin,Lmax))] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"p|tr|{spec['id']}|{seed}"); r2=random.Random(f"p|te|{spec['id']}|{seed}")
    r3=random.Random(f"p|adv|{spec['id']}|{seed}"); r4=random.Random(f"p|sh|{spec['id']}|{seed}")
    r5=random.Random(f"p|HI|{spec['id']}|{seed+1515}")
    fn=spec["fn"]; tr=gen(r1,6,8,16,9); te=gen(r2,8,8,16,9); adv=gen(r3,8,8,16,9); sh=gen(r4,8,24,40,50); hi=gen(r5,8,24,40,50)
    return {"task_id":spec["id"],"domain":"paircov","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("pc")
    ops=solved=fp=0; per={}; progs={}
    for sp in ALL_SPECS:
        inst=build(sp,seed)
        r=attempt_paircov(inst,ALL,random.Random(f"ho40|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(ALL_SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho40"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+7600000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho40.paircov.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Explicit base-pair coverage lifts the duality suite to >=0.90 including two new tasks.",
         "tasks":[s["id"] for s in ALL_SPECS],"base_pairs":"all 66","n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.90,"require_zero_fp":True}}
    pp=OUT/"RSI_HO40_PAIRCOV_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in ALL_SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in ALL_SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho40.paircov.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"PAIRCOV_ROBUST" if solve>=0.90 else "PAIRCOV_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO40_PAIRCOV_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

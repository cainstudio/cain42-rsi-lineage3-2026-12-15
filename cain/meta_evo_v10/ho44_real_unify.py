"""HO-44: generic sequence feature layer + pair selection on the real 8-domain suite.

Question: can an automatic, type-generic sequence extractor replace the hand-built
atom/composition engine for the original list->int tasks?
"""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.domains_12_v5 import UNSEEN_8_DOMAINS, build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def longest_run(xs, pred):
    best=cur=0
    for i in range(1,len(xs)):
        if pred(xs[i],xs[i-1]): cur+=1; best=max(best,cur)
        else: cur=1
    return max(best,1) if xs else 0
def extract(xs):
    d={}
    n=len(xs) if xs else 0
    d["len"]=n; d["sum"]=sum(xs); d["sum_sq"]=sum(v*v for v in xs)
    d["max"]=max(xs) if xs else 0; d["min"]=min(xs) if xs else 0
    d["n_pos"]=sum(1 for v in xs if v>0); d["n_neg"]=sum(1 for v in xs if v<0); d["n_zero"]=sum(1 for v in xs if v==0)
    d["distinct"]=len(set(xs))
    dif=[xs[i]-xs[i-1] for i in range(1,n)]
    d["sum_abs_diff"]=sum(abs(v) for v in dif); d["max_abs_diff"]=max((abs(v) for v in dif), default=0)
    d["n_inc"]=sum(1 for v in dif if v>0); d["n_dec"]=sum(1 for v in dif if v<0); d["n_eq"]=sum(1 for v in dif if v==0)
    d["longest_inc"]=longest_run(xs, lambda a,b: a>b)
    d["longest_dec"]=longest_run(xs, lambda a,b: a<b)
    d["longest_eq"]=longest_run(xs, lambda a,b: a==b)
    pref=0; mx=mn=0
    for v in xs:
        pref+=v; mx=max(mx,pref); mn=min(mn,pref)
    d["max_prefix"]=mx; d["min_prefix"]=mn
    d["first"]=xs[0] if xs else 0; d["last"]=xs[-1] if xs else 0
    d["n_changes"]=sum(1 for i in range(1,n) if xs[i]!=xs[i-1])
    d["pos_sum"]=sum(v for v in xs if v>0); d["neg_abs_sum"]=sum(-v for v in xs if v<0)
    return d
FEATS=[(k, (lambda x,_k=k: extract(x)[_k])) for k in sorted(extract([1,2,3]))]
def attempt(inst, mech, rng, evaluator, blind_id):
    from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
    res=attempt_empty_library_discovery_v4(inst,mech,150,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0))
    task=strip_hidden_for_candidate(inst); train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in FEATS] for x,_ in visible],dtype=float)
    y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
    def check(cols):
        nonlocal ops
        X=M[:ntr][:,cols]
        try: coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci) or int(np.abs(ci).max())>3: return None
        if not np.array_equal(np.rint(X@ci).astype(int),y[:ntr].astype(int)): return None
        pred=np.rint(M[:,cols]@ci).astype(int)
        if not np.array_equal(pred[ntr:],y[ntr:].astype(int)): return None
        return ci
    def pack(cols,ci):
        terms=[(FEATS[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        fns=[(FEATS[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
        if evaluator is not None:
            ev=evaluator.score_candidate(blind_id,fn,inst,reported_ops=ops,observed_ops=ops)
            if ev["false_positive"] or not ev["accepted"]: return None
        return {"solved":True,"program_name":"ru:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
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
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":0}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("ru")
    ops=solved=total=fp=0; per={}
    for dom in UNSEEN_8_DOMAINS:
        ds=dn=0
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+991000,"ho44")
            r=attempt(inst,ALL,random.Random(f"ho44|{seed}|{dom}|{sp['id']}"),ev,bid)
            ops+=r["total_ops"]; fp+=r["false_positives"]; dn+=1; total+=1
            if r["solved"]: ds+=1; solved+=1
        per[dom]=round(ds/max(1,dn),4)
    return {"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp,"per":per}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho44"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8300000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho44.real.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"A generic sequence feature layer plus pair selection reaches >=0.75 on the real 8-domain suite.",
         "domains":list(UNSEEN_8_DOMAINS),"features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/"RSI_HO44_REAL_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={dom:round(st.fmean(r["per"][dom] for r in rows),4) for dom in UNSEEN_8_DOMAINS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho44.real.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_domain":per,
         "verdict":"REAL_UNIFY_PASS" if solve>=0.75 else "REAL_UNIFY_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO44_REAL_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_domain":per,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

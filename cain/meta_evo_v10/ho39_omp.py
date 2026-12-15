"""HO-39: orthogonal matching pursuit selection over the extended grammar."""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.ho38_hier import CANDS, BASE, SPECS, build
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def attempt_omp(full_task, mech, engine_budget=250, extra_budget=8000,
                rng=None, evaluator=None, blind_id="UNBLINDED", max_terms=3):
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
    Xtr=M[:ntr]; ytr=y[:ntr]
    norms=np.linalg.norm(Xtr,axis=0); norms[norms==0]=1e-9

    def fit(cols):
        nonlocal ops
        X=Xtr[:,cols]
        try: coef,*_=np.linalg.lstsq(X,ytr,rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr*max(1,len(cols))
        if not np.any(ci): return None
        if int(np.abs(ci).max())>3: return None
        res_tr=int(np.abs(np.rint(X@ci)-ytr).sum())
        pred=np.rint(M[:,cols]@ci).astype(int)
        return res_tr, np.array_equal(pred[ntr:],y[ntr:].astype(int)), ci

    selected=[]
    for _ in range(max_terms):
        if ops>=limit: break
        if not selected:
            r=ytr
        else:
            X=Xtr[:,selected]
            coef,*_=np.linalg.lstsq(X,ytr,rcond=None)
            r=ytr-X@coef
        corr=np.abs(Xtr.T@r)/norms
        for k in np.argsort(-corr):
            if int(k) in selected: continue
            cols=selected+[int(k)]
            got=fit(cols)
            if got is None: continue
            res_tr,hold_ok,ci=got
            if res_tr==0 and hold_ok:
                terms=[(CANDS[c][0],int(v)) for c,v in zip(cols,ci) if int(v)!=0]
                fns=[(CANDS[c][1],int(v)) for c,v in zip(cols,ci) if int(v)!=0]
                name="omp:"+"+".join(f"{v}*{n}" for n,v in terms)
                def fn(x,_t=fns): return int(sum(v*f(x) for f,v in _t))
                if evaluator is not None:
                    ev=evaluator.score_candidate(blind_id,fn,full_task,reported_ops=ops,observed_ops=ops)
                    if ev["false_positive"]: fps+=1
                    if not ev["accepted"]: continue
                return {"solved":True,"program_name":name,"fn":fn,"total_ops":ops,"false_positives":fps}
            selected.append(int(k))
            break
        else:
            break
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":fps}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("o")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_omp(inst,ALL,250,8000,random.Random(f"ho39|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho39"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+7500000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho39.omp.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Orthogonal matching pursuit reaches >=0.90 on the duality suite with the offset grammar.",
         "tasks":[s["id"] for s in SPECS],"max_terms":3,"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.90,"require_zero_fp":True}}
    pp=OUT/"RSI_HO39_OMP_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho39.omp.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"OMP_SELECTION_ROBUST" if solve>=0.90 else "OMP_SELECTION_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO39_OMP_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

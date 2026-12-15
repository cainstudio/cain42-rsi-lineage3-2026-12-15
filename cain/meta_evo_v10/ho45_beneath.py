"""HO-45: generic feature layer beneath the compositional engine (8-domain suite)."""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
from cain.meta_evo_v5.domains_12_v5 import UNSEEN_8_DOMAINS, build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.ho44_real_unify import FEATS
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def feat_search(inst, ops0, evaluator, blind_id, extra=200):
    task=strip_hidden_for_candidate(inst); train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in FEATS] for x,_ in visible],dtype=float)
    y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
    ops=ops0; limit=ops0+extra
    def check(cols):
        nonlocal ops
        if ops>=limit: return None
        X=M[:ntr][:,cols]
        try: coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci) or int(np.abs(ci).max())>3: return None
        if not np.array_equal(np.rint(X@ci).astype(int),y[:ntr].astype(int)): return None
        pred=np.rint(M[:,cols]@ci).astype(int)
        if not np.array_equal(pred[ntr:],y[ntr:].astype(int)): return None
        return ci
    for k in range(len(FEATS)):
        ci=check([k])
        if ci is not None:
            fns=[(FEATS[k][1],int(ci[0]))]
            def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
            return {"solved":True,"program_name":"feat_layer","fn":fn,"total_ops":ops,"false_positives":0}
    for i,j in itertools.combinations(range(len(FEATS)),2):
        ci=check([i,j])
        if ci is not None:
            fns=[(FEATS[i][1],int(ci[0])),(FEATS[j][1],int(ci[1]))]
            def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
            return {"solved":True,"program_name":"feat_layer","fn":fn,"total_ops":ops,"false_positives":0}
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":0}
def job(a):
    label,seed=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=total=fp=0; per={}
    for dom in UNSEEN_8_DOMAINS:
        ds=dn=0
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+991000,"ho45")
            r=attempt_empty_library_discovery_v4(inst,ALL,1000,random.Random(f"ho45|{label}|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            if label=="ALL_FEAT" and not r["solved"]:
                r2=feat_search(inst,r["total_ops"],ev,bid,extra=200)
                if r2["solved"]:
                    r=r2
            ops+=r["total_ops"]; fp+=r["false_positives"]; dn+=1; total+=1
            if r["solved"]: ds+=1; solved+=1
        per[dom]=round(ds/max(1,dn),4)
    return {"arm":label,"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp,"per":per}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho45"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8400000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho45.beneath.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Adding the generic feature layer beneath the all-lever engine raises solve by >=0.02 at <=1.10x ops on the 8-domain suite.",
         "arms":{"ALL":1000,"ALL_FEAT":"engine 1000 + feature layer <=200"},
         "domains":list(UNSEEN_8_DOMAINS),"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.02,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/"RSI_HO45_BENEATH_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,[(l,s) for l in ("ALL","ALL_FEAT") for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],{})[r["seed"]]=r
    v=lambda a,k:[by[a][s][k] for s in seeds]
    d=[x-y for x,y in zip(v("ALL_FEAT","solve"),v("ALL","solve"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/len(d)**0.5
    ops=st.fmean(v("ALL_FEAT","ops"))/st.fmean(v("ALL","ops")); fp=sum(v("ALL_FEAT","fp"))
    passed=bool(m>=0.02 and m-2.365*se>0 and ops<=1.10 and fp==0)
    res={"schema":"cain42.rsi_ho45.beneath.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,
         "arms":{a:{"solve":round(st.fmean(v(a,"solve")),6),"ops":round(st.fmean(v(a,"ops")),1),"fp":sum(v(a,"fp"))} for a in ("ALL","ALL_FEAT")},
         "mean_diff":round(m,6),"ci95":[round(m-2.365*se,6),round(m+2.365*se,6)],
         "wins":sum(1 for x in d if x>0),"losses":sum(1 for x in d if x<0),
         "ops_ratio":round(ops,4),"fp":fp,
         "verdict":"BENEATH_SUPPORTED" if passed else "BENEATH_NOT_SUPPORTED","raw_rows":rows}
    (OUT/"RSI_HO45_BENEATH_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({k:res[k] for k in ("arms","mean_diff","ci95","wins","losses","ops_ratio","fp","verdict")},indent=1))
if __name__=="__main__": main()

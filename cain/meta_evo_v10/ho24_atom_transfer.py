"""HO-24: do the new run-length/stateful atoms transfer to the 4 LODO domains?
ALL vs ALL+new atoms on algebraic/graph/sequential/dynamic, 24 fresh seeds."""
from __future__ import annotations
import hashlib, json, math, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.domains_12_v5 import build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.new_atoms import attempt_with_new_atoms
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; T4=("algebraic","graph","sequential","dynamic"); N=24
def job(a):
    label,seed=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=total=fp=0; new=0
    for dom in T4:
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+991000,"ho24")
            if label=="ALL":
                r=attempt_empty_library_discovery_v4(inst,ALL,1000,random.Random(f"ho24|a|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            else:
                r=attempt_with_new_atoms(inst,ALL,1000,300,random.Random(f"ho24|b|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
                if str(r.get("program_name","")).startswith("new:"): new+=1
            ops+=r["total_ops"]; fp+=r["false_positives"]; total+=1
            if r["solved"]: solved+=1
    return {"arm":label,"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp,"new_solves":new}
if __name__=="__main__":
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho24"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+5400000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho24.atomtransfer.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"The run-length/stateful atoms also help on the 4 LODO domains.",
         "domains":list(T4),"arms":{"ALL":1000,"ALL_NEW":1300},"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.02,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/"RSI_HO24_ATOMTRANSFER_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,[(l,s) for l in ("ALL","ALL_NEW") for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],{})[r["seed"]]=r
    v=lambda a,k:[by[a][s][k] for s in seeds]
    d=[x-y for x,y in zip(v("ALL_NEW","solve"),v("ALL","solve"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/math.sqrt(len(d))
    ops=st.fmean(v("ALL_NEW","ops"))/st.fmean(v("ALL","ops")); fp=sum(v("ALL_NEW","fp"))
    passed=bool(m>=0.02 and m-2.069*se>0 and ops<=1.10 and fp==0)
    res={"schema":"cain42.rsi_ho24.atomtransfer.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"domains":list(T4),
         "arms":{a:{"solve":round(st.fmean(v(a,"solve")),6),"ops":round(st.fmean(v(a,"ops")),1),
                    "fp":sum(v(a,"fp")),"new_solves":sum(v(a,"new_solves"))} for a in ("ALL","ALL_NEW")},
         "mean_diff":round(m,6),"ci95":[round(m-2.069*se,6),round(m+2.069*se,6)],
         "wins":sum(1 for x in d if x>0),"losses":sum(1 for x in d if x<0),
         "ops_ratio":round(ops,4),"fp":fp,
         "verdict":"ATOM_TRANSFER_PASS" if passed else "ATOM_TRANSFER_FAIL","raw_rows":rows}
    (OUT/"RSI_HO24_ATOMTRANSFER_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({k:res[k] for k in ("arms","mean_diff","ci95","wins","losses","ops_ratio","fp","verdict")},indent=1))

"""HO-19: does the static all-lever advantage transfer to never-probed domains?

Modes:
  t4 : 4 LODO/transfer domains (algebraic, graph, sequential, dynamic), 40 tasks
  e8 : 8 unseen domains, 64 tasks

Arms: ALL (all 10 levers, engine budget 1000, no meta) vs CM (universal
nonrecursive, budget 760). 24 fresh seeds per mode.
"""
from __future__ import annotations
import hashlib, json, math, multiprocessing as mp, pathlib, random, statistics as st, sys, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.domains_12_v5 import build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}
T4=("algebraic","graph","sequential","dynamic")
E8=("automata_pattern","symbolic_logic_boolean","physics_conservation_ode","information_theory_coding",
    "optimization_scheduling","causal_counterfactual","program_transformation","adversarial_nonstationary")
N=24
def job(a):
    label,seed,domains,tag=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=total=fp=0; per={}
    for dom in domains:
        ds=dn=0
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+991000,tag)
            if label=="ALL":
                r=attempt_empty_library_discovery_v4(inst,ALL,1000,random.Random(f"ho19|{tag}|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            else:
                r=run_universal_nonrecursive_search(inst,budget_ops=760,rng=random.Random(f"ho19|cm|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            ops+=r["total_ops"]; fp+=r["false_positives"]; dn+=1; total+=1
            if r["solved"]: ds+=1; solved+=1
        per[dom]=round(ds/max(1,dn),4)
    return {"arm":label,"seed":seed,"solve":round(solved/max(1,total),6),"ops":ops,"fp":fp,"per_domain":per}
def run(mode,domains,tag,base,stem):
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+tag.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+base
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":f"cain42.rsi_ho19.{mode}.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"The static all-lever engine beats CM by >=0.15 at <=1.10x ops with 0 FP on this domain set.",
         "domains":list(domains),"arms":{"ALL":1000,"CM":760},"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.15,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO19_ALL_{stem}PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=20) as pool:
        rows=pool.map(job,[(l,s,domains,tag) for l in ("ALL","CM") for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],{})[r["seed"]]=r
    v=lambda a,k:[by[a][s][k] for s in seeds]
    d=[x-y for x,y in zip(v("ALL","solve"),v("CM","solve"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/math.sqrt(len(d))
    ops=st.fmean(v("ALL","ops"))/st.fmean(v("CM","ops"))
    fp=sum(v("ALL","fp"))
    passed=bool(m>=0.15 and m-2.069*se>0 and ops<=1.10 and fp==0)
    res={"schema":f"cain42.rsi_ho19.{mode}.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),
         "rfc3161_verified":ts_ok,"tsa":tsa,"n_seeds":N,"domains":list(domains),
         "arms":{a:{"solve":round(st.fmean(v(a,"solve")),6),"ops":round(st.fmean(v(a,"ops")),1),
                    "per_domain":{dom:round(st.fmean(by[a][s]["per_domain"][dom] for s in seeds),4) for dom in domains},
                    "fp":sum(v(a,"fp"))} for a in ("ALL","CM")},
         "mean_diff":round(m,6),"ci95":[round(m-2.069*se,6),round(m+2.069*se,6)],
         "wins":sum(1 for x in d if x>0),"losses":sum(1 for x in d if x<0),
         "ops_ratio":round(ops,4),"fp":fp,
         "verdict":f"ALL_{mode.upper()}_PASS" if passed else f"ALL_{mode.upper()}_FAIL",
         "raw_rows":rows}
    (OUT/f"RSI_HO19_ALL_{stem}RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({k:res[k] for k in ("arms","mean_diff","ci95","wins","losses","ops_ratio","fp","verdict")},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="e8":
        run("e8",E8,"ho19e8",5000000,"E8_")
    else:
        run("t4",T4,"ho19t4",5000000,"T4_")

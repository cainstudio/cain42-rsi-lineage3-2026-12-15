"""Catalog coverage ceiling: does more search depth saturate below 1.0?

If solve keeps rising toward 1.0 with budget, the remaining gap is search
efficiency. If it plateaus well below 1.0, some tasks are unreachable with the
current atom/reducer catalog and new primitives are required.
"""
from __future__ import annotations
import json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.domains_8_v4 import UNSEEN_5_DOMAINS, build_task_with_hidden_split, list_domain_specs
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
ALL={k:True for k in EL_LEVER_CATALOG}
SEEDS=[8301,8302,8303,8304]; BUDGETS=[1000,3000,6000]
def job(a):
    budget,seed=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(f"ceil{budget}")
    ops=solved=total=fp=0; unsolved=[]
    for dom in UNSEEN_5_DOMAINS:
        for sp in list_domain_specs(dom):
            inst=build_task_with_hidden_split(dom,sp,seed+991000,"ho7_final_5unseen")
            r=attempt_empty_library_discovery_v4(inst,ALL,budget,random.Random(f"ho17|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            ops+=r["total_ops"]; fp+=r["false_positives"]; total+=1
            if r["solved"]: solved+=1
            else: unsolved.append(f"{dom}:{sp['id']}")
    return {"budget":budget,"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp,"unsolved":unsolved}
if __name__=="__main__":
    t0=time.time()
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,[(b,s) for b in BUDGETS for s in SEEDS],chunksize=1)
    out={}
    for b in BUDGETS:
        rs=[r for r in rows if r["budget"]==b]
        allu=sorted({u for r in rs for u in r["unsolved"]})
        out[b]={"solve":round(st.fmean(r["solve"] for r in rs),4),"ops":round(st.fmean(r["ops"] for r in rs)),
                "fp":sum(r["fp"] for r in rs),"mean_unsolved":round(st.fmean(len(r["unsolved"]) for r in rs),1),
                "ever_unsolved":len(allu),"examples":allu[:12]}
    res={"seeds":SEEDS,"budgets":BUDGETS,"conditions":out,"wall":round(time.time()-t0,1),"raw":rows}
    (OUT/"RSI_HO17_CEILING.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps(out,indent=1))

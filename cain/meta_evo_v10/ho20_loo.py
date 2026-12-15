"""HO-20: leave-one-lever-out on the 8-domain set.

Purpose: explain why the meta-discovered sparse maps (4-6 levers) underperform the
all-lever engine. If single-lever LOO deltas are small while the all-vs-sparse gap
is large, levers are complementary (coverage), and marginal-utility selection is
mis-specified.

Arms: ALL + 10 leave-one-out maps. 8 fresh seeds, 64 tasks, engine budget 1000.
"""
from __future__ import annotations
import json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.domains_12_v5 import UNSEEN_8_DOMAINS, build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
ALL={k:True for k in EL_LEVER_CATALOG}; KEYS=sorted(EL_LEVER_CATALOG)
SEEDS=[8401+i for i in range(8)]
def job(a):
    label,seed=a
    mech=dict(ALL)
    if label!="ALL":
        mech[label]=False
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=total=fp=0
    for dom in UNSEEN_8_DOMAINS:
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+991000,"ho20_loo")
            r=attempt_empty_library_discovery_v4(inst,mech,1000,random.Random(f"ho20|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            ops+=r["total_ops"]; fp+=r["false_positives"]; total+=1
            if r["solved"]: solved+=1
    return {"arm":label,"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp}
if __name__=="__main__":
    t0=time.time()
    arms=["ALL"]+KEYS
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,[(a,s) for a in arms for s in SEEDS],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],[]).append(r)
    full=st.fmean(r["solve"] for r in by["ALL"])
    out={"arms":{a:{"solve":round(st.fmean(r["solve"] for r in rs),4),
                    "delta_vs_all":round(st.fmean(r["solve"] for r in rs)-full,4),
                    "ops":round(st.fmean(r["ops"] for r in rs)),
                    "fp":sum(r["fp"] for r in rs)} for a,rs in by.items()},
         "wall":round(time.time()-t0,1),"raw":rows}
    out["max_single_lever_drop"]=min(v["delta_vs_all"] for a,v in out["arms"].items() if a!="ALL")
    (OUT/"RSI_HO20_LOO.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps({"arms":out["arms"],"max_single_lever_drop":out["max_single_lever_drop"]},indent=1))

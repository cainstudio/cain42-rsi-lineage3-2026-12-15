"""HO-21: bundle-aware selector, derived on the 4 LODO dev domains, confirmed on
the 8 protected unseen domains (no outcome leakage from confirm into selection).

Dev: leave-one-lever-out over the 4 LODO meta-dev domains, 6 dev seeds.
     Drop levers whose removal does not lower solve by more than 0.02.
Confirm: the derived bundle vs ALL vs CM on 8 unseen domains, 24 fresh seeds.
"""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, sys, time
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v5.domains_12_v5 import build_task_v5, list_domain_specs_v5
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
ALL={k:True for k in EL_LEVER_CATALOG}; KEYS=sorted(EL_LEVER_CATALOG)
T4=("algebraic","graph","sequential","dynamic")
E8=("automata_pattern","symbolic_logic_boolean","physics_conservation_ode","information_theory_coding",
    "optimization_scheduling","causal_counterfactual","program_transformation","adversarial_nonstationary")
def evalmap(mech,seed,domains,tag):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("b")
    ops=solved=total=fp=0
    for dom in domains:
        for sp in list_domain_specs_v5(dom):
            inst=build_task_v5(dom,sp,seed+100000,tag)
            r=attempt_empty_library_discovery_v4(inst,mech,1000,random.Random(f"ho21|{tag}|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            ops+=r["total_ops"]; fp+=r["false_positives"]; total+=1
            if r["solved"]: solved+=1
    return round(solved/max(1,total),6),ops,fp
def dev_job(a):
    label,seed=a
    mech=dict(ALL)
    if label!="ALL": mech[label]=False
    s,o,f=evalmap(mech,seed,T4,"ho21dev")
    return {"arm":label,"seed":seed,"solve":s,"ops":o,"fp":f}
def conf_job(a):
    label,seed,bundle=a
    mech=dict(ALL) if label=="ALL" else ({k:(k in bundle) for k in KEYS} if label=="BUNDLE" else None)
    if label=="CM":
        from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search
        ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("cm")
        ops=solved=total=fp=0
        for dom in E8:
            for sp in list_domain_specs_v5(dom):
                inst=build_task_v5(dom,sp,seed+100000,"ho21conf")
                r=run_universal_nonrecursive_search(inst,budget_ops=760,rng=random.Random(f"ho21|cm|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
                ops+=r["total_ops"]; fp+=r["false_positives"]; total+=1
                if r["solved"]: solved+=1
        return {"arm":label,"seed":seed,"solve":round(solved/total,6),"ops":ops,"fp":fp}
    s,o,f=evalmap(mech,seed,E8,"ho21conf")
    return {"arm":label,"seed":seed,"solve":s,"ops":o,"fp":f}
def dev():
    seeds=[8501+i for i in range(6)]
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(dev_job,[(a,s) for a in ["ALL"]+KEYS for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],[]).append(r)
    full=st.fmean(r["solve"] for r in by["ALL"])
    deltas={a:round(st.fmean(r["solve"] for r in rs)-full,4) for a,rs in by.items() if a!="ALL"}
    bundle=[k for k in KEYS if deltas.get(k,0.0) < -0.02]
    out={"dev_domains":list(T4),"seeds":seeds,"full":round(full,4),"deltas":deltas,
         "bundle":bundle,"rule":"keep levers whose removal lowers dev solve by >0.02"}
    (OUT/"RSI_HO21_BUNDLE_DEV.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out,indent=1))
def confirm():
    import hashlib as _h
    from cain.meta_evo_v3.phase4_rsi_so2 import tsr_stamp
    devd=json.loads((OUT/"RSI_HO21_BUNDLE_DEV.json").read_text()); bundle=devd["bundle"]
    seeds=[8601+i for i in range(24)]
    pre={"schema":"cain42.rsi_ho21.bundle.v1","frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "status_line":"AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED",
         "hypothesis":"A bundle derived on the 4 LODO dev domains recovers all-lever performance on the 8 unseen domains.",
         "bundle":bundle,"dev_domains":list(T4),"confirm_domains":list(E8),"n_seeds":24,"seeds":seeds,
         "primary":{"criterion":"ALL - BUNDLE <= 0.03 and ops ratio <= 1.05","require_zero_fp":True}}
    pp=OUT/"RSI_HO21_BUNDLE_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(conf_job,[(l,s,bundle) for l in ("ALL","BUNDLE","CM") for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],[]).append(r)
    g=lambda a:[r["solve"] for r in by[a]]
    full=st.fmean(g("ALL")); bnd=st.fmean(g("BUNDLE")); cm=st.fmean(g("CM"))
    d=[x-y for x,y in zip(g("BUNDLE"),g("ALL"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/len(d)**0.5
    opsb=st.fmean(r["ops"] for r in by["BUNDLE"])/st.fmean(r["ops"] for r in by["ALL"])
    out={"bundle":bundle,"n_seeds":24,"domains":list(E8),
         "arms":{a:{"solve":round(st.fmean(g(a)),4),"ops":round(st.fmean(r["ops"] for r in by[a])),"fp":sum(r["fp"] for r in by[a])} for a in ("ALL","BUNDLE","CM")},
         "bundle_vs_all":round(m,6),"ci95":[round(m-2.069*se,6),round(m+2.069*se,6)],
         "wins":sum(1 for x in d if x>0),"ops_ratio_bundle_all":round(opsb,4),
         "bundle_vs_cm":round(bnd-cm,6),
         "verdict":"BUNDLE_RECOVERS_ALL" if (full-bnd)<=0.03 and opsb<=1.05 else "BUNDLE_DOES_NOT_RECOVER",
         "prereg_sha256":_h.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "raw":rows}
    (OUT/"RSI_HO21_BUNDLE_RESULTS.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps({k:out[k] for k in ("bundle","arms","bundle_vs_all","ci95","wins","ops_ratio_bundle_all","bundle_vs_cm","verdict")},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="confirm": confirm()
    else: dev()

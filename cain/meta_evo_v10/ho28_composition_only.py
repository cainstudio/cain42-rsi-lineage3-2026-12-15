"""HO-28: composition-only coverage of the algorithmic atoms (direct operators disabled).
Quantifies the invention gap: tasks that cannot be expressed by composing the
available atoms with reducers."""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.novel_suite import SPECS, build_novel
from cain.meta_evo_v10.algo_atoms import attempt_with_algo
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=16
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("comp")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build_novel(sp,seed,"ho28")
        r=attempt_with_algo(inst,ALL,1000,600,random.Random(f"ho28|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid,use_direct=False)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho28"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+5800000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho28.composition.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Without the three direct operators, composition covers only the tasks expressible in the atom x reducer space.",
         "tasks":[s["id"] for s in SPECS],"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"target":"measure composition-only coverage"}}
    pp=OUT/"RSI_HO28_COMPOSITION_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho28.composition.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,
         "verdict":"COMPOSITION_ONLY_5_OF_8" if abs(solve-0.625)<1e-9 else f"COMPOSITION_ONLY_{solve}",
         "raw_rows":rows}
    (OUT/"RSI_HO28_COMPOSITION_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

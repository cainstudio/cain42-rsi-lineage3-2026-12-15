"""HO-27 confirm: algorithmic DSL extension on the novel suite."""
from __future__ import annotations
import hashlib, json, math, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.novel_suite import SPECS, build_novel
from cain.meta_evo_v10.algo_atoms import attempt_with_algo
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=16
def job(a):
    seed=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("algo")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build_novel(sp,seed,"ho27")
        r=attempt_with_algo(inst,ALL,1000,600,random.Random(f"ho27|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0
        progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho27"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+5700000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho27.algo.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Algorithmic DSL operators cover the novel class; composition handles part of it.",
         "atoms":["prime_flags","local_min_flags","inc_run_lengths","alt_signed"],
         "direct":["inversion_count","lis_length","fold_gcd"],
         "tasks":[s["id"] for s in SPECS],"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.10,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/"RSI_HO27_ALGO_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]}) for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho27.algo.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"ALGO_DSL_COVERS" if solve>=0.75 else "ALGO_DSL_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO27_ALGO_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

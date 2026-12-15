"""HO-30 confirm: derive withheld statistics by arithmetic over scalar features."""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.result_algebra import attempt_with_algebra, _pc
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=16
import sys
TAG="ho30"; BASE=6000000; STEM=""; EXTRA=500
SPECS=[
 {"id":"inc_pairs","fn":lambda x: _pc(x,"lt")},
 {"id":"non_eq_pairs","fn":lambda x: len(x)*(len(x)-1)//2 - _pc(x,"eq")},
 {"id":"non_gt_pairs","fn":lambda x: len(x)*(len(x)-1)//2 - _pc(x,"gt")},
 {"id":"shifted_sum","fn":lambda x: sum(x) - len(x)},
]
def build(spec,seed):
    r1=random.Random(f"alg|tr|{spec['id']}|{seed}"); r2=random.Random(f"alg|te|{spec['id']}|{seed}")
    r3=random.Random(f"alg|HI|{spec['id']}|{seed+999}")
    g=lambda r,n:[[r.randint(-9,9) for _ in range(r.randint(8,16))] for _ in range(n)]
    tr,te,hi=g(r1,6),g(r2,6),g(r3,8)
    adv=[[0,0,0,0],[1,2,3,4,5,6],[6,5,4,3,2,1],[2,2,2,3,3,1,1,1],[-9,9,-9,9],[0,1,4,9,16],[7]*9,[-1,3,-5,7,-9,11]]
    fn=spec["fn"]
    return {"task_id":spec["id"],"domain":"result_algebra","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("alg")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_with_algebra(inst,ALL,600,EXTRA,random.Random(f"ho30|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+TAG.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+BASE
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho30.algebra.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Arithmetic over scalar features derives withheld statistics that the flat DSL cannot express.",
         "tasks":[s["id"] for s in SPECS],"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.10,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO30_ALGEBRA{STEM}_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:3] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho30.algebra.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"RESULT_ALGEBRA_COVERS" if solve>=0.75 else "RESULT_ALGEBRA_PARTIAL","raw_rows":rows}
    (OUT/f"RSI_HO30_ALGEBRA{STEM}_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="big":
        TAG, BASE, STEM, EXTRA = "ho30big", 6100000, "_BIG", 4000
    main()

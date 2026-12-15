"""HO-35: shifted validation + bounded coefficients.

The visible holdout now includes distribution-shifted examples (longer sequences,
wider values) matching the hidden split, and coefficients are bounded to |c|<=3.
"""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.selection_v2 import attempt_with_selection
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=16
import sys
TAG="ho35"; BASE=6800000; STEM=""
def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"sum_sq_over_len_sq","fn":lambda x: _d(sum(v*v for v in x), len(x)*len(x))},
 {"id":"sum_times_range","fn":lambda x: sum(x)*((max(x)-min(x)) if x else 0)},
 {"id":"range_sq_minus_sum","fn":lambda x: ((max(x)-min(x)) if x else 0)**2 - sum(x)},
 {"id":"max_sq_over_len","fn":lambda x: _d((max(x) if x else 0)**2, len(x))},
]
def gen(r,n,Lmin,Lmax,vmax):
    return [[r.randint(-vmax,vmax) for _ in range(r.randint(Lmin,Lmax))] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"s|tr|{spec['id']}|{seed}"); r2=random.Random(f"s|te|{spec['id']}|{seed}")
    r3=random.Random(f"s|adv|{spec['id']}|{seed}"); r4=random.Random(f"s|sh|{spec['id']}|{seed}")
    r5=random.Random(f"s|HI|{spec['id']}|{seed+999}")
    fn=spec["fn"]
    tr=gen(r1,6,8,16,9); te=gen(r2,8,8,16,9); adv=gen(r3,8,8,16,9)
    shift=gen(r4,8,24,40,50)
    hi=gen(r5,8,24,40,50)
    return {"task_id":spec["id"],"domain":"shift_validation","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],
            "adv":[(x,fn(x)) for x in adv+shift],
            "test":[(x,fn(x)) for x in te],
            "hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("s")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_with_selection(inst,ALL,250,4000,random.Random(f"ho35|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+TAG.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+BASE
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho35.shift.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Shifted validation examples plus bounded coefficients make term selection reliable (>=0.95 per task).",
         "tasks":[s["id"] for s in SPECS],"holdout":"8 in-dist adv + 8 shifted + 8 in-dist test",
         "coefficient_bound":3,"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.95,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO35_SHIFT{STEM}_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho35.shift.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"SHIFT_VALIDATION_ROBUST" if min(per.values())>=0.95 else "SHIFT_VALIDATION_PARTIAL","raw_rows":rows}
    (OUT/f"RSI_HO35_SHIFT{STEM}_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="v2":
        TAG, BASE, STEM = "ho35v2", 6900000, "_V2"
    elif len(sys.argv)>1 and sys.argv[1]=="v3":
        TAG, BASE, STEM = "ho35v3", 7000000, "_V3"
    main()

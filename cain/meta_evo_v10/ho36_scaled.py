"""HO-36 confirm: scaled invention on a larger fresh suite."""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.scaled_invention import attempt_scaled
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"var_num","fn":lambda x: len(x)*sum(v*v for v in x)-sum(x)*sum(x)},
 {"id":"mean","fn":lambda x: _d(sum(x),len(x))},
 {"id":"range_sq_minus_sum","fn":lambda x: ((max(x)-min(x)) if x else 0)**2 - sum(x)},
 {"id":"len_times_range","fn":lambda x: len(x)*((max(x)-min(x)) if x else 0)},
 {"id":"abs_sum_over_len","fn":lambda x: _d(sum(abs(v) for v in x),len(x))},
 {"id":"pos_minus_neg","fn":lambda x: sum(1 for v in x if v>0)-sum(1 for v in x if v<0)},
]
def gen(r,n,Lmin,Lmax,vmax): return [[r.randint(-vmax,vmax) for _ in range(r.randint(Lmin,Lmax))] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"sc|tr|{spec['id']}|{seed}"); r2=random.Random(f"sc|te|{spec['id']}|{seed}")
    r3=random.Random(f"sc|adv|{spec['id']}|{seed}"); r4=random.Random(f"sc|sh|{spec['id']}|{seed}")
    r5=random.Random(f"sc|HI|{spec['id']}|{seed+1212}")
    fn=spec["fn"]
    tr=gen(r1,6,8,16,9); te=gen(r2,8,8,16,9); adv=gen(r3,8,8,16,9); sh=gen(r4,8,24,40,50); hi=gen(r5,8,24,40,50)
    return {"task_id":spec["id"],"domain":"scaled_invention","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("sc")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_scaled(inst,ALL,250,6000,random.Random(f"ho36|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho36"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+7100000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho36.scaled.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Beam selection with 8 base features and up to 3 terms reaches >=0.90 on a larger fresh suite.",
         "tasks":[s["id"] for s in SPECS],"beam":25,"max_terms":3,"coefficient_bound":3,
         "n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.90,"require_zero_fp":True}}
    pp=OUT/"RSI_HO36_SCALED_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho36.scaled.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"SCALED_INVENTION_ROBUST" if solve>=0.90 else "SCALED_INVENTION_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO36_SCALED_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

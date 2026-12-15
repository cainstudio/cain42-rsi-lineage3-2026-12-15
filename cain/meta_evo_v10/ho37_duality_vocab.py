"""HO-37: vocabulary invention by a generic duality/complement rule.

Rule (declared before the run):
  - if a positive-count predicate is present, add its complements:
        n_neg = count(v<0), n_zero = count(v==0)
  - if sum and sum_abs are present, add the signed decompositions:
        sum_pos = (sum + sum_abs)//2, sum_neg = (sum_abs - sum)//2

The selection machinery from HO-36 is then run unchanged on a fresh suite that
includes tasks requiring the previously missing features.
"""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
import cain.meta_evo_v10.scaled_invention as SI
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
import sys
TAG="ho37"; BASE_SEED=7200000; STEM=""

# --- build extended vocabulary from the duality rule ---
EXT = dict(SI.BASE)
EXT["n_neg"] = lambda x: sum(1 for v in x if v < 0)
EXT["n_zero"] = lambda x: sum(1 for v in x if v == 0)
EXT["sum_pos"] = lambda x: (sum(x) + sum(abs(v) for v in x)) // 2
EXT["sum_neg"] = lambda x: (sum(abs(v) for v in x) - sum(x)) // 2
SI.BASE = EXT
SI.BN = sorted(EXT)
SI.CANDS = SI._cands()

def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"pos_minus_neg","fn":lambda x: sum(1 for v in x if v>0)-sum(1 for v in x if v<0)},
 {"id":"zero_count","fn":lambda x: sum(1 for v in x if v==0)},
 {"id":"sum_pos_minus_neg","fn":lambda x: (sum(x)+sum(abs(v) for v in x))//2 - (sum(abs(v) for v in x)-sum(x))//2},
 {"id":"mean_pos","fn":lambda x: _d((sum(x)+sum(abs(v) for v in x))//2, sum(1 for v in x if v>0))},
 {"id":"pos_over_zero_plus1","fn":lambda x: _d(sum(1 for v in x if v>0), sum(1 for v in x if v==0)+1)},
 {"id":"abs_mean","fn":lambda x: _d(sum(abs(v) for v in x),len(x))},
]
def gen(r,n,Lmin,Lmax,vmax): return [[r.randint(-vmax,vmax) for _ in range(r.randint(Lmin,Lmax))] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"dv|tr|{spec['id']}|{seed}"); r2=random.Random(f"dv|te|{spec['id']}|{seed}")
    r3=random.Random(f"dv|adv|{spec['id']}|{seed}"); r4=random.Random(f"dv|sh|{spec['id']}|{seed}")
    r5=random.Random(f"dv|HI|{spec['id']}|{seed+1313}")
    fn=spec["fn"]
    tr=gen(r1,6,8,16,9); te=gen(r2,8,8,16,9); adv=gen(r3,8,8,16,9); sh=gen(r4,8,24,40,50); hi=gen(r5,8,24,40,50)
    return {"task_id":spec["id"],"domain":"duality_vocab","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("dv")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=SI.attempt_scaled(inst,ALL,250,8000,random.Random(f"ho37|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+TAG.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+BASE_SEED
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho37.duality.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"A generic complement/duality rule adds the missing base features, covering tasks that failed in HO-36.",
         "rule":"n_pos -> n_neg,n_zero ; (sum,sum_abs) -> sum_pos,sum_neg",
         "tasks":[s["id"] for s in SPECS],"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.90,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO37_DUALITY{STEM}_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho37.duality.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"DUALITY_VOCAB_ROBUST" if solve>=0.90 else "DUALITY_VOCAB_PARTIAL","raw_rows":rows}
    (OUT/f"RSI_HO37_DUALITY{STEM}_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="v2":
        TAG, BASE_SEED, STEM = "ho37v2", 7300000, "_V2"
    main()

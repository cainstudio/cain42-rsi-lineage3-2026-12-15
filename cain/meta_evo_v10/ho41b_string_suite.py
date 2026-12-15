"""HO-41b: corrected string suite — percentage targets instead of degenerate floor ratios."""
from __future__ import annotations
import hashlib, json, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.ho41_string_suite import attempt_pc, FEATS, VOW, DIG, _maxrun
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
import sys
TAG="ho41b"; BASE_SEED=7900000; STEM=""
def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"vowel_minus_digit","fn":lambda s: sum(1 for c in s if c in VOW)-sum(1 for c in s if c in DIG)},
 {"id":"distinct_plus_space","fn":lambda s: len(set(s))+s.count(" ")},
 {"id":"upper_pct","fn":lambda s: _d(sum(1 for c in s if c.isupper())*100, len(s))},
 {"id":"max_run_plus_len","fn":lambda s: _maxrun(s)+len(s)},
 {"id":"digit_pct","fn":lambda s: _d(sum(1 for c in s if c in DIG)*100, len(s))},
 {"id":"cons_minus_upper","fn":lambda s: sum(1 for c in s if c.isalpha() and c not in VOW)-sum(1 for c in s if c.isupper())},
]
ALPHA="abcdeABCDE0123 "
def gen(r,n,Lmin,Lmax): return ["".join(r.choice(ALPHA) for _ in range(r.randint(Lmin,Lmax))) for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"sb|tr|{spec['id']}|{seed}"); r2=random.Random(f"sb|te|{spec['id']}|{seed}")
    r3=random.Random(f"sb|adv|{spec['id']}|{seed}"); r4=random.Random(f"sb|sh|{spec['id']}|{seed}")
    r5=random.Random(f"sb|HI|{spec['id']}|{seed+1717}")
    fn=spec["fn"]; tr=gen(r1,6,8,16); te=gen(r2,8,8,16); adv=gen(r3,8,8,16); sh=gen(r4,8,24,40); hi=gen(r5,8,24,40)
    return {"task_id":spec["id"],"domain":"string_suite_b","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("sb")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_pc(inst,ALL,random.Random(f"ho41b|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+TAG.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+BASE_SEED
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho41b.strings.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"With non-degenerate percentage targets, the unchanged procedure reaches >=0.75 on the string suite.",
         "tasks":[s["id"] for s in SPECS],"base_features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO41B_STRINGS{STEM}_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho41b.strings.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"STRING_B_PASS" if solve>=0.75 else "STRING_B_FAIL","raw_rows":rows}
    (OUT/f"RSI_HO41B_STRINGS{STEM}_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="v2":
        TAG, BASE_SEED, STEM = "ho41bv2", 8000000, "_V2"
    main()

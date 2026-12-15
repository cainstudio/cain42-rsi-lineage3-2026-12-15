"""HO-25 confirm: ALL+new atoms vs CM on the predeclared novel function suite."""
from __future__ import annotations
import hashlib, json, math, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v5.universal_nonrec_control_v5 import run_universal_nonrecursive_search
from cain.meta_evo_v10.novel_suite import SPECS, build_novel
from cain.meta_evo_v10.new_atoms import attempt_with_new_atoms
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=16
def job(a):
    label,seed=a
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=fp=0; per={}
    for sp in SPECS:
        inst=build_novel(sp,seed,"ho25")
        if label=="ALL_NEW":
            r=attempt_with_new_atoms(inst,ALL,1000,300,random.Random(f"ho25|a|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        else:
            r=run_universal_nonrecursive_search(inst,budget_ops=760,rng=random.Random(f"ho25|cm|{seed}|{sp['id']}"),evaluator=ev,blind_id=bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]
        if r["solved"]: solved+=1
        per[sp["id"]]=1 if r["solved"] else 0
    return {"arm":label,"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho25"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+5500000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho25.novel.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"On a predeclared novel function class outside the atom vocabulary, the architecture will show a measurable coverage limit.",
         "tasks":[s["id"] for s in SPECS],"arms":{"ALL_NEW":1300,"CM":760},"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.15,"max_ops_ratio":1.10,"require_zero_fp":True}}
    pp=OUT/"RSI_HO25_NOVEL_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,[(l,s) for l in ("ALL_NEW","CM") for s in seeds],chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],{})[r["seed"]]=r
    v=lambda a,k:[by[a][s][k] for s in seeds]
    d=[x-y for x,y in zip(v("ALL_NEW","solve"),v("CM","solve"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/math.sqrt(len(d))
    ops=st.fmean(v("ALL_NEW","ops"))/st.fmean(v("CM","ops")); fp=sum(v("ALL_NEW","fp"))
    passed=bool(m>=0.15 and m-2.131*se>0 and ops<=1.10 and fp==0)
    per={sp["id"]:round(st.fmean(by["ALL_NEW"][s]["per"][sp["id"]] for s in seeds),3) for sp in SPECS}
    res={"schema":"cain42.rsi_ho25.novel.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"tasks":[s["id"] for s in SPECS],
         "arms":{a:{"solve":round(st.fmean(v(a,"solve")),6),"ops":round(st.fmean(v(a,"ops")),1),"fp":sum(v(a,"fp"))} for a in ("ALL_NEW","CM")},
         "per_task_arch":per,
         "mean_diff":round(m,6),"ci95":[round(m-2.131*se,6),round(m+2.131*se,6)],
         "wins":sum(1 for x in d if x>0),"losses":sum(1 for x in d if x<0),
         "ops_ratio":round(ops,4),"fp":fp,
         "verdict":"NOVEL_CLASS_PASS" if passed else "NOVEL_CLASS_LIMIT","raw_rows":rows}
    (OUT/"RSI_HO25_NOVEL_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({k:res[k] for k in ("arms","per_task_arch","mean_diff","ci95","wins","losses","ops_ratio","fp","verdict")},indent=1))
if __name__=="__main__": main()

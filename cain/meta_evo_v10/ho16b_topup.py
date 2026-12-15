"""HO-16b equal-op top-up: engine 600 + learned library + engine top-up to 1000."""
from __future__ import annotations
import hashlib, json, math, multiprocessing as mp, pathlib, random, statistics as st, time
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.domains_8_v4 import UNSEEN_5_DOMAINS, build_task_with_hidden_split, list_domain_specs
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4
from cain.meta_evo_v10.ho16_learned_library import modal_map, lib_candidates, try_library
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"; N=24
def run_arm(arg):
    label, seed, mech, lib = arg
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id(label)
    ops=solved=total=fp=0
    cands=lib_candidates(lib) if label.startswith("B") else []
    for dom in UNSEEN_5_DOMAINS:
        for sp in list_domain_specs(dom):
            inst=build_task_with_hidden_split(dom,sp,seed+991000,"ho7_final_5unseen")
            if label=="A_ENGINE1000":
                r=attempt_empty_library_discovery_v4(inst,mech,1000,random.Random(f"ho16b|a|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
            else:
                r=attempt_empty_library_discovery_v4(inst,mech,600,random.Random(f"ho16b|b|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
                if not r["solved"]:
                    r=try_library(inst,r,cands,ev,bid,seed,dom,sp,limit=850)
                if not r["solved"]:
                    rem=max(0,1000-int(r["total_ops"]))
                    if rem>0:
                        r2=attempt_empty_library_discovery_v4(inst,mech,rem,random.Random(f"ho16b|c|{seed}|{dom}|{sp['id']}"),evaluator=ev,blind_id=bid)
                        r={"solved":r2["solved"],"program_name":("topup:"+str(r2.get("program_name")) if r2["solved"] else None),
                           "fn":r2.get("fn"),"total_ops":r["total_ops"]+r2["total_ops"],
                           "false_positives":r["false_positives"]+r2["false_positives"]}
            ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0; total+=1
    return {"arm":label,"seed":seed,"solve":round(solved/max(1,total),6),"ops":ops,"fp":fp}
def main():
    lib=json.loads((OUT/"RSI_HO16_LIBRARY.json").read_text())["library"]; mech=modal_map()
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho16b"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+4700000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho16b.topup.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"Engine600 + learned library + engine top-up to 1000 is non-inferior to engine1000 at equal ops.",
         "library":lib,"arms":{"A_ENGINE1000":1000,"B_TOPOUT":1000},"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,
         "primary":{"contrast":"B - A","noninferiority":-0.02,"max_ops_ratio":1.05,"require_zero_fp":True}}
    pp=OUT/"RSI_HO16B_TOPOUT_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    jobs=[(l,s,mech,lib) for l in ("A_ENGINE1000","B_TOPOUT") for s in seeds]
    with mp.get_context("fork").Pool(8,maxtasksperchild=20) as pool: rows=pool.map(run_arm,jobs,chunksize=1)
    by={}
    for r in rows: by.setdefault(r["arm"],{})[r["seed"]]=r
    v=lambda a,k:[by[a][s][k] for s in seeds]
    d=[x-y for x,y in zip(v("B_TOPOUT","solve"),v("A_ENGINE1000","solve"))]
    m,sd=st.fmean(d),st.stdev(d); se=sd/math.sqrt(len(d))
    ops=st.fmean(v("B_TOPOUT","ops"))/st.fmean(v("A_ENGINE1000","ops"))
    fp=sum(v("B_TOPOUT","fp"))+sum(v("A_ENGINE1000","fp"))
    passed=bool(m>=-0.02 and ops<=1.05 and fp==0)
    res={"schema":"cain42.rsi_ho16b.topup.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),
         "rfc3161_verified":ts_ok,"tsa":tsa,"n_seeds":N,
         "arms":{a:{"solve":round(st.fmean(v(a,"solve")),6),"ops":round(st.fmean(v(a,"ops")),1),"fp":sum(v(a,"fp"))} for a in ("A_ENGINE1000","B_TOPOUT")},
         "mean_diff":round(m,6),"ci95":[round(m-2.069*se,6),round(m+2.069*se,6)],
         "wins":sum(1 for x in d if x>0),"losses":sum(1 for x in d if x<0),
         "ops_ratio":round(ops,4),"fp":fp,
         "verdict":"TOPOUT_SUPPORTED" if passed else "TOPOUT_NOT_SUPPORTED","raw_rows":rows}
    (OUT/"RSI_HO16B_TOPOUT_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({k:res[k] for k in ("arms","mean_diff","ci95","wins","losses","ops_ratio","fp","verdict")},indent=1))
if __name__=="__main__": main()

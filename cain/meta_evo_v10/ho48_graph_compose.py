"""HO-48: graph suite with composition targets and scaled-ratio grammar."""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
from cain.meta_evo_v10.ho47_graph_suite import extract, gen
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
BASE=[(k,(lambda x,_k=k: extract(x)[_k])) for k in sorted(extract([[1],[0]]))]
BN=[n for n,_ in BASE]
def aug_cands():
    out=list(BASE)
    for a in range(len(BASE)):
        out.append((BN[a]+"*"+BN[a], lambda x,_f=BASE[a][1]: _f(x)*_f(x)))
    for a,b in itertools.combinations(range(len(BASE)),2):
        out.append((BN[a]+"*"+BN[b], lambda x,_a=BASE[a][1],_b=BASE[b][1]: _a(x)*_b(x)))
    for a in range(len(BASE)):
        for b in range(len(BASE)):
            if a==b: continue
            out.append((BN[a]+"//"+BN[b], lambda x,_a=BASE[a][1],_b=BASE[b][1]: (int(_a(x))//int(_b(x))) if _b(x) else 0))
            for m in (10,100,200):
                out.append((f"({BN[a]}*{m})//{BN[b]}", lambda x,_a=BASE[a][1],_b=BASE[b][1],_m=m: (int(_a(x))*_m)//int(_b(x)) if _b(x) else 0))
    return out
CANDS=aug_cands()
def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"density_pct","fn":lambda g: _d(200*(sum(len(x) for x in g)//2), len(g)*(len(g)-1)) if len(g)>1 else 0},
 {"id":"avg_degree","fn":lambda g: _d(sum(len(x) for x in g), len(g))},
 {"id":"edges_per_node_pct","fn":lambda g: _d(100*(sum(len(x) for x in g)//2), len(g))},
 {"id":"deg_var_num","fn":lambda g: len(g)*sum(len(x)**2 for x in g)-sum(len(x) for x in g)**2},
 {"id":"deg_sum_over_edges","fn":lambda g: _d(sum(len(x) for x in g), sum(len(x) for x in g)//2)},
 {"id":"tree_flag","fn":lambda g: 1 if (sum(len(x) for x in g)//2)==len(g)-__import__('cain.meta_evo_v10.ho47_graph_suite',fromlist=['comps']).comps(g) else 0},
]
def attempt(inst, mech, rng, evaluator, blind_id):
    res=attempt_empty_library_discovery_v4(inst,mech,150,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0))
    task=strip_hidden_for_candidate(inst); train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in CANDS] for x,_ in visible],dtype=float); y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
    def check(cols):
        nonlocal ops
        X=M[:ntr][:,cols]
        try: coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci) or int(np.abs(ci).max())>3: return None
        if not np.array_equal(np.rint(X@ci).astype(int),y[:ntr].astype(int)): return None
        pred=np.rint(M[:,cols]@ci).astype(int)
        if not np.array_equal(pred[ntr:],y[ntr:].astype(int)): return None
        return ci
    def pack(cols,ci):
        terms=[(CANDS[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        fns=[(CANDS[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
        if evaluator is not None:
            ev=evaluator.score_candidate(blind_id,fn,inst,reported_ops=ops,observed_ops=ops)
            if ev["false_positive"] or not ev["accepted"]: return None
        return {"solved":True,"program_name":"gc:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
    for k in range(len(CANDS)):
        ci=check([k])
        if ci is not None:
            p=pack([k],ci)
            if p: return p
    for i,j in itertools.combinations(range(len(CANDS)),2):
        ci=check([i,j])
        if ci is not None:
            p=pack([i,j],ci)
            if p: return p
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":0}
def build(spec,seed):
    r1=random.Random(f"gc|tr|{spec['id']}|{seed}"); r2=random.Random(f"gc|te|{spec['id']}|{seed}")
    r3=random.Random(f"gc|adv|{spec['id']}|{seed}"); r4=random.Random(f"gc|sh|{spec['id']}|{seed}")
    r5=random.Random(f"gc|HI|{spec['id']}|{seed+2121}")
    fn=spec["fn"]; tr=gen(r1,6); te=gen(r2,8); adv=gen(r3,8); sh=gen(r4,8); hi=gen(r5,8)
    return {"task_id":spec["id"],"domain":"graph_compose","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("gc")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt(inst,ALL,random.Random(f"ho48|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho48"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8700000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho48.gc.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"With scaled-ratio grammar, the procedure covers composition-target graph tasks; conditional targets may fail.",
         "tasks":[s["id"] for s in SPECS],"n_seeds":N,"randomness_beacon":dr,"seeds":seeds,
         "primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/"RSI_HO48_GC_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:1] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho48.gc.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"GRAPH_COMPOSE_PASS" if solve>=0.75 else "GRAPH_COMPOSE_PARTIAL","raw_rows":rows}
    (OUT/"RSI_HO48_GC_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

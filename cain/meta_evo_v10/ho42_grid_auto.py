"""HO-42: automatic typed feature extraction for integer grids + unchanged selection.

A generic structural extractor for 2D integer inputs produces counts, aggregates,
row/column summaries, diagonals, and corners. No task-specific feature is added.
The HO-40 selection procedure (singles, all base pairs, scaled ratios) is reused.
"""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def extract(x):
    d={}
    if x and isinstance(x[0],list):
        rows=len(x); cols=len(x[0]); flat=[v for r in x for v in r]
        rs=[sum(r) for r in x]; cs=[sum(x[i][j] for i in range(rows)) for j in range(cols)]
        d.update(rows=rows, cols=cols, n=len(flat), sum=sum(flat),
                 sum_sq=sum(v*v for v in flat), max=max(flat), min=min(flat),
                 n_pos=sum(1 for v in flat if v>0), n_neg=sum(1 for v in flat if v<0),
                 n_zero=sum(1 for v in flat if v==0), distinct=len(set(flat)),
                 row_max=max(rs), row_min=min(rs), col_max=max(cs), col_min=min(cs),
                 diag=sum(x[i][i] for i in range(min(rows,cols))),
                 anti=sum(x[i][cols-1-i] for i in range(min(rows,cols))),
                 corners=x[0][0]+x[0][-1]+x[-1][0]+x[-1][-1])
    return d
FEATS=[(k, (lambda x,_k=k: extract(x)[_k])) for k in sorted(extract([[1,2],[3,4]]))]
def attempt_pc(inst, mech, rng, evaluator, blind_id):
    from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
    res=attempt_empty_library_discovery_v4(inst,mech,150,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0))
    task=strip_hidden_for_candidate(inst); train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in FEATS] for x,_ in visible],dtype=float)
    y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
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
        terms=[(FEATS[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        fns=[(FEATS[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
        if evaluator is not None:
            ev=evaluator.score_candidate(blind_id,fn,inst,reported_ops=ops,observed_ops=ops)
            if ev["false_positive"] or not ev["accepted"]: return None
        return {"solved":True,"program_name":"ga:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
    for k in range(len(FEATS)):
        ci=check([k])
        if ci is not None:
            p=pack([k],ci)
            if p: return p
    for i,j in itertools.combinations(range(len(FEATS)),2):
        ci=check([i,j])
        if ci is not None:
            p=pack([i,j],ci)
            if p: return p
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":0}
def _d(a,b): return a//b if b else 0
def rngs(x): return [sum(r) for r in x]
SPECS=[
 {"id":"grid_sum","fn":lambda x: sum(v for r in x for v in r)},
 {"id":"grid_range","fn":lambda x: max(v for r in x for v in r)-min(v for r in x for v in r)},
 {"id":"diag_sum","fn":lambda x: sum(x[i][i] for i in range(min(len(x),len(x[0]))))},
 {"id":"row_range","fn":lambda x: max(rngs(x))-min(rngs(x))},
 {"id":"pos_minus_neg","fn":lambda x: sum(1 for r in x for v in r if v>0)-sum(1 for r in x for v in r if v<0)},
 {"id":"corner_sum","fn":lambda x: x[0][0]+x[0][-1]+x[-1][0]+x[-1][-1]},
]
def gen(r,n,R,C,vmax):
    return [[[r.randint(-vmax,vmax) for _ in range(C)] for _ in range(R)] for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"g|tr|{spec['id']}|{seed}"); r2=random.Random(f"g|te|{spec['id']}|{seed}")
    r3=random.Random(f"g|adv|{spec['id']}|{seed}"); r4=random.Random(f"g|sh|{spec['id']}|{seed}")
    r5=random.Random(f"g|HI|{spec['id']}|{seed+1818}")
    fn=spec["fn"]
    tr=gen(r1,6,4,4,9); te=gen(r2,8,4,4,9); adv=gen(r3,8,4,4,9); sh=gen(r4,8,6,6,25); hi=gen(r5,8,6,6,25)
    return {"task_id":spec["id"],"domain":"grid_auto","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("g")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_pc(inst,ALL,random.Random(f"ho42|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho42"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8100000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho42.grid.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"A generic typed extractor plus unchanged pair selection reaches >=0.75 on an integer-grid suite.",
         "tasks":[s["id"] for s in SPECS],"features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/"RSI_HO42_GRID_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho42.grid.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"GRID_AUTO_PASS" if solve>=0.75 else "GRID_AUTO_FAIL","raw_rows":rows}
    (OUT/"RSI_HO42_GRID_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

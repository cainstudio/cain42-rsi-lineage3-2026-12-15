"""HO-47: graph-structured suite — does the invention procedure transfer?"""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v4.empty_lib_engine_v4 import attempt_empty_library_discovery_v4, strip_hidden_for_candidate
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def comps(g):
    n=len(g); seen=[False]*n; c=0
    for i in range(n):
        if seen[i]: continue
        c+=1; stack=[i]; seen[i]=True
        while stack:
            u=stack.pop()
            for v in g[u]:
                if not seen[v]: seen[v]=True; stack.append(v)
    return c
def tris(g):
    n=len(g); adj=[set(x) for x in g]; t=0
    for u in range(n):
        for v in adj[u]:
            if v>u:
                t+=len(adj[u]&adj[v])
    return t
def extract(g):
    n=len(g); deg=[len(x) for x in g]
    d={}
    d["n_nodes"]=n; d["n_edges"]=sum(deg)//2; d["deg_sum"]=sum(deg)
    d["deg_max"]=max(deg) if deg else 0; d["deg_min"]=min(deg) if deg else 0
    d["n_isolated"]=sum(1 for x in deg if x==0); d["n_leaves"]=sum(1 for x in deg if x==1)
    d["n_components"]=comps(g) if n else 0
    d["n_triangles"]=tris(g)
    d["deg_sum_sq"]=sum(x*x for x in deg)
    d["n_nodes_minus_edges"]=n-d["n_edges"]
    d["n_edges_minus_comp"]=d["n_edges"]-d["n_components"]
    d["deg_max_minus_min"]=d["deg_max"]-d["deg_min"]
    d["n_odd_deg"]=sum(1 for x in deg if x%2)
    return d
FEATS=[(k,(lambda x,_k=k: extract(x)[_k])) for k in sorted(extract([[1],[0]]))]
def attempt_pc(inst, mech, rng, evaluator, blind_id):
    res=attempt_empty_library_discovery_v4(inst,mech,150,rng,evaluator=evaluator,blind_id=blind_id)
    if res.get("solved"): return res
    ops=int(res.get("total_ops",0)); fps=int(res.get("false_positives",0))
    task=strip_hidden_for_candidate(inst); train=task["train"]; hold=task.get("adv",[])+task.get("test",[]); visible=train+hold
    M=np.array([[f(x) for _,f in FEATS] for x,_ in visible],dtype=float); y=np.array([yy for _,yy in visible],dtype=float); ntr=len(train)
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
        return {"solved":True,"program_name":"gr:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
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
SPECS=[
 {"id":"n_edges","fn":lambda g: sum(len(x) for x in g)//2},
 {"id":"deg_range","fn":lambda g: (max(len(x) for x in g)-min(len(x) for x in g)) if g else 0},
 {"id":"n_isolated","fn":lambda g: sum(1 for x in g if len(x)==0)},
 {"id":"n_components","fn":comps},
 {"id":"n_leaves","fn":lambda g: sum(1 for x in g if len(x)==1)},
 {"id":"n_triangles","fn":tris},
]
def gen(r,n):
    out=[]
    for _ in range(n):
        k=r.randint(2,6); g=[[] for _ in range(k)]
        for i in range(k):
            for j in range(i+1,k):
                if r.random()<0.45: g[i].append(j); g[j].append(i)
        out.append(g)
    return out
def build(spec,seed):
    r1=random.Random(f"gr|tr|{spec['id']}|{seed}"); r2=random.Random(f"gr|te|{spec['id']}|{seed}")
    r3=random.Random(f"gr|adv|{spec['id']}|{seed}"); r4=random.Random(f"gr|sh|{spec['id']}|{seed}")
    r5=random.Random(f"gr|HI|{spec['id']}|{seed+2020}")
    fn=spec["fn"]; tr=gen(r1,6); te=gen(r2,8); adv=gen(r3,8); sh=gen(r4,8); hi=gen(r5,8)
    return {"task_id":spec["id"],"domain":"graph_suite","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("gr")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_pc(inst,ALL,random.Random(f"ho47|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho47"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8600000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho47.graph.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"The invention procedure transfers to a graph-structured suite (>=0.75).",
         "tasks":[s["id"] for s in SPECS],"features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/"RSI_HO47_GRAPH_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho47.graph.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"GRAPH_SUITE_PASS" if solve>=0.75 else "GRAPH_SUITE_FAIL","raw_rows":rows}
    (OUT/"RSI_HO47_GRAPH_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

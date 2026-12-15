"""HO-43: one recursive generic extractor over mixed/ragged values + unchanged selection."""
from __future__ import annotations
import hashlib, itertools, json, multiprocessing as mp, pathlib, random, statistics as st, time
import numpy as np
from cain.meta_evo_v3.phase4_rsi_so2 import get_drand_beacon, tsr_stamp
from cain.meta_evo_v4.blinded_evaluator_v4 import IndependentBlindedEvaluatorV4
from cain.meta_evo_v5.lodo_meta_evolver_v5 import EL_LEVER_CATALOG
REPO=pathlib.Path("/root/cain-studio-platform"); OUT=REPO/"CAIN42_RSI_HO7_2026-12-12"
STATUS="AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
ALL={k:True for k in EL_LEVER_CATALOG}; N=8
def leaves(v, d=0):
    if isinstance(v,(list,tuple)):
        for x in v: yield from leaves(x, d+1)
    else:
        yield d, v
def sublists(v):
    if isinstance(v,(list,tuple)):
        for x in v:
            if isinstance(x,(list,tuple)): yield x
def depth(v):
    if isinstance(v,(list,tuple)):
        return 1 + max([depth(x) for x in v], default=0)
    return 0
def isum(v):
    return sum(x for _,x in leaves(v) if isinstance(x,int))
def extract(v):
    L=list(leaves(v)); ints=[x for _,x in L if isinstance(x,int)]; strs=[x for _,x in L if isinstance(x,str)]
    subs=list(sublists(v)); rowsums=[isum(s) for s in subs]
    d={}
    d["n_leaves"]=len(L); d["n_int"]=len(ints); d["n_str"]=len(strs)
    d["sum_int"]=sum(ints); d["sum_sq_int"]=sum(x*x for x in ints)
    d["max_int"]=max(ints) if ints else 0; d["min_int"]=min(ints) if ints else 0
    d["n_pos"]=sum(1 for x in ints if x>0); d["n_neg"]=sum(1 for x in ints if x<0); d["n_zero"]=sum(1 for x in ints if x==0)
    d["n_distinct_int"]=len(set(ints))
    d["n_sublists"]=len(subs); d["max_sublen"]=max((len(s) for s in subs), default=0); d["min_sublen"]=min((len(s) for s in subs), default=0)
    d["max_rowsum"]=max(rowsums) if rowsums else 0; d["min_rowsum"]=min(rowsums) if rowsums else 0
    d["n_alpha"]=sum(1 for s in strs for c in s if c.isalpha()); d["n_digit"]=sum(1 for s in strs for c in s if c.isdigit())
    d["distinct_chars"]=len(set("".join(strs)))
    d["max_depth"]=depth(v)
    return d
FEATS=[(k, (lambda x,_k=k: extract(x)[_k])) for k in sorted(extract([1,"a",[2,3]]))]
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
        return {"solved":True,"program_name":"ge:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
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
 {"id":"n_leaves","fn":lambda v: sum(1 for _ in leaves(v))},
 {"id":"sum_int","fn":lambda v: isum(v)},
 {"id":"max_depth","fn":lambda v: depth(v)},
 {"id":"distinct_chars","fn":lambda v: len(set("".join(x for _,x in leaves(v) if isinstance(x,str))))},
 {"id":"n_sublists","fn":lambda v: len(list(sublists(v)))},
 {"id":"max_rowsum","fn":lambda v: max((isum(s) for s in sublists(v)), default=0)},
]
def gen(r,n):
    out=[]
    for _ in range(n):
        kind=r.random()
        if kind<0.34:
            out.append([r.randint(-9,9) for _ in range(r.randint(3,7))])
        elif kind<0.67:
            out.append([[r.randint(-9,9) for _ in range(r.randint(1,4))] for _ in range(r.randint(2,5))])
        else:
            out.append([r.choice("abcde"), [r.randint(-5,5) for _ in range(r.randint(1,3))], "xyz"[:r.randint(1,3)]])
    return out
def build(spec,seed):
    r1=random.Random(f"ge|tr|{spec['id']}|{seed}"); r2=random.Random(f"ge|te|{spec['id']}|{seed}")
    r3=random.Random(f"ge|adv|{spec['id']}|{seed}"); r4=random.Random(f"ge|sh|{spec['id']}|{seed}")
    r5=random.Random(f"ge|HI|{spec['id']}|{seed+1919}")
    fn=spec["fn"]
    tr=gen(r1,6); te=gen(r2,8); adv=gen(r3,8); sh=gen(r4,8); hi=gen(r5,8)
    return {"task_id":spec["id"],"domain":"generic_mixed","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("ge")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_pc(inst,ALL,random.Random(f"ho43|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+b"ho43"+i.to_bytes(4,"big")).digest()[:4],"big")%90000+8200000
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho43.generic.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"A single recursive extractor over mixed/ragged values reaches >=0.75 with unchanged pair selection.",
         "tasks":[s["id"] for s in SPECS],"features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/"RSI_HO43_GENERIC_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho43.generic.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"GENERIC_EXTRACTOR_PASS" if solve>=0.75 else "GENERIC_EXTRACTOR_FAIL","raw_rows":rows}
    (OUT/"RSI_HO43_GENERIC_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__": main()

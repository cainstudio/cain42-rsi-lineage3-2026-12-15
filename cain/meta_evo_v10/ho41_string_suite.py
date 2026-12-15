"""HO-41: domain-generality test — same invention procedure, string inputs.

Base features are domain-specific (disclosed); the selection procedure (singles +
all base pairs + composite fallback, train-only fit, shifted holdout, |c|<=3) is
unchanged from HO-40.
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
import sys
TAG="ho41"; BASE_SEED=7700000; STEM=""
VOW=set("aeiou"); DIG=set("0123456789")
def _maxrun(s):
    if not s: return 0
    best=cur=1
    for i in range(1,len(s)):
        if s[i]==s[i-1]: cur+=1; best=max(best,cur)
        else: cur=1
    return best
FEATS=[
 ("len", lambda s: len(s)),
 ("n_vowel", lambda s: sum(1 for c in s if c in VOW)),
 ("n_cons", lambda s: sum(1 for c in s if c.isalpha() and c not in VOW)),
 ("n_digit", lambda s: sum(1 for c in s if c in DIG)),
 ("n_upper", lambda s: sum(1 for c in s if c.isupper())),
 ("n_space", lambda s: s.count(" ")),
 ("n_distinct", lambda s: len(set(s))),
 ("max_run", _maxrun),
 ("sum_ord", lambda s: sum(ord(c) for c in s)),
 ("first_ord", lambda s: ord(s[0]) if s else 0),
 ("last_ord", lambda s: ord(s[-1]) if s else 0),
 ("n_alpha", lambda s: sum(1 for c in s if c.isalpha())),
]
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
            if ev["false_positive"]: return None
            if not ev["accepted"]: return None
        return {"solved":True,"program_name":"sp:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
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
    # Stage B: augmented grammar (products, guarded ratios, squares)
    aug=list(FEATS)
    for a in range(len(FEATS)):
        aug.append((FEATS[a][0]+"*"+FEATS[a][0], lambda x,_f=FEATS[a][1]: _f(x)*_f(x)))
    for a,b in itertools.combinations(range(len(FEATS)),2):
        aug.append((FEATS[a][0]+"*"+FEATS[b][0], lambda x,_a=FEATS[a][1],_b=FEATS[b][1]: _a(x)*_b(x)))
    for a in range(len(FEATS)):
        for b in range(len(FEATS)):
            if a==b: continue
            aug.append((FEATS[a][0]+"//"+FEATS[b][0], lambda x,_a=FEATS[a][1],_b=FEATS[b][1]: (int(_a(x))//int(_b(x))) if _b(x) else 0))
            for _m in (10,100,1000):
                aug.append((f"({FEATS[a][0]}*{_m})//{FEATS[b][0]}", lambda x,_a=FEATS[a][1],_b=FEATS[b][1],_m=_m: (int(_a(x))*_m)//int(_b(x)) if _b(x) else 0))
    MA=np.array([[f(x) for _,f in aug] for x,_ in visible],dtype=float)
    def checkA(cols):
        nonlocal ops
        X=MA[:ntr][:,cols]
        try: coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        except Exception: return None
        ci=np.rint(coef).astype(int); ops+=ntr
        if not np.any(ci) or int(np.abs(ci).max())>3: return None
        if not np.array_equal(np.rint(X@ci).astype(int),y[:ntr].astype(int)): return None
        pred=np.rint(MA[:,cols]@ci).astype(int)
        if not np.array_equal(pred[ntr:],y[ntr:].astype(int)): return None
        return ci
    def packA(cols,ci):
        terms=[(aug[k][0],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        fns=[(aug[k][1],int(c)) for k,c in zip(cols,ci) if int(c)!=0]
        def fn(x,_t=fns): return int(sum(c*f(x) for f,c in _t))
        if evaluator is not None:
            ev=evaluator.score_candidate(blind_id,fn,inst,reported_ops=ops,observed_ops=ops)
            if ev["false_positive"]: return None
            if not ev["accepted"]: return None
        return {"solved":True,"program_name":"sx:"+"+".join(f"{c}*{n}" for n,c in terms),"fn":fn,"total_ops":ops,"false_positives":0}
    scored=[]
    for k in range(len(aug)):
        ci=checkA([k])
        if ci is not None:
            p=packA([k],ci)
            if p: return p
    for i in range(len(aug)):
        ci=checkA([i])
        if ci is None: continue
        # residual score for ranking
        X=MA[:ntr][:, [i]]
        coef,*_=np.linalg.lstsq(X,y[:ntr],rcond=None)
        scored.append((int(np.abs(np.rint(X@coef)-y[:ntr]).sum()), i))
    scored.sort()
    keep=[k for _,k in scored[:50]]
    for i in range(len(keep)):
        for j in range(i+1,len(keep)):
            ci=checkA([keep[i],keep[j]])
            if ci is not None:
                p=packA([keep[i],keep[j]],ci)
                if p: return p
    return {"solved":False,"program_name":None,"fn":None,"total_ops":ops,"false_positives":0}
def _d(a,b): return a//b if b else 0
SPECS=[
 {"id":"vowel_minus_digit","fn":lambda s: sum(1 for c in s if c in VOW)-sum(1 for c in s if c in DIG)},
 {"id":"distinct_plus_space","fn":lambda s: len(set(s))+s.count(" ")},
 {"id":"upper_over_len","fn":lambda s: _d(sum(1 for c in s if c.isupper()), len(s))},
 {"id":"max_run_plus_len","fn":lambda s: _maxrun(s)+len(s)},
 {"id":"digit_over_len","fn":lambda s: _d(sum(1 for c in s if c in DIG), len(s))},
 {"id":"cons_minus_upper","fn":lambda s: sum(1 for c in s if c.isalpha() and c not in VOW)-sum(1 for c in s if c.isupper())},
]
ALPHA="abcdeABCDE0123 "
def gen(r,n,Lmin,Lmax): return ["".join(r.choice(ALPHA) for _ in range(r.randint(Lmin,Lmax))) for _ in range(n)]
def build(spec,seed):
    r1=random.Random(f"st|tr|{spec['id']}|{seed}"); r2=random.Random(f"st|te|{spec['id']}|{seed}")
    r3=random.Random(f"st|adv|{spec['id']}|{seed}"); r4=random.Random(f"st|sh|{spec['id']}|{seed}")
    r5=random.Random(f"st|HI|{spec['id']}|{seed+1616}")
    fn=spec["fn"]; tr=gen(r1,6,8,16); te=gen(r2,8,8,16); adv=gen(r3,8,8,16); sh=gen(r4,8,24,40); hi=gen(r5,8,24,40)
    return {"task_id":spec["id"],"domain":"string_suite","tier":3,"out_type":"int",
            "train":[(x,fn(x)) for x in tr],"adv":[(x,fn(x)) for x in adv+sh],
            "test":[(x,fn(x)) for x in te],"hidden_eval":[(x,fn(x)) for x in hi]}
def job(seed):
    ev=IndependentBlindedEvaluatorV4(); bid=ev.blind_arm_id("sp")
    ops=solved=fp=0; per={}; progs={}
    for sp in SPECS:
        inst=build(sp,seed)
        r=attempt_pc(inst,ALL,random.Random(f"ho41|{seed}|{sp['id']}"),ev,bid)
        ops+=r["total_ops"]; fp+=r["false_positives"]; solved+=1 if r["solved"] else 0
        per[sp["id"]]=1 if r["solved"] else 0; progs[sp["id"]]=r.get("program_name")
    return {"seed":seed,"solve":round(solved/len(SPECS),6),"ops":ops,"fp":fp,"per":per,"programs":progs}
def main():
    dr=get_drand_beacon(); b=bytes.fromhex(dr["randomness"]); seeds=[]; i=0
    while len(seeds)<N:
        s=int.from_bytes(hashlib.sha256(b+TAG.encode()+i.to_bytes(4,"big")).digest()[:4],"big")%90000+BASE_SEED
        if s not in seeds: seeds.append(s)
        i+=1
    pre={"schema":"cain42.rsi_ho41.strings.v1","status_line":STATUS,
         "frozen_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "hypothesis":"The HO-40 selection procedure, unchanged, reaches >=0.75 on a string-input suite.",
         "tasks":[s["id"] for s in SPECS],"base_features":[n for n,_ in FEATS],"n_seeds":N,
         "randomness_beacon":dr,"seeds":seeds,"primary":{"sesoi":0.75,"require_zero_fp":True}}
    pp=OUT/f"RSI_HO41_STRINGS{STEM}_PREREGISTRATION.json"; pp.write_text(json.dumps(pre,indent=2)+"\n")
    ts_ok,tsa=tsr_stamp(pp)
    with mp.get_context("fork").Pool(8,maxtasksperchild=10) as p:
        rows=p.map(job,seeds,chunksize=1)
    per={sp["id"]:round(st.fmean(r["per"][sp["id"]] for r in rows),3) for sp in SPECS}
    progs={sp["id"]:sorted({r["programs"][sp["id"]] for r in rows if r["programs"][sp["id"]]})[:2] for sp in SPECS}
    solve=round(st.fmean(r["solve"] for r in rows),6)
    res={"schema":"cain42.rsi_ho41.strings.results.v1","status_line":STATUS,
         "prereg_sha256":hashlib.sha256(pp.read_bytes()).hexdigest(),"rfc3161_verified":ts_ok,"tsa":tsa,
         "n_seeds":N,"arch":{"solve":solve,"ops":round(st.fmean(r["ops"] for r in rows),1),"fp":sum(r["fp"] for r in rows)},
         "per_task":per,"programs":progs,
         "verdict":"STRING_SUITE_PASS" if solve>=0.75 else "STRING_SUITE_FAIL","raw_rows":rows}
    (OUT/f"RSI_HO41_STRINGS{STEM}_RESULTS.json").write_text(json.dumps(res,indent=2)+"\n")
    print(json.dumps({"arch":res["arch"],"per_task":per,"programs":progs,"verdict":res["verdict"]},indent=1))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="v2":
        TAG, BASE_SEED, STEM = "ho41v2", 7800000, "_V2"
    main()

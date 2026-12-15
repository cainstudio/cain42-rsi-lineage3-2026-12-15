import json, random, pathlib
from cain.meta_evo_v10.prim30_core import Ctx, eval_program, program_matches, visible_pairs, strip_hidden
from cain.meta_evo_v10.prim30_families import (
    build_str_basis, build_str_task, STR_BASE, STR_BASE_NAMES, STR_FAMILIES,
)
from cain.meta_evo_v10.prim30_discovery import (
    discover_exact_quotient, discover_brq, discover_precomp_brute,
)
sb=build_str_basis()
arms={'EXACT':lambda t,c: discover_exact_quotient(sb,[t],c),
      'BRQ':lambda t,c: discover_brq(sb,[t],c,B=256,base=STR_BASE,base_names=STR_BASE_NAMES),
      'BRUTE':lambda t,c: discover_precomp_brute(sb,[t],c)}
def wit(p1,p2,rng,n=300):
    for _ in range(n):
        s=''.join(rng.choice('abc') for _ in range(rng.randint(3,20)))
        try:
            if eval_program(p1,s,STR_BASE)!=eval_program(p2,s,STR_BASE): return s
        except Exception: return s
    return None
fps=[]; pairs=[]
for seed in range(40):
    for name,fn in STR_FAMILIES.items():
        t=build_str_task(fn,seed,f"{name}|adv|{seed}",n_train=4,n_test=4,n_hidden=16)
        vis=visible_pairs(strip_hidden(t)); acc={}
        for arm,d in arms.items():
            ctx=Ctx(); r=d(t,ctx); p=r[0][1] if r else None
            a=bool(p is not None and program_matches(p,vis,base=STR_BASE))
            s=bool(a and program_matches(p,t['hidden_eval'],base=STR_BASE))
            acc[arm]={'p':p,'accepted':a,'solved':s}
            if a and not s: fps.append({'seed':seed,'family':name,'arm':arm})
        al=[(a,v) for a,v in acc.items() if v['accepted']]
        if len(al)>=2:
            p1=al[0][1]['p']; p2=al[1][1]['p']
            rng=random.Random(f"aw|{seed}|{name}")
            w=wit(p1,p2,rng)
            rec={'seed':seed,'family':name,'arms':[a for a,_ in al],'witness':w is not None}
            if w is not None:
                y=fn(w)
                try:
                    ok1=eval_program(p1,w,STR_BASE)==y; ok2=eval_program(p2,w,STR_BASE)==y
                except Exception: ok1=ok2=False
                rec.update({'p1_ok':ok1,'p2_ok':ok2})
            pairs.append(rec)
out={'schema':'cain42.rsi_prim39.pilot.v1',
     'status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED',
     'note':'Development pilot only; no preregistration or confirmatory claim.',
     'tasks':40*len(STR_FAMILIES),'fp_cases':len(fps),'ambiguous':len(pairs),
     'witnessed':sum(1 for p in pairs if p['witness']),
     'resolved':sum(1 for p in pairs if p.get('p1_ok') or p.get('p2_ok')),
     'fps':fps,'pairs':pairs}
d=pathlib.Path('CAIN42_RSI_PRIM39_STRING_ADVERSARIAL_PILOT_2026-12-14'); d.mkdir(exist_ok=True)
(d/'PILOT_RESULTS.json').write_text(json.dumps(out,indent=1,default=str)+'\n')
print(json.dumps({k:v for k,v in out.items() if k not in ('fps','pairs')},indent=1))
print('fps',out['fps'])

import json, pathlib, random, time
from cain.meta_evo_v10.prim30_core import eval_program
from cain.meta_evo_v10.prim30_regime import (
    build_inherited_library, make_schedule, precompute_outcomes,
)
from cain.meta_evo_v10.prim33_run import CONFIRM_SEEDS, T3DR_PHI
from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, simulate_aw
from cain.meta_evo_v10.prim35_active import gen_with_fns, find_alt

PARAMS={'w_short':4,'w_long':64,'drift':0.05,'threshold':3.0,'recovery_len':12}

def structured_lists():
    out=[]
    for n in range(1,11):
        out.append([0]*n)
        for v in (-5,-1,0,1,5):
            out.append([v]*n)
    for n in range(2,11):
        out.append(list(range(n)))
        out.append(list(range(n-1,-1,-1)))
        out.append([(-1)**i for i in range(n)])
        out.append([0,1]*(n//2)+([0] if n%2 else []))
        out.append([5,6]*(n//2)+([5] if n%2 else []))
        out.append([-9]+[9]*(n-1))
        out.append([9]+[-9]*(n-1))
    rng=random.Random('prim36struct')
    for _ in range(40):
        out.append([rng.randint(-9,9) for _ in range(rng.randint(1,20))])
    return out

STRUCT=structured_lists()

def finds(p1,p2,lists):
    for x in lists:
        try:
            if eval_program(p1,x)!=eval_program(p2,x):
                return x
        except Exception:
            return x
    return None

def run():
    t0=time.time(); c0,c1,c2,_,_=build_inherited_library(); data=[]
    for tmpl in ('S1','S2'):
        for s in CONFIRM_SEEDS:
            blocks=make_schedule(tmpl,s,9,6)
            tasks,labels,fns=gen_with_fns(blocks,s)
            out=precompute_outcomes(tasks,labels,c0,cap=300000,basis_c1=c1,basis_c2=c2)
            data.append((tmpl,s,out,labels,fns))
    print('pre',round(time.time()-t0,1))
    pairs=[]
    for tmpl,s,out,labels,fns in data:
        ctrl=AdaptiveWindowController(T3DR_PHI,seed=11,**PARAMS)
        rows=simulate_aw(ctrl,out,labels)
        for i,r in enumerate(rows):
            st=r['strategy']
            if st=='ABSTAIN': continue
            o=out[i].get(st)
            if not o or not o.get('accepted') or o.get('program') is None: continue
            p1=o['program']; alt,p2=find_alt(out[i],st,p1)
            if p2 is None: continue
            pairs.append({'template':tmpl,'seed':s,'task':i,'regime':r['regime'],
                          'chosen':st,'alt':alt,'p1':p1,'p2':p2,'fn':fns[i]})
    rng=random.Random('prim36rand')
    def random_lists():
        return [[rng.randint(-9,9) for _ in range(rng.randint(1,20))] for _ in range(300)]
    stats={'pairs':len(pairs),'random':0,'structured':0,'combined':0,'structured_only':0}
    details=[]
    for p in pairs:
        xr=finds(p['p1'],p['p2'],random_lists()) if False else None
        # deterministic random per pair
        rr=random.Random(f"r|{p['seed']}|{p['task']}")
        rlists=[[rr.randint(-9,9) for _ in range(rr.randint(1,20))] for _ in range(300)]
        xr=finds(p['p1'],p['p2'],rlists)
        xs=finds(p['p1'],p['p2'],STRUCT)
        if xr is not None: stats['random']+=1
        if xs is not None: stats['structured']+=1
        if xr is not None or xs is not None: stats['combined']+=1
        if xr is None and xs is not None: stats['structured_only']+=1
        # correctness on a witness
        correct=None
        for x in ([xs] if xs is not None else [])+([xr] if xr is not None else []):
            y=p['fn'](x)
            try:
                correct={'p1_ok':eval_program(p['p1'],x)==y,'p2_ok':eval_program(p['p2'],x)==y}
            except Exception: correct=None
            break
        details.append({'template':p['template'],'seed':p['seed'],'task':p['task'],
                        'regime':p['regime'],'chosen':p['chosen'],'alt':p['alt'],
                        'random_witness':xr is not None,'structured_witness':xs is not None,
                        'witness':xs if xs is not None else xr,'correct':correct})
    out={'schema':'cain42.rsi_prim36.pilot.v1','status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED',
         'note':'Development pilot only; no preregistration or confirmatory claim.',
         'stats':stats,'details':details,'wall':time.time()-t0}
    print(json.dumps(stats,indent=1))
    p=pathlib.Path('CAIN42_RSI_PRIM36_STRUCTURED_WITNESS_PILOT_2026-12-13'); p.mkdir(exist_ok=True)
    (p/'PILOT_RESULTS.json').write_text(json.dumps(out,indent=1,default=str)+"\n")
    print('saved')


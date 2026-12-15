import json, pathlib, random, time
from cain.meta_evo_v10.prim30_core import eval_program
from cain.meta_evo_v10.prim30_regime import build_inherited_library, make_schedule, precompute_outcomes
from cain.meta_evo_v10.prim33_run import CONFIRM_SEEDS, T3DR_PHI
from cain.meta_evo_v10.prim33_adaptive import AdaptiveWindowController, simulate_aw
from cain.meta_evo_v10.prim35_active import gen_with_fns, find_alt
from cain.meta_evo_v10.prim36_structured_witness import finds, STRUCT

PARAMS={'w_short':4,'w_long':64,'drift':0.05,'threshold':3.0,'recovery_len':12}

def sample_domain(rng,n=5000):
    return [[rng.randint(-9,9) for _ in range(rng.randint(1,20))] for _ in range(n)]
def sample_ood(rng,n=5000):
    return [[rng.randint(-20,20) for _ in range(rng.randint(1,30))] for _ in range(n)]

def run():
    t0=time.time(); c0,c1,c2,_,_=build_inherited_library(); pairs=[]
    for tmpl in ('S1','S2'):
        for s in CONFIRM_SEEDS:
            blocks=make_schedule(tmpl,s,9,6)
            tasks,labels,fns=gen_with_fns(blocks,s)
            out=precompute_outcomes(tasks,labels,c0,cap=300000,basis_c1=c1,basis_c2=c2)
            ctrl=AdaptiveWindowController(T3DR_PHI,seed=11,**PARAMS)
            rows=simulate_aw(ctrl,out,labels)
            for i,r in enumerate(rows):
                st=r['strategy']
                if st=='ABSTAIN': continue
                o=out[i].get(st)
                if not o or not o.get('accepted') or o.get('program') is None: continue
                p1=o['program']; alt,p2=find_alt(out[i],st,p1)
                if p2 is None: continue
                rr=random.Random(f"r|{s}|{i}")
                rlists=[[rr.randint(-9,9) for _ in range(rr.randint(1,20))] for _ in range(300)]
                rw=finds(p1,p2,rlists) is not None
                sw=finds(p1,p2,STRUCT) is not None
                pairs.append({'template':tmpl,'seed':s,'task':i,'regime':r['regime'],
                              'chosen':st,'alt':alt,'p1':p1,'p2':p2,
                              'random_witness':rw,'structured_witness':sw})
    print('pre+pair',round(time.time()-t0,1),'pairs',len(pairs))
    stats={'pairs':len(pairs),'random_witnessed':sum(1 for p in pairs if p['random_witness']),
           'structured_witnessed':sum(1 for p in pairs if p['structured_witness']),
           'no_witness':sum(1 for p in pairs if not p['random_witness'] and not p['structured_witness'])}
    sampled=[]
    for k,p in enumerate(pairs):
        rng=random.Random(f"eq|{p['seed']}|{p['task']}|{k}")
        dom=sample_domain(rng,5000)
        ood=sample_ood(rng,5000)
        xd=finds(p['p1'],p['p2'],dom)
        xo=finds(p['p1'],p['p2'],ood)
        rec={kk:p[kk] for kk in ('template','seed','task','regime','chosen','alt','random_witness','structured_witness')}
        rec['domain_separated']=xd is not None
        rec['ood_separated']=xo is not None
        rec['ood_only']=(xd is None and xo is not None)
        sampled.append(rec)
    stats['domain_separated']=sum(1 for r in sampled if r['domain_separated'])
    stats['domain_equivalent_5000']=sum(1 for r in sampled if not r['domain_separated'])
    stats['ood_only_separated']=sum(1 for r in sampled if r['ood_only'])
    stats['no_witness_domain_separated']=sum(1 for r in sampled if (not r['random_witness'] and not r['structured_witness']) and r['domain_separated'])
    stats['no_witness_domain_equivalent']=sum(1 for r in sampled if (not r['random_witness'] and not r['structured_witness']) and not r['domain_separated'])
    stats['witnessed_domain_equivalent']=sum(1 for r in sampled if (r['random_witness'] or r['structured_witness']) and not r['domain_separated'])
    out={'schema':'cain42.rsi_prim37.pilot.v1','status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED',
         'note':'Development pilot only; no preregistration or confirmatory claim.',
         'stats':stats,'details':sampled,'wall':time.time()-t0}
    print(json.dumps(stats,indent=1))
    p=pathlib.Path('CAIN42_RSI_PRIM37_EQUIVALENCE_PILOT_2026-12-14'); p.mkdir(exist_ok=True)
    (p/'PILOT_RESULTS.json').write_text(json.dumps(out,indent=1,default=str)+"\n")
    print('saved')


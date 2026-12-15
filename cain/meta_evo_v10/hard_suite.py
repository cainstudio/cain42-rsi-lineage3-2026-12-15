"""HO-23: a harder, predeclared distribution-shift suite.

Same public domain functions as the 8 unseen domains, but inputs are 3-4x longer
(L 24-40) and wider-range (-50..50), with longer adversarial and hidden splits.
No task identity is used to design anything; only the public domain generators.
"""
from __future__ import annotations
import random
from cain.meta_evo_v5.domains_12_v5 import NEW_4_DOMAINS

HARD_DOMAINS = ("automata_pattern","symbolic_logic_boolean","physics_conservation_ode",
                "information_theory_coding","optimization_scheduling","causal_counterfactual",
                "program_transformation","adversarial_nonstationary")

def _gen(domain, rng, n, Lmin, Lmax, vmax):
    out=[]
    for _ in range(n):
        L=rng.randint(Lmin,Lmax)
        if domain=="adversarial_nonstationary":
            xs=[]
            for j in range(L):
                r=rng.random()
                if r<0.25: xs.append(0)
                elif r<0.45: xs.append(rng.choice([-50,-35,35,50]))
                else: xs.append((-1 if j%2 else 1)*rng.randint(1,15))
        elif domain=="program_transformation":
            alpha=[0,1,2,3,-1,-2]; xs=[]; cur=rng.choice(alpha)
            for _ in range(L):
                if rng.random()<0.42: xs.append(cur)
                else: cur=rng.choice(alpha); xs.append(cur)
        elif domain=="optimization_scheduling":
            xs=[rng.randint(-12,25) for _ in range(L)]
        else:
            xs=[rng.randint(-vmax,vmax) for _ in range(L)]
        out.append(xs)
    return out

def build_hard(domain, spec, seed, tag, Lmin=24, Lmax=40, vmax=50):
    fn=spec["fn"]
    rng_tr=random.Random(f"hard|tr|{domain}|{spec['id']}|{seed}|{tag}")
    rng_te=random.Random(f"hard|te|{domain}|{spec['id']}|{seed}|{tag}")
    rng_hi=random.Random(f"hard|HI|{domain}|{spec['id']}|{seed+111119}|{tag}")
    tr_in=_gen(domain,rng_tr,6,Lmin,Lmax,vmax)
    te_in=_gen(domain,rng_te,6,Lmin,Lmax,vmax)
    adv_in=[
        [0]*24,
        [3,0,3,0]*9,
        [-3,0,-3,0]*9,
        ([3,0,-3,0]*9)[:24],
        [1,1,1,2,2,2,3,3,3,4,4,4]*2,
        [(-50 if i%2 else 50) for i in range(24)],
        [i-12 for i in range(36)],
    ]
    hi_in=_gen(domain,rng_hi,8,Lmin+8,Lmax+16,vmax+25)
    return {"task_id":spec["id"],"domain":domain,"tier":spec.get("tier",0),
            "out_type":spec.get("out_type","int"),
            "train":[(x,fn(x)) for x in tr_in],
            "adv":[(x,fn(x)) for x in adv_in],
            "test":[(x,fn(x)) for x in te_in],
            "hidden_eval":[(x,fn(x)) for x in hi_in]}

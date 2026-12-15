import json, pathlib, random, time
from cain.meta_evo_v10.prim30_core import Ctx, eval_program, program_matches, visible_pairs, strip_hidden
from cain.meta_evo_v10.prim30_families import (
    build_str_basis, string_tasks, STR_BASE, STR_BASE_NAMES, STR_FAMILIES,
)
from cain.meta_evo_v10.prim30_discovery import (
    discover_exact_quotient, discover_brq, discover_precomp_brute,
)

def rand_strings(rng,n=300):
    return ["".join(rng.choice("abc") for _ in range(rng.randint(3,20))) for _ in range(n)]

def witness(p1,p2,lists):
    for s in lists:
        try:
            if eval_program(p1,s,STR_BASE)!=eval_program(p2,s,STR_BASE):
                return s
        except Exception:
            return s
    return None

def run(seeds=range(6)):
    sb=build_str_basis(); stats={"tasks":0,"accepted":{},"hidden_fp":{},"ambiguous":0,
                                 "witnessed":0,"resolved":0,"correct_after":0,
                                 "single_wrong_no_alt":0,"details":[]}
    for seed in seeds:
        tasks=string_tasks(seed)
        for name,t in tasks.items():
            vis=visible_pairs(strip_hidden(t)); fn=STR_FAMILIES[name]
            arms={}
            for arm,discover in (("EXACT",lambda ctx: discover_exact_quotient(sb,[t],ctx)),
                                 ("BRQ",lambda ctx: discover_brq(sb,[t],ctx,B=256,base=STR_BASE,base_names=STR_BASE_NAMES)),
                                 ("BRUTE",lambda ctx: discover_precomp_brute(sb,[t],ctx))):
                ctx=Ctx(); r=discover(ctx); p=r[0][1] if r else None
                acc=bool(p is not None and program_matches(p,vis,base=STR_BASE))
                sol=bool(acc and program_matches(p,t["hidden_eval"],base=STR_BASE))
                arms[arm]={"program":p,"accepted":acc,"solved":sol}
                stats["accepted"][arm]=stats["accepted"].get(arm,0)+int(acc)
                stats["hidden_fp"][arm]=stats["hidden_fp"].get(arm,0)+int(acc and not sol)
            acc_arms=[(a,v) for a,v in arms.items() if v["accepted"]]
            stats["tasks"]+=1
            best_correct=[a for a,v in acc_arms if v["solved"]]
            if not acc_arms: continue
            if len(acc_arms)<2:
                if not best_correct: stats["single_wrong_no_alt"]+=1
                continue
            p1=acc_arms[0][1]["program"]; p2=acc_arms[1][1]["program"]
            stats["ambiguous"]+=1
            rng=random.Random(f"strwit|{seed}|{name}")
            w=witness(p1,p2,rand_strings(rng))
            rec={"seed":seed,"family":name,"arms":[a for a,_ in acc_arms],
                 "witness":w is not None,"correct_arms":best_correct}
            if w is not None:
                stats["witnessed"]+=1
                y=fn(w)
                try:
                    ok1=eval_program(p1,w,STR_BASE)==y; ok2=eval_program(p2,w,STR_BASE)==y
                except Exception:
                    ok1=ok2=False
                rec.update({"p1_ok":ok1,"p2_ok":ok2})
                if ok1 or ok2: stats["resolved"]+=1
                # emulate choosing the matching program
                chosen_ok = ok1 if ok1 else ok2
                if chosen_ok: stats["correct_after"]+=1
            stats["details"].append(rec)
    return stats


    print(json.dumps({k:v for k,v in s.items() if k!='details'},indent=1))
    p=pathlib.Path('CAIN42_RSI_PRIM38_STRING_ACTIVE_PILOT_2026-12-14'); p.mkdir(exist_ok=True)
    (p/'PILOT_RESULTS.json').write_text(json.dumps(s,indent=1,default=str)+"\n")

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_SIGNALS=Path("data/signals.json")
DEFAULT_CANDLES=Path("/tmp/sera-candles.json")
DEFAULT_MEMORY=Path("data/adaptive-evidence.json")
VERSION="Sera Adaptive Evidence v1.1"
MAX_RECORDS=600


def load(path:Path,default:Any):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path:Path,value:Any):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")


def num(value:Any,default:float=0.0)->float:
    try:
        value=float(value)
        return value if math.isfinite(value) else default
    except Exception:
        return default


def candle_rows(candles:dict[str,Any],symbol:str,mode:str):
    tf="H1" if mode=="swing" else "M15"
    rows=(candles.get("series") or {}).get(f"{symbol}:{tf}") or []
    return rows if isinstance(rows,list) else []


def simulate(record:dict[str,Any],rows:list[dict[str,Any]])->dict[str,Any]|None:
    direction=record.get("direction")
    levels=record.get("levels") or {}
    if direction not in {"BUY","SELL"}:
        return None
    keys=["entry","sl","tp1","tp2","tp3","tp4","tp5"]
    if not all(isinstance(levels.get(k),(int,float)) for k in keys):
        return None

    entry=num(levels["entry"]); stop=num(levels["sl"])
    targets=[num(levels[f"tp{i}"]) for i in range(1,6)]
    opened=int(record.get("opened_epoch") or 0)
    horizon=168*3600 if record.get("mode")=="swing" else 48*3600
    expiry=opened+horizon

    stage=0
    current_stop=stop
    last_epoch=opened

    for candle in rows:
        epoch=int(candle.get("epoch") or 0)
        if epoch<=opened:
            continue
        if epoch>expiry:
            break
        high=num(candle.get("high")); low=num(candle.get("low"))
        last_epoch=epoch

        # Conservative ordering: if stop and next target are both touched inside
        # one candle, assume stop happened first because intrabar order is unknown.
        stop_hit=(low<=current_stop) if direction=="BUY" else (high>=current_stop)
        if stop_hit:
            if stage==0:
                result="LOSS"; r=-1.0
            elif stage==1:
                result="BREAKEVEN"; r=0.0
            else:
                result=f"LOCKED_TP{stage-1}"; r=[0,0,1.5,2.4,3.6][stage]
            return {"status":"resolved","result":result,"r":r,"max_stage":stage,"resolved_epoch":epoch}

        # Advance by at most one target per candle. This is deliberately
        # conservative because OHLC candles do not reveal intrabar ordering.
        if stage<5:
            target=targets[stage]
            hit=(high>=target) if direction=="BUY" else (low<=target)
            if hit:
                stage+=1
                if stage==1:
                    current_stop=entry
                elif stage==2:
                    current_stop=targets[0]
                elif stage==3:
                    return {"status":"resolved","result":"WIN_TP3","r":3.6,"max_stage":3,"resolved_epoch":epoch}
                elif stage==4:
                    current_stop=targets[2]
                elif stage==5:
                    return {"status":"resolved","result":"WIN_TP5","r":6.0,"max_stage":5,"resolved_epoch":epoch}

    latest=int(rows[-1].get("epoch") or 0) if rows else 0
    if latest>=expiry:
        if stage>=2:
            return {"status":"resolved","result":f"TIMEOUT_TP{stage}","r":2.4 if stage==2 else 1.5,"max_stage":stage,"resolved_epoch":latest}
        if stage==1:
            return {"status":"resolved","result":"TIMEOUT_BE","r":0.0,"max_stage":1,"resolved_epoch":latest}
        return {"status":"resolved","result":"TIMEOUT_FLAT","r":0.0,"max_stage":0,"resolved_epoch":latest}

    return {"status":"open","max_stage":stage,"last_epoch":last_epoch}


def profile_key(record:dict[str,Any])->str:
    return "|".join([
        str(record.get("market") or ""),
        str(record.get("mode") or ""),
        str(record.get("setup_type") or "GENERIC"),
        str(record.get("regime") or "UNKNOWN"),
    ])


def build_profiles(records:list[dict[str,Any]])->dict[str,Any]:
    grouped:dict[str,list[dict[str,Any]]]={}
    for record in records:
        if record.get("status")!="resolved":
            continue
        grouped.setdefault(profile_key(record),[]).append(record)

    profiles={}
    for key,items in grouped.items():
        recent=sorted(items,key=lambda r:int(r.get("resolved_epoch") or 0))[-100:]
        rs=[num(x.get("r")) for x in recent]
        decisive=[r for r in recent if num(r.get("r"))!=0]
        wins=[r for r in decisive if num(r.get("r"))>0]
        n=len(recent)
        decisive_n=len(decisive)
        win_rate=(len(wins)/decisive_n) if decisive_n else None
        avg_r=sum(rs)/n if n else 0.0
        profiles[key]={
            "samples":n,
            "decisive_samples":decisive_n,
            "win_rate":round(win_rate*100,1) if win_rate is not None else None,
            "avg_r":round(avg_r,3),
            "losses":sum(1 for r in recent if num(r.get("r"))<0),
            "breakeven_or_flat":sum(1 for r in recent if num(r.get("r"))==0),
            "wins":sum(1 for r in recent if num(r.get("r"))>0),
        }
    return profiles


def build_strategy_profiles(records:list[dict[str,Any]])->dict[str,Any]:
    grouped:dict[str,list[dict[str,Any]]]={}
    for record in records:
        if record.get("status")!="resolved":
            continue
        for strategy in record.get("active_strategies") or []:
            grouped.setdefault(str(strategy),[]).append(record)

    profiles={}
    for name,items in grouped.items():
        recent=sorted(items,key=lambda r:int(r.get("resolved_epoch") or 0))[-150:]
        rs=[num(x.get("r")) for x in recent]
        decisive=[r for r in recent if num(r.get("r"))!=0]
        wins=[r for r in decisive if num(r.get("r"))>0]
        profiles[name]={
            "samples":len(recent),
            "decisive_samples":len(decisive),
            "win_rate":round(len(wins)/len(decisive)*100,1) if decisive else None,
            "avg_r":round(sum(rs)/len(recent),3) if recent else 0.0,
        }
    return profiles


def strategy_evidence(row:dict[str,Any],strategy_profiles:dict[str,Any])->dict[str,Any]:
    active=((row.get("decision_engine") or {}).get("active_strategies") or [])
    mature=[]
    for name in active:
        profile=strategy_profiles.get(str(name))
        if not profile or int(profile.get("samples") or 0)<15 or int(profile.get("decisive_samples") or 0)<10:
            continue
        win=num(profile.get("win_rate"),50.0)/100.0
        avg=num(profile.get("avg_r"))
        raw=(win-.50)*6.0 + max(-1.0,min(1.0,avg))*1.5
        mature.append((str(name),raw,profile))
    if not mature:
        return {"adjustment":0,"strategies_used":0,"details":[]}
    mean=sum(x[1] for x in mature)/len(mature)
    adjustment=max(-2,min(2,round(mean)))
    details=sorted(
        [{"name":n,"samples":p["samples"],"win_rate":p["win_rate"],"avg_r":p["avg_r"]} for n,_,p in mature],
        key=lambda x:(num(x.get("avg_r")),num(x.get("win_rate"))),
        reverse=True,
    )[:5]
    return {"adjustment":adjustment,"strategies_used":len(mature),"details":details}


def evidence_adjustment(profile:dict[str,Any]|None)->dict[str,Any]:
    if not profile:
        return {"sample_size":0,"maturity":"NONE","confidence_adjustment":0,"execution_adjustment":0,"gate":"NEUTRAL"}

    n=int(profile.get("samples") or 0)
    decisive=int(profile.get("decisive_samples") or 0)
    win_rate=profile.get("win_rate")
    avg_r=num(profile.get("avg_r"))

    if n<12 or decisive<8 or win_rate is None:
        return {"sample_size":n,"maturity":"LEARNING","confidence_adjustment":0,"execution_adjustment":0,"gate":"NEUTRAL"}

    shrink=n/(n+30.0)
    win_edge=(num(win_rate)/100.0-.50)
    raw=(win_edge*14.0 + max(-1.5,min(1.5,avg_r))*2.0)*shrink
    conf=max(-4,min(4,round(raw)))
    exec_adj=max(-6,min(6,round(raw*1.35)))

    gate="NEUTRAL"
    if n>=20 and decisive>=14 and num(win_rate)<35 and avg_r<0:
        gate="CAUTION"
        conf=min(conf,-2)
        exec_adj=min(exec_adj,-4)
    elif n>=25 and decisive>=18 and num(win_rate)>=58 and avg_r>=0.45:
        gate="SUPPORTED"

    return {
        "sample_size":n,
        "decisive_samples":decisive,
        "maturity":"MATURE" if n>=20 else "DEVELOPING",
        "win_rate":win_rate,
        "avg_r":avg_r,
        "confidence_adjustment":conf,
        "execution_adjustment":exec_adj,
        "gate":gate,
    }


def record_from_row(row:dict[str,Any])->dict[str,Any]|None:
    direction=row.get("final_verdict")
    levels=row.get("levels")
    if row.get("mode") not in {"day","swing"} or direction not in {"BUY","SELL"} or not isinstance(levels,dict):
        return None
    opened=int(((row.get("entry_tf") or {}).get("closedAt")) or 0)
    if opened<=0:
        return None
    return {
        "key":f"{row.get('id')}|{opened}|{direction}",
        "id":row.get("id"),
        "market":row.get("market"),
        "symbol":row.get("symbol"),
        "mode":row.get("mode"),
        "direction":direction,
        "opened_epoch":opened,
        "setup_type":((row.get("decision_engine") or {}).get("setup_type") or "GENERIC"),
        "regime":((row.get("entry_tf") or {}).get("regime") or "UNKNOWN"),
        "confidence":row.get("final_confidence"),
        "execution_score":row.get("execution_score"),
        "active_strategies":((row.get("decision_engine") or {}).get("active_strategies") or []),
        "levels":{k:levels.get(k) for k in ("entry","sl","tp1","tp2","tp3","tp4","tp5")},
        "status":"open",
        "created_at":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
    }


# Garde-fou de précision MESURÉ (backtest du vrai moteur sur 1 an d'historique Deriv, voir research/precision_report.json).
# Sur Bull Market / Bear Market, le moteur générique perd : 309 trades Day, -84 R (-0,27 R / trade ; à contre-sens de la dérive
# -0,39 R, t = -5,9). Ces indices relèvent du Drift Playbook (mesuré à part) : on neutralise ici les signaux du moteur générique.
STRUCTURAL_BLOCKS=(
    {
        "id":"bullbear_generic_engine",
        "names":("BULLMARKET","BEARMARKET"),
        "label":"Bull / Bear Market",
        "trades":309,"avg_r":-0.273,"total_r":-84.3,
        "reason":"Le moteur générique perd sur cet indice à dérive (backtest 1 an : 309 trades, -0,27 R / trade). Utiliser le Drift Playbook.",
    },
)


def structural_block(row:dict[str,Any])->dict[str,Any]|None:
    name=str(row.get("market") or "").upper().replace(" ","")
    for block in STRUCTURAL_BLOCKS:
        if any(token in name for token in block["names"]):
            return block
    return None


# Sens de la dérive intégré au générateur (identique à scripts/drift-playbook.mjs · driftProfile).
# Mesure en direct (journal du 28/11 au 01/12/2026) : les 91 signaux du moteur générique sur Boom/Crash étaient TOUS
# à contre-sens de la dérive (Crash en SELL, Boom en BUY) : 66 pertes, -0,65 R / signal. Seul le Drift Playbook
# (dans le sens de la dérive, mesuré sur 1 an : 3 156 trades, +0,07 R) doit trader ces indices dans ce sens-là.
def drift_side(name:Any)->str|None:
    n=str(name or "").upper().replace(" ","").replace("_","")
    if "SWITCHX" in n or "BREAKX" in n or "TRENDX" in n:
        return None
    if "BOOM" in n or "GAINX" in n:
        return "SELL"
    if "CRASH" in n or "PAINX" in n:
        return "BUY"
    return None


def drift_block(row:dict[str,Any])->dict[str,Any]|None:
    side=drift_side(row.get("market"))
    verdict=row.get("final_verdict")
    if not side or verdict not in {"BUY","SELL"} or verdict==side:
        return None
    return {
        "id":"against_drift","label":"Contre la dérive",
        "trades":91,"avg_r":-0.649,"total_r":-59.1,
        "reason":(f"Signal {verdict} à contre-sens de la dérive de l'indice (dérive = {side}). "
                  "Mesure en direct : 91 signaux de ce type, -0,65 R en moyenne. Seul le Drift Playbook trade ces indices, dans le sens de la dérive."),
    }


def demote(row:dict[str,Any],block:dict[str,Any])->None:
    row["precision_gate"]={
        "id":block["id"],"blocked":True,"label":block["label"],"reason":block["reason"],
        "trades":block.get("trades"),"avg_r":block.get("avg_r"),"total_r":block.get("total_r"),
    }
    if row.get("final_verdict") in {"BUY","SELL"}:
        row["final_verdict"]="ATTENDRE"
    row["execution_state"]="WAIT_CONFIRMATION"
    row["execution_ready"]=0
    if isinstance(row.get("execution"),dict):
        row["execution"]["state"]="WAIT_CONFIRMATION"
        row["execution"]["ready"]=False
        row["execution"]["reason"]=(str(row["execution"].get("reason") or "")+" Précision : "+block["reason"]).strip()
    row["setup_detected"]=0
    row["setup_direction"]="NEUTRE"
    engine=row.get("decision_engine")
    if isinstance(engine,dict):
        engine["setup_detected"]=False
        engine["detected_side"]="NEUTRE"


def apply_precision_gate(row:dict[str,Any])->bool:
    """Demote BUY/SELL to ATTENDRE on markets where the generic engine has a measured negative expectancy."""
    if row.get("mode") not in {"day","swing"}:
        return False
    block=structural_block(row) or drift_block(row)
    if not block:
        return False
    demote(row,block)
    return True


# ---------------------------------------------------------------------------------------------
# Filtre de preuve en direct (meta-filtre) : famille d'indices × sens × mode.
# Les signaux du même marché répétés à chaque bougie sont regroupés en ÉPISODES (sinon un seul mauvais trade compte 20 fois).
# Un groupe est BLOQUÉ (BUY/SELL -> ATTENDRE) quand il perd de façon statistiquement nette : >= 12 épisodes,
# R moyen <= -0,25 et t <= -2. Il se rouvre tout seul dès que les nouveaux résultats remontent. Les signaux bloqués
# continuent d'être suivis "à blanc" (journalisés avant le filtre) pour que la mesure reste vivante.
EVIDENCE_MIN_EPISODES=12
EVIDENCE_MAX_AVG_R=-0.25
EVIDENCE_MAX_T=-2.0
EPISODE_GAP=3*3600


def market_family(name:Any)->str:
    n=str(name or "")
    u=n.upper()
    if "/" in n:
        return "Forex"
    for key,label in (("BASKET","Basket"),("BOOM","Boom"),("CRASH","Crash"),("GAINX","GainX"),("PAINX","PainX"),
                      ("BULL MARKET","Bull/Bear"),("BEAR MARKET","Bull/Bear"),("JUMP","Jump"),("STEP","Step"),
                      ("RANGE BREAK","Range Break"),("VOLATILITY","Volatility")):
        if key in u:
            return label
    return n.split(" ")[0] if n else "?"


def bucket_key(market:Any,direction:Any,mode:Any)->str:
    return f"{market_family(market)}|{direction}|{mode}"


def episodes(records:list[dict[str,Any]])->list[dict[str,Any]]:
    out=[]; last:dict[tuple,dict[str,Any]]={}
    for r in sorted((r for r in records if r.get("status")=="resolved"),key=lambda r:int(r.get("opened_epoch") or 0)):
        k=(r.get("id"),r.get("direction"))
        opened=int(r.get("opened_epoch") or 0)
        ep=last.get(k)
        if ep and opened-ep["last_opened"]<=EPISODE_GAP:
            ep["rs"].append(num(r.get("r"))); ep["last_opened"]=opened
        else:
            ep={"bucket":bucket_key(r.get("market"),r.get("direction"),r.get("mode")),"rs":[num(r.get("r"))],"last_opened":opened}
            out.append(ep); last[k]=ep
    return out


def build_live_precision(records:list[dict[str,Any]])->dict[str,Any]:
    grouped:dict[str,list[float]]={}
    for ep in episodes(records):
        grouped.setdefault(ep["bucket"],[]).append(sum(ep["rs"])/len(ep["rs"]))
    buckets={}
    for key,rs in grouped.items():
        n=len(rs); mean=sum(rs)/n
        sd=math.sqrt(sum((x-mean)**2 for x in rs)/(n-1)) if n>1 else 0.0
        t=mean/(sd/math.sqrt(n)) if sd>0 else (0.0 if mean==0 else math.copysign(9.9,mean))
        blocked=n>=EVIDENCE_MIN_EPISODES and mean<=EVIDENCE_MAX_AVG_R and t<=EVIDENCE_MAX_T
        family,direction,mode=key.split("|")
        buckets[key]={
            "family":family,"direction":direction,"mode":mode,"episodes":n,
            "win_pct":round(100*sum(1 for x in rs if x>0)/n,1),
            "loss_pct":round(100*sum(1 for x in rs if x<0)/n,1),
            "avg_r":round(mean,3),"t":round(t,2),
            "status":"BLOQUÉ" if blocked else ("APPRENTISSAGE" if n<EVIDENCE_MIN_EPISODES else "ACTIF"),
        }
    return buckets


def evidence_block(row:dict[str,Any],live:dict[str,Any])->dict[str,Any]|None:
    verdict=row.get("final_verdict")
    if verdict not in {"BUY","SELL"}:
        return None
    b=live.get(bucket_key(row.get("market"),verdict,row.get("mode")))
    if not b or b["status"]!="BLOQUÉ":
        return None
    return {
        "id":"live_evidence","label":f"{b['family']} {verdict} ({row.get('mode')})",
        "trades":b["episodes"],"avg_r":b["avg_r"],"total_r":round(b["avg_r"]*b["episodes"],1),
        "reason":(f"Résultats réels récents de ce type de signal ({b['family']} {verdict}, {row.get('mode')}) : "
                  f"{b['episodes']} épisodes, {b['win_pct']} % gagnants, {b['avg_r']:+.2f} R en moyenne (t = {b['t']}). "
                  "Signal suspendu jusqu'à ce que les résultats remontent."),
    }


def apply_evidence(row:dict[str,Any],profiles:dict[str,Any],strategy_profiles:dict[str,Any],live:dict[str,Any]|None=None):
    if not apply_precision_gate(row) and live and row.get("mode") in {"day","swing"}:
        block=evidence_block(row,live)
        if block:
            demote(row,block)
    pseudo={
        "market":row.get("market"),"mode":row.get("mode"),
        "setup_type":((row.get("decision_engine") or {}).get("setup_type") or "GENERIC"),
        "regime":((row.get("entry_tf") or {}).get("regime") or "UNKNOWN"),
    }
    profile=profiles.get(profile_key(pseudo))
    evidence=evidence_adjustment(profile)
    strategy=strategy_evidence(row,strategy_profiles)
    total_conf=max(-5,min(5,evidence["confidence_adjustment"]+strategy["adjustment"]))
    total_exec=max(-7,min(7,evidence["execution_adjustment"]+strategy["adjustment"]))
    row["adaptive_evidence"]={
        "version":VERSION,"profile_key":profile_key(pseudo),**evidence,
        "strategy_adjustment":strategy["adjustment"],
        "strategy_samples_used":strategy["strategies_used"],
        "strategy_reliability":strategy["details"],
        "total_confidence_adjustment":total_conf,
        "total_execution_adjustment":total_exec,
    }

    if evidence["sample_size"]<12:
        return

    row["final_confidence"]=int(max(18,min(96,num(row.get("final_confidence"))+total_conf)))
    row["execution_score"]=int(max(0,min(98,num(row.get("execution_score"))+total_exec)))
    if isinstance(row.get("execution"),dict):
        row["execution"]["score"]=row["execution_score"]

    if evidence["gate"]=="CAUTION" and row.get("execution_state")=="EXECUTE_NOW":
        row["execution_state"]="WAIT_CONFIRMATION"
        row["execution_ready"]=0
        if isinstance(row.get("execution"),dict):
            row["execution"]["state"]="WAIT_CONFIRMATION"
            row["execution"]["ready"]=False
            row["execution"]["reason"]=(str(row["execution"].get("reason") or "")+" Historical evidence for this market/regime/setup is weak; execution downgraded to WAIT_CONFIRMATION.").strip()


def run(signals_path:Path,candles_path:Path,memory_path:Path):
    signals=load(signals_path,{})
    candles=load(candles_path,{})
    memory=load(memory_path,{"version":VERSION,"records":[]}) or {"version":VERSION,"records":[]}
    records=memory.get("records") if isinstance(memory.get("records"),list) else []

    for record in records:
        if record.get("status")!="open":
            continue
        rows=candle_rows(candles,str(record.get("symbol") or ""),str(record.get("mode") or ""))
        outcome=simulate(record,rows)
        if outcome:
            record.update(outcome)

    known={str(r.get("key")) for r in records}
    # Un seul suivi ouvert par marché et par sens : le même signal répété à chaque bougie n'est plus compté plusieurs fois.
    open_ids={(r.get("id"),r.get("direction")) for r in records if r.get("status")=="open"}
    for row in signals.get("markets") or []:
        record=record_from_row(row)
        if record and record["key"] not in known and (record["id"],record["direction"]) not in open_ids:
            open_ids.add((record["id"],record["direction"]))
            records.append(record)
            known.add(record["key"])

    records=sorted(records,key=lambda r:int(r.get("opened_epoch") or 0))[-MAX_RECORDS:]
    profiles=build_profiles(records)
    strategy_profiles=build_strategy_profiles(records)
    live=build_live_precision(records)

    for row in signals.get("markets") or []:
        apply_evidence(row,profiles,strategy_profiles,live)

    signals["adaptive_learning"]={
        "version":VERSION,
        "records":len(records),
        "resolved_records":sum(1 for r in records if r.get("status")=="resolved"),
        "profiles":len(profiles),
        "strategy_profiles":len(strategy_profiles),
        "policy":"Evidence may modestly adjust confidence/execution scores and can downgrade EXECUTE_NOW. A family × direction that loses with t <= -2 over >= 12 episodes is suspended (BUY/SELL -> ATTENDRE). It never creates or reverses a BUY/SELL.",
    }
    signals["live_precision"]={
        "version":VERSION,
        "updated_at":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
        "rules":{"min_episodes":EVIDENCE_MIN_EPISODES,"max_avg_r":EVIDENCE_MAX_AVG_R,"max_t":EVIDENCE_MAX_T},
        "buckets":sorted(live.values(),key=lambda b:(-b["episodes"],b["family"])),
    }
    signals["model"]=str(signals.get("model") or "Sera")+" + Adaptive Evidence"

    save(signals_path,signals)
    save(signals_path.parent/"live-precision.json",signals["live_precision"])
    save(memory_path,{
        "version":VERSION,
        "updated_at":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
        "records":records,
        "profiles":profiles,
        "strategy_profiles":strategy_profiles,
        "live_precision":live,
    })


def self_test():
    base={
        "market":"Test","mode":"swing","setup_type":"BREAKOUT_CONTINUATION","regime":"TRENDING"
    }
    records=[]
    for i in range(20):
        r={**base,"status":"resolved","resolved_epoch":i,"r":3.6 if i<12 else -1.0}
        records.append(r)
    p=build_profiles(records)
    e=evidence_adjustment(p[profile_key(base)])
    assert e["sample_size"]==20
    assert e["confidence_adjustment"]>=0

    rec={"direction":"BUY","mode":"swing","opened_epoch":100,"levels":{"entry":100,"sl":95,"tp1":107.5,"tp2":112,"tp3":118,"tp4":124,"tp5":130}}
    rows=[{"epoch":200,"high":108,"low":99},{"epoch":300,"high":113,"low":107},{"epoch":400,"high":119,"low":111}]
    out=simulate(rec,rows)
    assert out and out["result"]=="WIN_TP3" and out["r"]==3.6

    strategy_records=[]
    for i in range(18):
        strategy_records.append({**base,"status":"resolved","resolved_epoch":i,"r":3.6 if i<11 else -1.0,"active_strategies":["Trend following","SMC structure"]})
    sp=build_strategy_profiles(strategy_records)
    assert sp["Trend following"]["samples"]==18
    gated={"market":"Bear Market Index","mode":"day","final_verdict":"SELL","execution_state":"EXECUTE_NOW","setup_detected":1,"setup_direction":"SELL",
           "execution":{"state":"EXECUTE_NOW","ready":True},"decision_engine":{"setup_detected":True,"detected_side":"SELL"}}
    assert apply_precision_gate(gated) and gated["final_verdict"]=="ATTENDRE" and gated["execution_state"]=="WAIT_CONFIRMATION"
    assert gated["setup_detected"]==0 and gated["precision_gate"]["blocked"] is True
    free={"market":"Boom 300 Index","mode":"day","final_verdict":"SELL","execution_state":"EXECUTE_NOW"}
    assert not apply_precision_gate(free) and free["final_verdict"]=="SELL" and "precision_gate" not in free
    against={"market":"Crash 500 Index","mode":"day","final_verdict":"SELL","execution_state":"EXECUTE_NOW"}
    assert apply_precision_gate(against) and against["final_verdict"]=="ATTENDRE" and against["precision_gate"]["id"]=="against_drift"
    withd={"market":"Crash 500 Index","mode":"day","final_verdict":"BUY","execution_state":"EXECUTE_NOW"}
    assert not apply_precision_gate(withd) and withd["final_verdict"]=="BUY"
    assert drift_side("SwitchX 600")is None and drift_side("Boom 1000 Index")=="SELL" and drift_side("PainX 400")=="BUY"
    # live evidence: 15 losing episodes (each repeated 3 times inside 1 h) -> blocked; repeats do not inflate n
    recs=[]
    for e in range(15):
        for k in range(3):
            recs.append({"id":f"V{e}:day","market":"Volatility 25 Index","mode":"day","direction":"SELL","status":"resolved",
                         "opened_epoch":e*100000+k*900,"r":-1.0 if e%5 else 0.0})
    live=build_live_precision(recs)
    b=live["Volatility|SELL|day"]
    assert b["episodes"]==15 and b["status"]=="BLOQUÉ", b
    row={"market":"Volatility 25 (1s) Index","mode":"day","final_verdict":"SELL","execution_state":"EXECUTE_NOW","execution":{"state":"EXECUTE_NOW"}}
    apply_evidence(row,{},{},live)
    assert row["final_verdict"]=="ATTENDRE" and row["precision_gate"]["id"]=="live_evidence"
    buy={"market":"Volatility 25 Index","mode":"day","final_verdict":"BUY","execution_state":"EXECUTE_NOW"}
    apply_evidence(buy,{},{},live)
    assert buy["final_verdict"]=="BUY"
    assert market_family("EUR/USD")=="Forex" and market_family("Volatility 10 (1s) Index")=="Volatility"
    print(VERSION+" self-test passed")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--signals",default=str(DEFAULT_SIGNALS))
    parser.add_argument("--candles",default=str(DEFAULT_CANDLES))
    parser.add_argument("--memory",default=str(DEFAULT_MEMORY))
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test(); return
    run(Path(args.signals),Path(args.candles),Path(args.memory))


if __name__=="__main__":
    main()

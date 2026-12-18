"""Reproducible synthetic retail forecasts and planning snapshots. Python 3.10+."""
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
import argparse
import csv
import json
import math
import random
import sqlite3
from collections import defaultdict

ROOT = Path(__file__).resolve().parent
START = date(2026, 4, 6)
DAYS = 210
HORIZON = 21
MODELS = ("seasonal_naive", "adaptive")
DEV = (98, 112, 126, 140, 154)
TEST = (168, 182, 196)
WEEK = (0.76, 0.85, 0.94, 1, 1.13, 1.44, 1.25)
STORES = ("Adyar", "Anna Nagar", "Velachery")
ITEMS = (
    ("Coffee Beans", "Pantry", 16, 6, 0), ("Oat Milk", "Pantry", 12, 6, 0),
    ("Sparkling Water", "Beverages", 22, 12, 0), ("Cold Brew", "Beverages", 13, 8, 0),
    ("Dish Tablets", "Home", 6, 4, 0), ("Laundry Refill", "Home", 9, 4, 0),
    ("Water Filter", "Home", 4, 2, 1), ("Ceramic Dripper", "Pantry", 3, 2, 1),
)

def iso(day):
    return (START + timedelta(days=day)).isoformat()

def database(path=":memory:"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript((ROOT / "schema.sql").read_text())
    return db

def seed(db, seed_value=360):
    r = random.Random(seed_value)
    db.executemany("INSERT INTO store VALUES(?,?)", [(f"S{i+1}", s) for i,s in enumerate(STORES)])
    db.executemany("INSERT INTO supplier VALUES(?,?,?)", [("V1","Coastline Foods",3),("V2","Metro Wholesale",5),("V3","Harbour Supply",8)])
    for i,(name,dept,base,pack,sparse) in enumerate(ITEMS):
        item = f"P{i+1:02d}"
        db.execute("INSERT INTO sku VALUES(?,?,?,?,?,?)",(item,name,dept,f"V{1+i%3}",pack,sparse))
        for si in range(3):
            store = f"S{si+1}"
            db.execute("INSERT INTO assortment VALUES(?,?)",(store,item))
            stock = [1.7, 8, 3.5, 14, 5, 10, 4, 1][(si*3+i)%8]
            on_hand = max(1,round(base*stock*(0.55 if sparse else 1)))
            db.execute("INSERT INTO snapshot VALUES(?,?,?,?,?)",(store,item,on_hand,pack*4 if (si+i)%3==0 else 0,(si+i)%6+2))
            rows = []
            for day in range(DAYS):
                promo = int((day + i*9 + si*7) % 43 in (1,2,3,4,5))
                scale = base * (0.87 + 0.14*si) * (1 + (0.26+0.06*(i%3))*day/DAYS)
                demand = (r.randint(1,base+3) if r.random()<0.21+0.04*si else 0) if sparse else max(0,round(r.gauss(scale*WEEK[day%7]*(1+0.4*promo),max(1.5,scale*.12))))
                if r.random() < .033: continue
                limit = r.randint(0,max(2,int(base*.8))) if r.random() < (.11 if not sparse else .06) else max(demand+1,round(base*4))
                rows.append((store,item,iso(day),limit,min(demand,limit),promo))
            db.executemany("INSERT INTO daily_stock VALUES(?,?,?,?,?,?)",rows)
    db.commit()

def extract(db):
    keys = [dict(r) for r in db.execute("SELECT * FROM planning_keys ORDER BY store_id,sku_id")]
    if not keys or any(k["on_hand"] is None for k in keys):
        raise ValueError("Missing assortment or current stock snapshot; planning halted")
    data = defaultdict(dict)
    for row in db.execute("SELECT * FROM signal ORDER BY day"):
        try:
            d = (date.fromisoformat(row["day"])-START).days
        except ValueError as e:
            raise ValueError("Invalid observation date") from e
        if iso(d) != row["day"] or not 0<=d<DAYS:
            raise ValueError("Observation outside historical calendar")
        data[row["store_id"],row["sku_id"]][d] = (row["sold"],row["promo"],bool(row["censored"]))
    return keys,data

def history(series,cut):
    return [(d,y,p) for d,(y,p,c) in sorted(series.items()) if d<cut and not c]

def weighted(rows, t):
    if not rows: return 0.
    weights = [0.5**((t-d)/27) for d,_,_ in rows]
    return sum(w*y for w,(_,y,_) in zip(weights,rows))/sum(weights)

def croston(rows, alpha=.25):
    """SBA: event sizes and gaps in observed uncensored periods, not elapsed unobserved days."""
    size = gap = 0.
    last = None
    for j, (_,y,_) in enumerate(rows):
        if not y: continue
        if last is None: size,gap = y,j+1
        else: size,gap = size+alpha*(y-size),gap+alpha*(j-last-gap)
        last = j
    return (1-alpha/2)*size/max(1,gap)

def forecasts(series,cut,flags,sparse,model):
    hist = history(series,cut)
    normal = [v for v in hist if not v[2]] or hist
    if not normal: return [0.]*len(flags)
    if model == "seasonal_naive":
        # Fixed origin: never use same-horizon actuals; use latest same weekday if available.
        last = {d%7:y for d,y,_ in normal}
        return [float(last.get((cut+j)%7,mean(y for _,y,_ in normal[-28:]))) for j in range(len(flags))]
    if sparse:
        return [croston(hist)]*len(flags)
    overall = weighted(normal,cut)
    dow = {}
    for i in range(7):
        same = [r for r in normal if r[0]%7==i]
        dow[i] = (weighted(same,cut)*len(same)+overall*2)/(len(same)+2)
    ratios = [y/max(1,dow[d%7]) for d,y,p in hist if p and d>=cut-84]
    # Small-sample prior at 1.25, clamped to discourage implausible extrapolation.
    lift = max(1,min(1.8,(sum(ratios)+4*1.25)/(len(ratios)+4)))
    return [dow[(cut+j)%7]*(lift if p else 1.) for j,p in enumerate(flags)]

def observations(series,origins,sparse,model):
    for cut in origins:
        # Promotions are a predetermined calendar, never future sales/inventory.
        flags = [series.get(d,(None,planned_promo(d),None))[1] for d in range(cut,cut+14)]
        for j,pred in enumerate(forecasts(series,cut,flags,sparse,model)):
            row = series.get(cut+j)
            if row is not None and not row[2]:
                yield row[0],pred

def planned_promo(_day):
    # Historical flag fallback only for missing rows (not scored); synthetic future scenarios are explicit.
    return 0

def metrics(pairs):
    pairs = list(pairs)
    n = len(pairs)
    denom = sum(y for y,_ in pairs)
    errors = [f-y for y,f in pairs]
    mae = sum(map(abs,errors))/n if n else None
    return {"n":n,"units":denom,"mae":round(mae,3) if n else None,
            "wape":round(sum(map(abs,errors))/denom*100,2) if denom else None,
            "bias":round(sum(errors)/denom*100,2) if denom else None}

def q(values,p):
    s=sorted(values)
    return s[round((len(s)-1)*p)] if s else 0.

def choose(dev):
    return min(MODELS,key=lambda m: (dev[m]["mae"] if dev[m]["mae"] is not None else math.inf, MODELS.index(m)))

def daily_balance(demand, on_hand, inbound, eta):
    end=on_hand
    first=None
    units=0.
    levels=[]
    for i,amount in enumerate(demand,1):
        if i==eta: end+=inbound
        shortage=max(0.,amount-end)
        if shortage>1e-9 and first is None: first=i
        units+=shortage
        end=max(0.,end-amount)
        levels.append(round(end,1))
    return first,units,levels

def plan(forecast, high, k, delay, promo, buffer):
    lead=k["lead_days"]+delay
    central=[v*(1+promo/100 if 3<=i<=7 else 1) for i,v in enumerate(forecast,1)]
    upper=[v*(1+promo/100 if 3<=i<=7 else 1) for i,v in enumerate(high,1)]
    first,loss,levels=daily_balance(central,k["on_hand"],k["inbound"],k["eta_days"])
    stress,_,_=daily_balance(upper,k["on_hand"],k["inbound"],k["eta_days"])
    # Review every seven days. Inbound at start of day; recommended order can first arrive day lead+1.
    cover=min(len(central),lead+7)
    target=sum(central[:cover]) + buffer*mean(central[:7])
    position=k["on_hand"]+(k["inbound"] if k["eta_days"]<=cover else 0)
    suggested=math.ceil(max(0,target-position-1e-9)/k["pack"])*k["pack"]
    if first and first<=lead: risk="Urgent"
    elif first and first<=cover or stress and stress<=lead: risk="Watch"
    else: risk="Stable"
    return {"risk":risk,"first":first,"stress":stress,"short":round(loss,1),"order":suggested,"position":position,
            "target":round(target,1),"lead":lead,"cover":cover,"levels":levels}

def build(db, seed_value):
    keys,data=extract(db)
    result=[]
    pooled=defaultdict(list)
    score_coverage=[]
    for k in keys:
        series=data[k["store_id"],k["sku_id"]]
        dev={m:list(observations(series,DEV,k["sparse"],m)) for m in MODELS}
        dm={m:metrics(p) for m,p in dev.items()}
        chosen=choose(dm)
        hold={m:list(observations(series,TEST,k["sparse"],m)) for m in MODELS}
        for m,pairs in hold.items(): pooled[m].extend(pairs)
        pooled["selected"].extend(hold[chosen])
        residuals=[y-f for y,f in dev[chosen]]
        lower,upper=q(residuals,.1),q(residuals,.9)
        score_coverage.extend(max(0,f+lower)<=y<=max(0,f+upper) for y,f in hold[chosen])
        mid=[round(v,2) for v in forecasts(series,DAYS,[0]*HORIZON,k["sparse"],chosen)]
        high=[round(max(v,v+upper),2) for v in mid] if residuals else mid[:]
        low=[round(max(0,min(v,v+lower)),2) for v in mid]
        m = {**k,"model":chosen,"dev":dm,"holdout":{m:metrics(p) for m,p in hold.items()},
             "residual_n":len(residuals),"mid":mid,"low":low,"high":high,"missing":DAYS-len(series),
             "censored":sum(c for _,_,c in series.values()),"history":[None if d not in series or series[d][2] else series[d][0] for d in range(DAYS-28,DAYS)]}
        m["scenarios"]= {f"{d}:{p}:{b}":plan(mid,high,k,d,p,b) for d in (0,2,4) for p in (0,20,40) for b in (0,2,5)}
        result.append(m)
    return {"as_of":iso(DAYS),"history_start":iso(0),"history_days":DAYS,"seed":seed_value,"horizon":HORIZON,
            "dev_origins":[iso(i) for i in DEV],"test_origins":[iso(i) for i in TEST],"rows":result,
            "metrics":{m:metrics(v) for m,v in pooled.items()},
            "coverage":{"in":sum(score_coverage),"scored":len(score_coverage)}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"dist")
    parser.add_argument("--seed",type=int,default=360)
    parser.add_argument("--audit-dir",type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with database() as db:
        seed(db,args.seed)
        result=build(db,args.seed)
        if args.audit_dir:
            args.audit_dir.mkdir(parents=True,exist_ok=True)
            with (args.audit_dir/"retail.sql").open("w") as dump:
                dump.write("PRAGMA foreign_keys=OFF;\n")
                for line in db.iterdump(): dump.write(line+"\n")
                dump.write("PRAGMA foreign_keys=ON;\n")
            with (args.audit_dir/"holdout_metrics.csv").open("w",newline="") as csvfile:
                writer=csv.DictWriter(csvfile,fieldnames=["model","n","units","mae","wape","bias"])
                writer.writeheader()
                writer.writerows({"model":k,**v} for k,v in result["metrics"].items())
        (args.out/"data.js").write_text("window.PLANNER = "+json.dumps(result,separators=(",",":"))+";\n")
    print(json.dumps({"rows":len(result["rows"]),"metrics":result["metrics"],"coverage":result["coverage"]},indent=2))
if __name__=="__main__":
    main()

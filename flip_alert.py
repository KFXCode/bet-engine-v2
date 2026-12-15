"""Flip alert in Ken's standard table format. A flip is always judged against the OPENING line
(same as daily_moves.py): the opening favorite is now the underdog, or a pick'em became a favorite.
    python3 flip_alert.py --new            # only flips since the last check
    python3 flip_alert.py --new --win 0.75 --sport basketball_ncaab
"""
import json,subprocess,sys
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York"); now=datetime.now(timezone.utc)
NEWONLY="--new" in sys.argv
WIN=float(sys.argv[sys.argv.index("--win")+1]) if "--win" in sys.argv else (17.5 if datetime.now(ET).hour<12 else 3.1)
ONLY=sys.argv[sys.argv.index("--sport")+1] if "--sport" in sys.argv else None
SP={"americanfootball_nfl":"🏈 NFL","basketball_nba":"🏀 NBA","americanfootball_ncaaf":"🏈 College football","basketball_ncaab":"🏀 College basketball"}
if ONLY: SP={k:v for k,v in SP.items() if k==ONLY}
MD={"fanduel":"FanDuel","draftkings":"DraftKings","betmgm":"BetMGM","williamhill_us":"Caesars","betrivers":"BetRivers","espnbet":"ESPN Bet","fanatics":"Fanatics"}
sys.path.insert(0,".")
from daily_moves import short
shas=subprocess.run(["git","log","--reverse","--since=14 days ago","--format=%H %ct","--","bank_odds.json"],capture_output=True,text=True).stdout.split()
hist={}
for i in range(0,len(shas),2):
    sha,ct=shas[i],datetime.fromtimestamp(int(shas[i+1]),timezone.utc)
    try: d=json.loads(subprocess.run(["git","show",sha+":bank_odds.json"],capture_output=True,text=True).stdout)
    except Exception: continue
    for sk in SP:
        for e in ((d.get("sports") or {}).get(sk) or {}).get("events") or []:
            t=datetime.fromisoformat(e["commence_time"].replace("Z","+00:00"))
            if t<=now or t>now+timedelta(days=2): continue
            H,A=e["home_team"],e["away_team"]
            key=(sk,)+tuple(sorted([H,A]))+(t.astimezone(ET).date(),)
            bk={b["key"]:b for b in e["bookmakers"]}
            p=next((bk[k] for k in ("pinnacle","lowvig","betonlineag") if k in bk and any(m["key"]=="spreads" for m in bk[k]["markets"])),None)
            if not p: continue
            m=next(m for m in p["markets"] if m["key"]=="spreads")
            hs=next((o.get("point") for o in m["outcomes"] if o["name"]==H),None)
            if hs is None: continue
            best={}
            for k,n in MD.items():
                for mm in (bk.get(k) or {}).get("markets",[]):
                    if mm["key"]=="h2h":
                        for o in mm["outcomes"]:
                            if o["name"] not in best or o["price"]>best[o["name"]][0]: best[o["name"]]=(o["price"],n)
            g=hist.setdefault(key,{"sk":sk,"t":t,"pts":[]})
            g["H"],g["A"]=H,A
            g["pts"].append((hs,best,ct))   # home spread
rows={}
for g in hist.values():
    pts=g["pts"]
    if len(pts)<2: continue
    o,last=pts[0][0],pts[-1][0]
    if last==0 or not (o*last<0 or o==0) or abs(last-o)>8: continue   # flip vs the OPENING line only
    if NEWONLY:
        k=max(i for i,(p,*_) in enumerate(pts) if p*last<=0)
        if k==len(pts)-1 or pts[k+1][2] < now-timedelta(hours=WIN): continue
    pro=g["sk"] in ("americanfootball_nfl","basketball_nba")
    H,A=short(g["H"],pro),short(g["A"],pro)
    favfull=g["H"] if last<0 else g["A"]; fav=H if last<0 else A
    opened="pick'em" if o==0 else (f"{H} {o:+g}" if o<0 else f"{A} {-o:+g}")
    best=pts[-1][1].get(favfull)
    now_txt=f"**{fav} {-abs(last):+g}**"+(f" (ML {best[0]:+d} {best[1]})" if best else "")
    rows.setdefault(g["sk"],[]).append((g["t"],f"| **{A} @ {H}** {g['t'].astimezone(ET):%-I:%M} | {opened} | {now_txt} | **{fav}** 🔄 |"))
if not rows: print("NONE"); sys.exit()
for sk,lab in SP.items():
    if sk in rows:
        print(f"## {lab}\n\n| Game | Opened | Now | Money on |\n|---|---|---|---|")
        for _,r in sorted(rows[sk]): print(r)
        print()

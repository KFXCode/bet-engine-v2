"""Daily line movement board — Ken's standard format.

Prints, for every game today that hasn't started yet (NFL, NBA, college
basketball, college football), the sharp spread when we first saw it vs now,
which way the money went, and the current moneyline of the favorite.
Uses the git history of bank_odds.json (no odds credits).

    python3 daily_moves.py            # today's games, Eastern time
    python3 daily_moves.py --all      # include games that already started

Format rules (keep this exact layout every day):
  - one table per sport: Game | Opened | Now | Money on
  - spreads are shown from the FAVORITE's side ("Chiefs -2.5")
  - 🔄 = flip (favorite changed sides, or a pick'em became a favorite)
  - ⬆️ = moved 1.5 to 2.5 points, ⬆️⬆️ = moved 3+ points
  - rows that moved 1+ point or flipped are bold
  - NFL / NBA / college football: every game. College basketball: only games
    that moved 1+ point (or flipped), skipping 20+ point blowout lines; the
    rest are summed up in one line.
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
NOW = datetime.now(timezone.utc)
SPORTS = [("americanfootball_nfl", "🏈 NFL"), ("basketball_nba", "🏀 NBA"),
          ("americanfootball_ncaaf", "🏈 College football"), ("basketball_ncaab", "🏀 College basketball")]
SHARP = ("pinnacle", "lowvig", "betonlineag")

# short team names: drop the mascot (last word, or last two for a few)
TWO_WORD = ("Red Sox", "White Sox", "Blue Jays", "Trail Blazers", "Maple Leafs", "Golden Knights",
            "Red Wings", "Blue Jackets", "Fighting Irish", "Tar Heels", "Blue Devils", "Crimson Tide",
            "Red Raiders", "Golden Eagles", "Mean Green", "Ragin Cajuns", "Golden Gophers", "Sun Devils",
            "Golden Bears", "Nittany Lions", "Black Knights", "Horned Frogs", "Yellow Jackets",
            "Wolf Pack", "Rainbow Warriors", "Scarlet Knights", "Fighting Illini", "Demon Deacons",
            "Golden Hurricane", "Golden Flashes", "Red Storm", "Blue Hens", "Mountain Hawks",
            "Golden Griffins", "Purple Eagles", "Big Green", "Big Red", "Red Foxes", "Great Danes",
            "Golden Panthers", "Thundering Herd", "Green Wave", "Red Wolves", "Blue Raiders")
NFL_NBA_SHORT = {  # cities that share a name
    "Los Angeles Chargers": "Chargers", "Los Angeles Rams": "Rams", "New York Giants": "Giants",
    "New York Jets": "Jets", "Los Angeles Lakers": "Lakers", "Los Angeles Clippers": "Clippers",
}


def short(team: str, pro: bool) -> str:
    if team in NFL_NBA_SHORT:
        return NFL_NBA_SHORT[team]
    if pro:  # pro teams: mascot is the familiar name
        for t in TWO_WORD:
            if team.endswith(" " + t):
                return t
        if team.endswith("76ers"):
            return "76ers"
        return team.split()[-1]
    for t in TWO_WORD:  # college: school name
        if team.endswith(" " + t):
            return team[: -len(t) - 1]
    name = team.rsplit(" ", 1)[0] if " " in team else team
    for w in (" Fighting", " Golden", " Blue", " Red", " Green", " Mean", " Big", " Purple", " Black", " Scarlet"):
        if name.endswith(w):          # e.g. "Campbell Fighting Camels" -> "Campbell"
            name = name[: -len(w)]
    return name


def sharp_market(bk: dict, key: str):
    for k in SHARP:
        if k in bk:
            m = next((m for m in bk[k]["markets"] if m["key"] == key), None)
            if m:
                return m
    return None


def history(today_only: bool):
    out = subprocess.run(["git", "log", "--reverse", "--since=14 days ago", "--format=%H",
                          "--", "bank_odds.json"], capture_output=True, text=True).stdout.split()
    day = datetime.now(ET).date()
    games, last_fetch = {}, {}
    for sha in out:
        try:
            d = json.loads(subprocess.run(["git", "show", sha + ":bank_odds.json"],
                                          capture_output=True, text=True).stdout)
        except Exception:
            continue
        for sk, _ in SPORTS:
            s = (d.get("sports") or {}).get(sk) or {}
            fetched = s.get("fetched_at")
            for e in s.get("events") or []:
                t = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00"))
                if today_only and t.astimezone(ET).date() != day:
                    continue
                bk = {b["key"]: b for b in e["bookmakers"]}
                home, away = e["home_team"], e["away_team"]
                sp, ml = sharp_market(bk, "spreads"), sharp_market(bk, "h2h")
                hs = next((o.get("point") for o in (sp or {}).get("outcomes", []) if o["name"] == home), None)
                if hs is None:
                    continue
                mls = {o["name"]: o["price"] for o in (ml or {}).get("outcomes", [])}
                g = games.setdefault((sk, away, home), {"t": t, "snaps": []})
                g["t"] = t
                if not g["snaps"] or g["snaps"][-1]["fetched"] != fetched:
                    g["snaps"].append({"fetched": fetched, "hs": hs, "ml": mls})
                last_fetch[sk] = fetched
    return games, last_fetch


def fav_line(team_short_home, team_short_away, hs):
    """Spread from the favorite's side."""
    if hs == 0:
        return "pick'em"
    return f"{team_short_home} {hs:+g}" if hs < 0 else f"{team_short_away} {-hs:+g}"


def build(include_started=False):
    games, last_fetch = history(today_only=True)
    blocks, notes = [], []
    for sk, title in SPORTS:
        pro = sk in ("americanfootball_nfl", "basketball_nba")
        rows = []
        for (s, away, home), g in games.items():
            if s != sk or (not include_started and g["t"] <= NOW):
                continue
            o, n = g["snaps"][0], g["snaps"][-1]
            A, H = short(away, pro), short(home, pro)
            ho, hn = o["hs"], n["hs"]
            move = abs(hn - ho)
            flip = (ho * hn < 0) or (ho == 0 and hn != 0)
            fav_now = home if hn < 0 else away if hn > 0 else None
            ml = n["ml"].get(fav_now) if fav_now else None
            now_txt = fav_line(H, A, hn) + (f" (ML {ml:+d})" if ml is not None else "")
            # money went to the team whose number got better for them
            if hn == ho:
                money = "flat"
            elif hn < ho:
                money = H
            else:
                money = A
            tag = "🔄" if flip else ("⬆️⬆️" if move >= 3 else "⬆️" if move >= 1.5 else "")
            bold = flip or move >= 1
            gtxt = f"{A} @ {H} {g['t'].astimezone(ET):%-I:%M}"
            if bold:
                gtxt = f"**{A} @ {H}** {g['t'].astimezone(ET):%-I:%M}"
                now_txt = f"**{now_txt.split(' (')[0]}**" + (f" (ML {ml:+d})" if ml is not None else "")
                money = f"**{money}**"
            if tag:
                money += f" {tag}"
            rows.append({"t": g["t"], "big": abs(hn) >= 20, "move": move, "flip": flip, "bold": bold,
                         "cells": (gtxt, fav_line(H, A, ho), now_txt, money)})
        if not rows:
            continue
        college_hoops = sk == "basketball_ncaab"
        if college_hoops:
            shown = sorted([r for r in rows if r["bold"] and not r["big"]], key=lambda r: (-r["flip"], -r["move"], r["t"]))
            rest = len(rows) - len(shown)
            head = f"## {title}: games that moved"
        else:
            shown = sorted(rows, key=lambda r: (r["t"], -r["flip"], -r["move"]))
            rest = 0
            head = f"## {title}"
        lines = [head, "", "| Game | Opened | Now | Money on |", "|---|---|---|---|"]
        lines += ["| " + " | ".join(r["cells"]) + " |" for r in shown]
        if college_hoops:
            lines += ["", f"The other {rest} college games barely moved (less than 1 point) or are 20+ point blowout lines." if shown
                      else f"None of the {rest} college games moved 1 point or more."]
        blocks.append("\n".join(lines))
    stamp = max((v for v in last_fetch.values() if v), default=None)
    asof = datetime.fromisoformat(stamp).astimezone(ET).strftime("%-I:%M %p") if stamp else "?"
    return asof, "\n\n".join(blocks)


if __name__ == "__main__":
    asof, text = build(include_started="--all" in sys.argv)
    print(f"Newest prices: {asof}\n")
    print(text if text else "NO GAMES")

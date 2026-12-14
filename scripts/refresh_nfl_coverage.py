#!/usr/bin/env python3
"""Refresh public NFL local-TV assignments, without guessing missing markets."""
import datetime as dt
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://nflcoveragemaps.com/"
CACHE = Path("nfl-coverage.json")
UTC = dt.timezone.utc
NAMES = {
    "la":"Los Angeles", "cincinnati":"Cincinnati", "new_york":"New York",
    "chicago":"Chicago", "dallas":"Dallas-Fort Worth", "boston":"Boston",
    "miami":"Miami", "denver":"Denver", "san_francisco":"San Francisco-Oakland-San Jose",
}
TEAMS = dict(zip(
    "CIN LAC LAR KC BUF DAL PIT SF NE MIA DEN CHI NYG NYJ ARI ATL BAL CAR CLE DET GB HOU IND_NFL JAX LV MIN NO PHI SEA TB TEN WAS".split(),
    "Cincinnati Bengals|Los Angeles Chargers|Los Angeles Rams|Kansas City Chiefs|Buffalo Bills|Dallas Cowboys|Pittsburgh Steelers|San Francisco 49ers|New England Patriots|Miami Dolphins|Denver Broncos|Chicago Bears|New York Giants|New York Jets|Arizona Cardinals|Atlanta Falcons|Baltimore Ravens|Carolina Panthers|Cleveland Browns|Detroit Lions|Green Bay Packers|Houston Texans|Indianapolis Colts|Jacksonville Jaguars|Las Vegas Raiders|Minnesota Vikings|New Orleans Saints|Philadelphia Eagles|Seattle Seahawks|Tampa Bay Buccaneers|Tennessee Titans|Washington Commanders".split("|")
))
def norm(s):
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.title, self.skip, self.in_title = [], [], 0, False
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","noscript","svg"):
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if tag in ("p","div","li","h1","h2","h3","h4","section","summary","br"):
            self.parts.append(" ")
    def handle_endtag(self, tag):
        if tag in ("script","style","noscript","svg"):
            self.skip = max(0,self.skip-1)
        if tag == "title":
            self.in_title = False
        if tag in ("p","div","li","h1","h2","h3","h4","section","summary"):
            self.parts.append(" ")
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
            if self.in_title:
                self.title.append(data)

def week_for(day):
    year = day.year - (day.month < 3)
    sep = dt.date(year,9,1)
    first = sep + dt.timedelta(days=(-sep.weekday()) % 7 + 6)
    return year, (day-first).days // 7 + 1

def parse(html, day, year):
    page = Page()
    page.feed(html)
    text = re.sub(r"\s+"," ","".join(page.parts))
    if not re.search(r"\b"+str(year)+r"\b","".join(page.title)):
        return []
    if not re.search(r"Sunday,?\s+"+day.strftime("%B")+r"\s+"+str(day.day)+r"\b",text,re.I):
        return []
    heads = list(re.finditer(r"Every market, by game\s*\(\s*(FOX|CBS),\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*ET\s*\)",text,re.I))
    team_ids = {norm(name):tid for tid,name in TEAMS.items()}
    pattern = "|".join(map(re.escape,TEAMS.values()))
    matchup = re.compile(r"("+pattern+r")\s+at\s+("+pattern+r")\s*\(\d+\)\s*:",re.I)
    rows = []
    for i,h in enumerate(heads):
        section = text[h.end():heads[i+1].start() if i+1<len(heads) else len(text)]
        minute = (int(h[2])%12 + (12 if h[4].upper()=="PM" else 0))*60+int(h[3])
        games = list(matchup.finditer(section))
        for j,g in enumerate(games):
            listing = section[g.end():games[j+1].start() if j+1<len(games) else len(section)]
            listing = re.split(r"\.(?=\s|$)(?!\s*(?:Paul|Louis|Joseph)\b)",listing,maxsplit=1)[0]
            listed = {norm(n) for n in listing.split(",")}
            markets = [key for key,name in NAMES.items() if norm(name) in listed]
            if markets:
                rows.append(dict(dayKey=day.isoformat(),network=h[1].upper(),minute=minute,
                                 away=team_ids[norm(g[1])],home=team_ids[norm(g[2])],markets=markets))
    return rows

def main():
    now=dt.datetime.now(UTC)
    today=now.date()
    try:
        days=json.loads(CACHE.read_text())["days"]
    except (OSError,ValueError,KeyError):
        days={}
    # Keep only recent and upcoming Sundays; never refresh the timestamp of old data on failure.
    days={k:v for k,v in days.items() if (today-dt.timedelta(days=8)).isoformat()<=k<=(today+dt.timedelta(days=35)).isoformat()}
    first=today-dt.timedelta(days=(today.weekday()+1)%7)
    for offset in (0,7,14,21,28,35):
        day=first+dt.timedelta(days=offset)
        year,week=week_for(day)
        if not 1<=week<=18:
            continue
        try:
            req=urllib.request.Request(BASE+f"week-{week}/",headers={"User-Agent":"StreamCheck/1.0 (public broadcast listings cache)"})
            with urllib.request.urlopen(req,timeout=20) as response:
                html=response.read(4_000_000).decode("utf-8",errors="replace")
            rows=parse(html,day,year)
            if rows:
                days[day.isoformat()]={"fetchedAt":now.isoformat(),"rows":rows}
            print(f"{day}: {len(rows)} matched rows")
        except Exception as exc:
            print(f"{day}: unavailable ({exc})")
    CACHE.write_text(json.dumps({"days":days},indent=2,sort_keys=True)+"\n")
if __name__=="__main__":
    main()

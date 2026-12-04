"""Fetch today's Google Flights prices (gf.py) and refresh index.html + data.json.

Prices shown are for the *tracked* flight of each trip (same flight to Japan as
listed in the "Price-tracked trips" table). "Today's check" is a copy of that table.
"""
import datetime, json, re, subprocess, sys

try:
    from zoneinfo import ZoneInfo
    now = datetime.datetime.now(ZoneInfo("Europe/Lisbon"))
except ImportError:  # local testing on old Python
    now = datetime.datetime.now()

# The tracked flight to Japan for each trip: (airline text, departure time, duration in minutes)
TRACKED = {
    "A": ("British Airways", "6:45 PM", 1695),   # BA507+BA7
    "B": ("British Airways", "6:45 PM", 1695),   # BA507+BA7
    "C": ("British Airways", "6:45 PM", 1695),   # BA507+BA7
    "D": ("British Airways", "7:20 AM", 1175),   # BA509+BA5
    "E": ("Lufthansa", "6:20 AM", 995),          # LH1789+NH218
}

import os
if os.environ.get("GF_JSON"):  # local preview: reuse saved gf.py output instead of fetching
    data = json.load(open(os.environ["GF_JSON"], encoding="utf-8"))
else:
    data = json.loads(subprocess.run([sys.executable, "gf.py"], capture_output=True, text=True, check=True).stdout)

def tracked_offer(t):
    airline, dep, dur = TRACKED[t["trip"]]
    for o in t.get("offers", []):  # sorted by price, cheapest first
        if o["dep"] == dep and o["to_japan_min"] == dur and o["airline"].startswith(airline):
            return o
    return None

# Price history: every offer Google listed (all airlines), per day and trip. The price meter's
# average/range use all prices from the last 30 days.
WINDOW = 30
try:
    history = json.load(open("history.json", encoding="utf-8"))
except FileNotFoundError:
    history = {}
today_prices = {t["trip"]: sorted(x["price"] for x in t["offers"]) for t in data if t.get("offers")}
if today_prices:
    history[now.date().isoformat()] = today_prices
cutoff = (now.date() - datetime.timedelta(days=WINDOW - 1)).isoformat()
window_days = sorted(d for d in history if d >= cutoff)

for t in data:
    # Preferred: Google's own price history for this search (lowest price of any airline, per day).
    gh = [p for d, p in t.get("price_history") or [] if d >= cutoff]
    if len(gh) >= 7:
        prices = gh
        t["price_days"] = len(gh)
        t["price_src"] = "google_history"
    else:  # fallback: every offer we saved ourselves in history.json
        prices = [p for d in window_days for p in history[d].get(t["trip"], [])]
        t["price_days"] = sum(1 for d in window_days if history[d].get(t["trip"]))
        t["price_src"] = "own_history"
    t["price_avg"] = round(sum(prices) / len(prices)) if prices else None
    t["price_min"] = min(prices) if prices else None
    t["price_max"] = max(prices) if prices else None
    o = tracked_offer(t) if t["ok"] else None
    t["cheapest_any"] = t.get("cheapest")
    t["tracked_found"] = o is not None
    if o:
        # From now on "cheapest" means: today's price of the tracked flight (used by the email too)
        t["cheapest"] = o
        t["under_alert"] = o["price"] < t["alert_eur"]
        t["faster_alt"] = sorted([x for x in t["offers"] if x["price"] <= o["price"] + 80
                                  and x["to_japan_min"] <= o["to_japan_min"] - 180],
                                 key=lambda x: x["to_japan_min"])[:2]
    else:
        t["ok"] = False
        t["cheapest"] = None
        t["under_alert"] = False
        t["faster_alt"] = []

print({t["trip"]: (t["cheapest"]["price"] if t["ok"] else None) for t in data})
if not any(t["ok"] for t in data):
    sys.exit("Tracked flights not found in today's Google Flights results; page left unchanged.")

def eur(v): return f"€{v:,}"
day = f"{now.day} {now:%b %Y}"
short = f"{now.day} {now:%b}"

s = open("index.html", encoding="utf-8").read()

# 1) Prices in the tracked table
for t in data:
    if t["ok"]:
        tag = ' <span class="tag d18">under alert</span>' if t["under_alert"] else ""
        cell = f'<span class="gf">from {eur(t["cheapest"]["price"])}</span>{tag}<span class="fc">Google Flights · {short}</span>'
    else:
        cell = f'<span class="fc">not in Google results on {short}</span>'
    s = re.sub(rf"<!--P_{t['trip']}-->.*?<!--/P_{t['trip']}-->", f"<!--P_{t['trip']}-->{cell}<!--/P_{t['trip']}-->", s, flags=re.S)
    # Price meter: tracked flight's price vs the average of all Google offers for those dates
    if t["price_avg"]:
        val = t["cheapest"]["price"] if t["ok"] else ""
        nd = t["price_days"]
        if t["price_src"] == "google_history":
            leg = f"Round trip · vs last {nd} days"
        else:
            leg = f'Round trip · avg of last {nd} day{"s" if nd != 1 else ""} (own data)'
        meter = (f'<div class="meter" data-kind="eur" data-leg="{leg}" data-val="{val}" data-avg="{t["price_avg"]}" '
                 f'data-min="{t["price_min"]}" data-max="{t["price_max"]}"></div>')
    else:
        meter = '<span class="fc">no Google results today</span>'
    s = re.sub(rf"<!--M_{t['trip']}-->.*?<!--/M_{t['trip']}-->", f"<!--M_{t['trip']}-->{meter}<!--/M_{t['trip']}-->", s, flags=re.S)

# 2) Today's check = copy of the tracked table (with the new prices)
start = s.index("<h2>Price-tracked trips (checked daily)</h2>")
tbl0 = s.index("<table>", start)
tbl1 = s.index("</table>", tbl0) + len("</table>")
table = s[tbl0:tbl1]
table = re.sub(r"<!--/?[PM]_[A-E]-->", "", table)  # markers only once in the page
ok = [t for t in data if t["ok"]]
best = min(ok, key=lambda t: t["cheapest"]["price"])
name = {"LIS": "Lisbon", "OPO": "Porto"}
bd = datetime.date.fromisoformat(best["out"])
box = (f'<div class="best" style="border-left-color:var(--good)">'
       f'<p><strong>Today\'s check · {day}</strong> — the tracked trips with today\'s Google Flights prices (EUR). '
       f'Lowest: <strong>{eur(best["cheapest"]["price"])}</strong> · {name[best["origin"]]} {bd.day} {bd:%b}.</p>'
       f'<div class="scroll">{table}</div></div>')
s = re.sub(r"<!--TODAY-->.*?<!--/TODAY-->", f"<!--TODAY-->{box}<!--/TODAY-->", s, flags=re.S)
s = re.sub(r"<!--UPD-->.*?<!--/UPD-->", f"<!--UPD-->{day}<!--/UPD-->", s, flags=re.S)

open("index.html", "w", encoding="utf-8").write(s)
json.dump(dict(sorted(history.items())), open("history.json", "w", encoding="utf-8"), indent=1)
json.dump({"updated": now.isoformat(timespec="minutes"), "date": now.date().isoformat(), "trips": data},
          open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("updated", day)

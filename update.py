"""Fetch today's Google Flights prices (gf.py) and refresh index.html + data.json."""
import datetime, html, json, re, subprocess, sys
try:
    from zoneinfo import ZoneInfo
    now = datetime.datetime.now(ZoneInfo("Europe/Lisbon"))
except ImportError:  # local testing on old Python
    now = datetime.datetime.now()
data = json.loads(subprocess.run([sys.executable, "gf.py"], capture_output=True, text=True, check=True).stdout)
ok = [t for t in data if t["ok"]]
print({t["trip"]: (t["cheapest"]["price"] if t["ok"] else None) for t in data})
if not ok:
    sys.exit("Google Flights returned nothing for any trip; page left unchanged.")

def hm(m): return f"{m // 60}h {m % 60:02d}m"
def d(s): return datetime.date.fromisoformat(s).strftime("%a %d %b")
def eur(v): return f"€{v:,}"

s = open("index.html", encoding="utf-8").read()
day = f"{now.day} {now:%b %Y}"
short = f"{now.day} {now:%b}"

# Price cells in the tracked table
for t in data:
    if t["ok"]:
        c = t["cheapest"]
        tag = ' <span class="tag d18">under alert</span>' if t["under_alert"] else ""
        cell = f'<span class="gf">from {eur(c["price"])}</span>{tag}<span class="fc">Google Flights · {short}</span>'
    else:
        cell = '<span class="fc">no Google result today</span>'
    s = re.sub(rf"<!--P_{t['trip']}-->.*?<!--/P_{t['trip']}-->", f"<!--P_{t['trip']}-->{cell}<!--/P_{t['trip']}-->", s, flags=re.S)

# Today's box
best = min(ok, key=lambda t: t["cheapest"]["price"])
rows = []
alts = []
for t in data:
    name = {"LIS": "Lisbon", "OPO": "Porto"}[t["origin"]]
    if not t["ok"]:
        rows.append(f"<tr><td>{name}</td><td class='num'>{d(t['out'])} → {d(t['ret'])}</td><td colspan='5'>No Google result today</td></tr>")
        continue
    c = t["cheapest"]
    pct = (c["to_japan_min"] - t["avg_to_japan_min"]) / t["avg_to_japan_min"] * 100
    lay = "<br>".join(html.escape(x) for x in c["layovers"]) or "-"
    alert = ' <span class="tag d18">under alert</span>' if t["under_alert"] else ""
    rows.append(
        f"<tr><td>{name}</td><td class='num'>{d(t['out'])} → {d(t['ret'])}</td>"
        f"<td class='num price'>{eur(c['price'])}{alert}</td>"
        f"<td>{html.escape(c['airline'])}<br><span class='fn'>dep {c['dep']} · lands {c['arrives']}</span></td>"
        f"<td class='num'><b>{hm(c['to_japan_min'])}</b><br><span class='fn' style='color:var(--{'good' if pct < 0 else 'bad'})'>{pct:+.0f}% vs avg {hm(t['avg_to_japan_min'])}</span></td>"
        f"<td class='layover'>{lay}</td>"
        f"<td><a class='btn' target='_blank' rel='noopener' href='{t['link']}'>Google Flights ↗</a></td></tr>")
    for a in t["faster_alt"]:
        alts.append(f"<li>{name} {d(t['out'])}: {html.escape(a['airline'])} dep {a['dep']}, <b>{hm(a['to_japan_min'])}</b> "
                    f"({'; '.join(a['layovers']) or '-'}) for <b>{eur(a['price'])}</b> "
                    f"(+€{a['price'] - c['price']}, {hm(c['to_japan_min'] - a['to_japan_min'])} faster)</li>")
b = best["cheapest"]
box = (f'<div class="best" style="border-left-color:var(--good)">'
       f'<p><strong>Today\'s check · {day}</strong> (Google Flights, EUR). Cheapest: <strong>{eur(b["price"])}</strong> · '
       f'{"Lisbon" if best["origin"] == "LIS" else "Porto"} {d(best["out"])} → {d(best["ret"])} · {html.escape(b["airline"])} · {hm(b["to_japan_min"])} to Japan. '
       f'The cheapest flight today may differ from the flights listed in the tracked table.</p>'
       f'<div class="scroll"><table><thead><tr><th>From</th><th>Dates</th><th>Cheapest today</th><th>Flight</th><th>To Japan</th><th>Layover</th><th>Link</th></tr></thead>'
       f'<tbody>{"".join(rows)}</tbody></table></div>'
       + (f'<p style="margin-top:10px"><strong>Faster for a little more</strong></p><ul>{"".join(alts)}</ul>' if alts else "")
       + "</div>")
s = re.sub(r"<!--TODAY-->.*?<!--/TODAY-->", f"<!--TODAY-->{box}<!--/TODAY-->", s, flags=re.S)
s = re.sub(r"<!--UPD-->.*?<!--/UPD-->", f"<!--UPD-->{day}<!--/UPD-->", s, flags=re.S)

open("index.html", "w", encoding="utf-8").write(s)
json.dump({"updated": now.isoformat(timespec="minutes"), "date": now.date().isoformat(), "trips": data},
          open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("updated", day)

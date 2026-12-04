import re, subprocess, json, html, time, datetime
TRIPS = [("A","LIS","2027-04-01","2027-04-20",960),("B","LIS","2027-04-08","2027-04-27",960),
         ("C","LIS","2027-04-15","2027-05-04",936),("D","LIS","2027-04-22","2027-05-11",936),
         ("E","OPO","2027-04-15","2027-05-04",1140)]
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
COOKIE="CONSENT=YES+; SOCS=CAESEwgDEgk0ODE3Nzk3MjQaAmVuIAEaBgiA_LyaBg"
def mins(t):
    h=re.search(r'(\d+) hr',t); m=re.search(r'(\d+) min',t)
    return (int(h.group(1)) if h else 0)*60+(int(m.group(1)) if m else 0)
rc=subprocess.run(["curl","-s","-o","/dev/null","-w","%{http_code}","--max-time","15","https://www.google.com/travel/flights"],capture_output=True,text=True).stdout.strip()
REACHABLE = rc not in ("","000")
out=[]
for k,o,d,r,alert in TRIPS:
    url=f"https://www.google.com/travel/flights?q=Flights%20from%20{o}%20to%20TYO%20on%20{d}%20through%20{r}%20economy&curr=EUR&hl=en&gl=PT"
    pages=[]
    for attempt in (range(12) if REACHABLE else []):
        if len(pages)>=3: break
        if attempt: time.sleep(5)
        try:
            p=subprocess.run(["curl","-s","--max-time","40","-A",UA,"-H","Accept-Language: en","-b",COOKIE,url],
                             capture_output=True,text=True,encoding="utf-8",errors="ignore").stdout
        except Exception:
            p=""
        if "euros round trip total" in p: pages.append(p)
    page=html.unescape(" ".join(pages)).replace(chr(0x202f)," ").replace(chr(0xa0)," ")
    best_by_key={}
    for m in re.finditer(r'From (\d+) euros round trip total\. ([^"]*?Total duration [^.]*\.)(.{0,300}?)(?:Select flight|")',page):
        price=int(m.group(1)); body=m.group(2); tail=m.group(3)
        airline=re.search(r'flight with ([^.]+)\.',body); airline=airline.group(1) if airline else "?"
        stops=re.search(r'^(Nonstop|\d+ stops?) flight',body)
        dep=re.search(r'Leaves .*? at (\d+:\d+ [AP]M) on',body)
        arr=re.search(r'arrives at (.*?) at (\d+:\d+ [AP]M) on \w+, (\w+ \d+)',body)
        dur=mins(re.search(r'Total duration ([^.]*)\.',body).group(1))
        lay=re.findall(r'(\d+ hr(?: \d+ min)?|\d+ min) layover (?:at|in) ([^.]+?)(?: in [^.]+)?\.',tail)
        key=(airline,dep.group(1) if dep else "",dur)
        if key in best_by_key and best_by_key[key]["price"]<=price: continue
        best_by_key[key]=dict(price=price,airline=airline,dep=key[1],
                              arrives=(arr.group(2)+" "+arr.group(3)) if arr else "",
                              to_japan_min=dur,stops=stops.group(1) if stops else "",
                              layovers=[f"{a} {b}" for a,b in lay])
    # Google's "Price history for this search": the lowest price (any airline) for each of the last ~61 days,
    # plus its "typical" price range. Timestamps are local midnight in ms; +3h then UTC date gives the day.
    hist=[]; typical=None
    hm_=re.search(r'\[null,(\d+)\],\[null,(\d+)\],\[null,(-?\d+)\],\[null,(\d+)\],\[null,(\d+)\],\d+,null,null,null,\[\[(\[\d{13},\d+\](?:,\[\d{13},\d+\])*)\]',page)
    if hm_:
        typical=[int(hm_.group(4)),int(hm_.group(5))]
        hist=[[datetime.datetime.fromtimestamp(int(a)/1000+3*3600,datetime.timezone.utc).date().isoformat(),int(b)]
              for a,b in re.findall(r'\[(\d{13}),(\d+)\]',hm_.group(6))]
    offers=list(best_by_key.values())
    if offers:
        avg=round(sum(x["to_japan_min"] for x in offers)/len(offers))
        best=min(offers,key=lambda x:(x["price"],x["to_japan_min"]))
        alt=sorted([x for x in offers if x is not best and x["price"]<=best["price"]+80
                    and x["to_japan_min"]<=best["to_japan_min"]-180],key=lambda x:x["to_japan_min"])[:2]
    else:
        avg=None; best=None; alt=[]
    out.append(dict(trip=k,origin=o,out=d,ret=r,alert_eur=alert,ok=bool(offers),pages_fetched=len(pages),
                    n_offers=len(offers),offers=sorted(offers,key=lambda x:x["price"]),avg_to_japan_min=avg,cheapest=best,faster_alt=alt,
                    under_alert=bool(best and best["price"]<alert),link=url,
                    price_history=hist,typical_range=typical))
print(json.dumps(out,indent=1,ensure_ascii=False))

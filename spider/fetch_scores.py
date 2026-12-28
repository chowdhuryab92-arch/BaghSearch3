#!/usr/bin/env python3
"""লাইভ স্কোর: CricAPI (cricketdata.org) থেকে চলমান ম্যাচ এনে scores.json বানায় (শুধু Python stdlib)।
ব্যবহার:  CRICAPI_KEY=তোমার_কী python3 fetch_scores.py      → scores.json তৈরি, তারপর index.html-এর পাশে আপলোড
cron (প্রতি ২০ মিনিটে):  */20 * * * * cd /path/BaghSearch && CRICAPI_KEY=xxxx python3 fetch_scores.py
API কী ব্রাউজারের কোডে বসে না — শুধু এই স্ক্রিপ্ট চালানোর জায়গায় থাকে, তাই কী চুরি হয় না, কোটাও ইউজার-সংখ্যার ওপর নির্ভর করে না।
Writes scores.json for the home-screen score cards. API errors never overwrite the last good file."""
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
KEY = os.environ.get("CRICAPI_KEY") or (sys.argv[1] if len(sys.argv) > 1 else "")
URL = "https://api.cricapi.com/v1/currentMatches?offset=0&apikey="
HOME = "bangladesh"          # এই দলের ম্যাচ সবার আগে দেখাবে
WINDOW, MAXN = timedelta(hours=36), 12

def when(s):
    try: return datetime.fromisoformat(s.replace("Z", "")).replace(tzinfo=timezone.utc)
    except Exception: return None

def shape(m):
    teams = m.get("teams") or []
    info = {t.get("name"): t for t in (m.get("teamInfo") or [])}
    live = bool(m.get("matchStarted")) and not m.get("matchEnded")
    sc = m.get("score") or []
    per = {t: [] for t in teams}
    for k, x in enumerate(sc):
        for t in teams:
            if str(x.get("inning", "")).startswith(t):
                txt = f'{x.get("r", 0)}/{x.get("w", 0)}'
                if live and k == len(sc) - 1: txt += f' ({x.get("o")})'
                per[t].append(txt)
    return {"id": m.get("id"), "n": m.get("name", ""), "ty": m.get("matchType", ""), "st": m.get("status", ""),
            "lv": live, "en": bool(m.get("matchEnded")), "up": not m.get("matchStarted"), "dt": m.get("dateTimeGMT", ""),
            "tm": [{"n": t, "s": (info.get(t) or {}).get("shortname", t[:3].upper()), "img": (info.get(t) or {}).get("img", ""),
                    "sc": " & ".join(per[t])} for t in teams]}

def pick(matches, now=None):
    now = now or datetime.now(timezone.utc); out = []
    for m in map(shape, matches):
        d = when(m["dt"])
        if not m["lv"] and (not d or abs(now - d) > WINDOW): continue   # শেষ/শুরুর ৩৬ ঘণ্টার বাইরের ম্যাচ বাদ
        bd = any(HOME in (t["n"] or "").lower() for t in m["tm"])
        out.append((not (m["lv"] and bd), not m["lv"], not bd, -(d.timestamp() if d else 0), m))
    return [x[-1] for x in sorted(out, key=lambda r: r[:4])][:MAXN]

def main():
    if not KEY: sys.exit("CRICAPI_KEY নেই — cricketdata.org থেকে ফ্রি কী নিয়ে CRICAPI_KEY=... দিয়ে চালাও")
    try:
        j = json.load(urllib.request.urlopen(urllib.request.Request(URL + urllib.parse.quote(KEY), headers={"User-Agent": "BaghBot/1.0"}), timeout=20))
    except Exception as ex: sys.exit(f"[ERR] {ex} — আগের scores.json অপরিবর্তিত")
    if j.get("status") != "success": sys.exit(f"[ERR] API: {j.get('reason') or j.get('status')} — আগের scores.json অপরিবর্তিত")
    res = pick(j.get("data") or [])
    with open("scores.json", "w", encoding="utf-8") as f: json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    print("scores.json:", len(res), "matches;", "hits:", (j.get("info") or {}).get("hitsToday"), "/", (j.get("info") or {}).get("hitsLimit"))

if __name__ == "__main__": main()

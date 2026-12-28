"""📚 wikis — যেকোনো ভাষার উইকিপিডিয়ায় সার্চ (৩০০+ ভাষা) এবং ফলাফল বাঘের SQLite ইনডেক্সে জমা (অটো-ইনডেক্স)।
ভাষা-কোড সরাসরি হোস্টনামে বসে, তাই কঠোর যাচাই (শুধু a-z ও হাইফেন) — অন্য হোস্টে যাওয়া সম্ভব নয়।"""
import json, re, threading, time, urllib.parse
import store, websrc

_L = re.compile(r"^[a-z]{2,3}(-[a-z]{1,8}){0,2}$")
_lk = threading.Lock(); _hits = []

def allow(limit=40, per=60):
    now = time.time()
    with _lk:
        _hits[:] = [t for t in _hits if now - t < per]
        if len(_hits) >= limit:
            return False
        _hits.append(now); return True

def parse(lang, j):
    rows = []
    for x in ((j or {}).get("query") or {}).get("search", []):
        t = x.get("title") or ""
        rows.append(("https://%s.wikipedia.org/wiki/%s" % (lang, urllib.parse.quote(t.replace(" ", "_"))), t,
                     re.sub(r"<[^>]+>", "", x.get("snippet") or "")))
    return websrc._items(rows)

def search(lang, q, limit=20):
    lang = (lang or "").strip().lower()
    if not _L.match(lang):
        raise ValueError("bad lang")
    q = " ".join((q or "").split())[:200]
    if not q:
        return {"results": [], "new": 0}
    u = "https://%s.wikipedia.org/w/api.php?" % lang + urllib.parse.urlencode(
        {"action": "query", "format": "json", "list": "search", "srsearch": q, "srlimit": limit})
    items = parse(lang, json.loads(websrc._get(u)))
    new = sum(1 for r in items if store.add_page(r["url"], r["title"], r["snippet"], src="wiki:" + lang, min_len=10))
    websrc._seed([r["url"] for r in items])
    return {"results": items, "new": new}

#!/usr/bin/env python3
"""BaghBot সংবাদ ক্রলার: bagh_sites.py-এর news সাইটগুলোর RSS ফিড খুঁজে পড়ে news.json বানায় (শুধু Python stdlib)।
ব্যবহার:  python3 crawl_news.py            → news.json তৈরি, তারপর ফাইলটি index.html-এর পাশে আপলোড করো
          python3 crawl_news.py URL ...    → শুধু দেওয়া সাইট ক্রল (টেস্টের জন্য)
প্রতি ঘণ্টায় চালাতে cron: 0 * * * * cd /path/BaghSearch && python3 crawl_news.py
Reads the RSS/Atom feeds each news site advertises on its homepage and writes news.json for the search app."""
import json, re, sys, time, urllib.request, xml.etree.ElementTree as ET
from html import unescape
from urllib.parse import urljoin
from email.utils import parsedate_to_datetime
UA = {"User-Agent": "BaghBot/1.0 (+https://bagh-search.edgeone.dev)"}
PER_SITE, TOTAL, DELAY = 25, 600, 3
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15).read()
def clean(s): return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
def feeds(site):
    h = get(site).decode("utf-8", "ignore"); out = []
    for tag in re.findall(r"<link[^>]+>", h, re.I):
        if re.search(r"application/(rss|atom)\+xml", tag, re.I):
            m = re.search(r'href=["\']([^"\']+)', tag)
            if m: out.append(urljoin(site, unescape(m.group(1))))
    return out
def date(s):  # সব সময় UTC (YYYY-MM-DDTHH:MM:SS), ব্রাউজারে "X ঘণ্টা আগে" দেখানোর জন্য
    from datetime import datetime, timezone
    try: d = parsedate_to_datetime(s)
    except Exception:
        try: d = datetime.fromisoformat((s or "").strip().replace("Z", "+00:00"))
        except Exception: return ""
    if d.tzinfo: d = d.astimezone(timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S")
def image(e, raw):
    for c in e.iter():
        n = c.tag.split("}")[-1]; u = c.get("url") or ""
        if n in ("thumbnail", "content", "enclosure") and u.startswith("http") and (n == "thumbnail" or c.get("type", "").startswith("image") or re.search(r"\.(jpe?g|png|webp)", u, re.I)): return u
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', raw or "", re.I)
    return m.group(1) if m and m.group(1).startswith("http") else ""
def items(xml, src):
    root = ET.fromstring(xml); res = []
    for e in root.iter():
        n = e.tag.split("}")[-1]
        if n not in ("item", "entry"): continue
        g = lambda k: next((c for c in e if c.tag.split("}")[-1] == k), None)
        t, l = g("title"), g("link")
        u = (l.get("href") or l.text or "").strip() if l is not None else ""
        pick = lambda *ks: next((x for x in (g(k) for k in ks) if x is not None), None)
        d, p = pick("description", "summary", "content"), pick("pubDate", "published", "updated")
        if t is not None and u.startswith("http"):
            raw = " ".join((x.text or "") for x in (g("description"), g("encoded"), g("content"), g("summary")) if x is not None)
            res.append({"u": u, "t": clean(t.text), "s": clean(d.text if d is not None else "")[:300], "src": src, "d": date(p.text if p is not None else ""), "i": image(e, raw)})
    return res[:PER_SITE]
def main():
    sites = sys.argv[1:] or BANGLA_SITES_NEWS()
    out = []
    for site in sites:
        try:
            fl = feeds(site)
            if not fl: print("[NOFEED]", site); continue
            got = items(get(fl[0]), re.sub(r"^https?://(www\.)?", "", site).split("/")[0])
            print("[OK]", site, len(got)); out += got
        except Exception as ex: print("[ERR]", site, ex)
        time.sleep(DELAY if len(sites) > 1 else 0)
    seen = set(); res = []
    for r in sorted(out, key=lambda r: r["d"], reverse=True):
        if r["u"] not in seen: seen.add(r["u"]); res.append(r)
    with open("news.json", "w", encoding="utf-8") as f: json.dump(res[:TOTAL], f, ensure_ascii=False, separators=(",", ":"))
    print("news.json:", len(res[:TOTAL]), "items")
def BANGLA_SITES_NEWS():
    sys.path.insert(0, "."); from bagh_sites import BANGLA_SITES; return BANGLA_SITES["news"]
if __name__ == "__main__": main()

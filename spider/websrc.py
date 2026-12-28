"""আবিষ্কৃত লিংক BaghSpider-এর সিড তালিকায় জমা। কোনো বাইরের সার্চ ইঞ্জিন ব্যবহার হয় না।"""
import html as _html, os, re, urllib.request
UA = "BaghBot/3.0 (+https://bagh-search.edgeone.dev)"
def _get(url, headers=None, timeout=10):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})}), timeout=timeout)
    return r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
def _items(rows):
    seen, out = set(), []
    for u, t, s in rows:
        if re.match(r"(?i)^https?://", u or "") and u not in seen:
            seen.add(u)
            out.append({"url": u, "title": " ".join(_html.unescape(t or "").split())[:300] or u, "snippet": " ".join(_html.unescape(s or "").split())[:400]})
    return out
def order(): return []
def fetch(q, force=False): return {"results": [], "provider": "", "cached": False, "new": 0}
def _seed(urls, cap=50000):
    if os.environ.get("BAGH_AUTOSEED", "1") == "0": return
    f = os.environ.get("BAGH_SEEDS_AUTO") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "seeds_auto.txt")
    try:
        old = set(open(f, encoding="utf-8").read().split()) if os.path.exists(f) else set()
        new = [u for u in dict.fromkeys(urls) if u not in old and len(u) < 500 and re.match(r"(?i)^https?://[^/\\s]+", u or "")]
        if new and len(old) < cap:
            with open(f, "a", encoding="utf-8") as o: o.write("\n".join(new) + "\n")
    except OSError: pass

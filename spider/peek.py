"""🐯 peek — ইউজার যে সাইট/লিংক সার্চ করে, বাঘ সেটা সত্যিই খুলে দেখে (শিরোনাম, সারাংশ, ভেতরের লিংক) এবং ইনডেক্সে রাখে।
শুধু পাবলিক http/https; লোকাল/প্রাইভেট ঠিকানায় যায় না। পাতা ছাড়া অন্য কিছু (ছবি/ZIP) আনে না।"""
import ipaddress, os, socket, threading, time, urllib.error, urllib.request
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse

UA = "BaghBot/2.0 (+https://bagh-search.edgeone.dev)"
MAXB = 1_500_000
_lock = threading.Lock()
_hits = []

def safe_url(u):
    """http/https + হোস্টের সব ঠিকানা পাবলিক হলে True (লোকালহোস্ট, 10.x, 169.254.x.x, ::1 সব বন্ধ)।"""
    try:
        p = urlparse(u)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password: return False
        port = p.port or (443 if p.scheme == "https" else 80)
        if port not in (80, 443, 8080, 8443): return False
        return all(ipaddress.ip_address(ai[4][0]).is_global for ai in socket.getaddrinfo(p.hostname, port, proto=socket.IPPROTO_TCP))
    except Exception:
        return False

class _Redir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        if not safe_url(newurl): raise urllib.error.URLError("unsafe redirect")      # রিডাইরেক্টে ভেতরের নেটওয়ার্কে ঢোকা যাবে না
        return super().redirect_request(req, fp, code, msg, hdrs, newurl)
_OP = urllib.request.build_opener(_Redir)

def fetch(u, timeout=10):
    if not safe_url(u): raise ValueError("unsafe url")
    r = _OP.open(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.5", "Accept-Language": "bn,en;q=0.6"}), timeout=timeout)
    if "html" not in r.headers.get("Content-Type", "") and "text" not in r.headers.get("Content-Type", ""): raise ValueError("not a page")
    return r.geturl(), r.read(MAXB).decode(r.headers.get_content_charset() or "utf-8", "replace")

class _P(HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=True); s.title = s.desc = ""; s.txt = []; s.links = []; s._skip = 0; s._t = False; s._a = None; s._at = []
    def handle_starttag(s, tag, a):
        a = dict(a)
        if tag in ("script", "style", "noscript", "svg"): s._skip += 1
        elif tag == "title": s._t = True
        elif tag == "meta" and (a.get("name") or a.get("property") or "").lower() in ("description", "og:description") and not s.desc: s.desc = (a.get("content") or "").strip()
        elif tag == "a" and a.get("href"): s._a = a["href"]; s._at = []
    def handle_endtag(s, tag):
        if tag in ("script", "style", "noscript", "svg"): s._skip = max(0, s._skip - 1)
        elif tag == "title": s._t = False
        elif tag == "a" and s._a is not None: s.links.append((s._a, " ".join("".join(s._at).split()))); s._a = None
    def handle_data(s, d):
        if s._t: s.title += d
        if s._skip: return
        s.txt.append(d)
        if s._a is not None: s._at.append(d)

def parse(final, html, nlinks=40):
    p = _P(); p.feed(html)
    text = " ".join(" ".join(p.txt).split()); host = urlparse(final).hostname
    seen = {urldefrag(final)[0].rstrip("/")}; links = []
    for h, t in p.links:
        if h.lower().startswith(("javascript:", "mailto:", "tel:", "data:")): continue
        u = urldefrag(urljoin(final, h))[0]; q = urlparse(u)
        if q.scheme not in ("http", "https") or q.hostname != host or u.rstrip("/") in seen: continue     # শুধু ওই সাইটের নিজের লিংক
        seen.add(u.rstrip("/")); links.append({"u": u, "t": t[:120] or u})
        if len(links) >= nlinks: break
    return {"url": final, "title": " ".join(p.title.split())[:200] or host, "snippet": (p.desc or text)[:300], "links": links, "text": text[:8000]}

def peek(url): return parse(*fetch(url))

def save(page, db):
    """নতুন পেজ হলে bagh_index.db-তে যোগ করে (ট্যাব/নিউলাইন বাদ)। নতুন যোগ হলে True।"""
    cl = lambda s: " ".join(str(s).replace("\t", " ").split())
    if len(cl(page["text"])) < 50: return False
    with _lock:
        if os.path.exists(db):
            with open(db, encoding="utf-8") as f:
                if any(l.split("\t", 1)[0] == page["url"] for l in f): return False
        nl = True
        if os.path.exists(db) and os.path.getsize(db):
            with open(db, "rb") as f: f.seek(-1, 2); nl = f.read(1) == b"\n"
        with open(db, "a", encoding="utf-8") as f: f.write(("" if nl else "\n") + f"{page['url']}\t{cl(page['title'])}\t{cl(page['text'])}\n")
    return True

def allow(limit=30, per=60):
    """সার্ভারকে ওপেন-প্রক্সি বানানো ঠেকাতে: মিনিটে সর্বোচ্চ ৩০টা peek।"""
    now = time.time()
    with _lock:
        _hits[:] = [t for t in _hits if now - t < per]
        if len(_hits) >= limit: return False
        _hits.append(now); return True

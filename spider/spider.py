#!/usr/bin/env python3
"""BaghSpider v4 — রিট্রাই, পুনরায় ক্রল, PageRank, RSS, প্রায়-ডুপ্লিকেট/স্প্যাম ফিল্টার, PDF, JavaScript সাইট।
  python3 spider.py --pages 5000 --export
ঐচ্ছিক: pdftotext (PDF) · playwright + js_sites.txt (JS সাইট) · blocklist.txt"""
import argparse, concurrent.futures as cf, gzip, hashlib, ipaddress, os, re, shutil, socket, sqlite3, subprocess, time
import urllib.error, urllib.request
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit, quote, unquote
import store

UA = "BaghBot/4.0 (+https://bagh-search.edgeone.dev)"
BASE = os.path.dirname(os.path.abspath(__file__))
HOUR, DAY = 3600, 86400
SKIP = re.compile(r"\.(jpe?g|png|gif|webp|svg|ico|zip|rar|gz|mp[34]|css|js|woff2?|apk|docx?|xlsx?)$", re.I)
SPAM = re.compile(r"(?<![a-z])(casino|porn|xxx|escorts?|1xbet|jackpot)(?![a-z])", re.I)
NOGO = ("facebook.com", "fb.com", "instagram.com", "x.com", "twitter.com")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None
OPEN = urllib.request.build_opener(NoRedirect)

def lines(name):
    p = os.path.join(BASE, name)
    return [l.strip().lower() for l in open(p, encoding="utf-8") if l.strip() and l[0] != "#"] if os.path.exists(p) else []

def norm(u):
    try:
        p = urlsplit(u.strip())
        if p.scheme not in ("http", "https") or not p.hostname or p.username or len(u) > 400: return None
        return urlunsplit((p.scheme, p.netloc.lower(), quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~"),
                           quote(p.query, safe="=&%+-._~"), ""))
    except ValueError: return None

def public(host):
    if os.environ.get("BAGH_ALLOW_LOCAL") == "1": return True
    return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(host, None))

def get(url, etag=None, lm=None):
    """(status, headers, bytes, redirect)"""
    if not public(urlsplit(url).hostname): return 403, {}, b"", None
    h = {"User-Agent": UA}
    if etag: h["If-None-Match"] = etag
    if lm: h["If-Modified-Since"] = lm
    try:
        with OPEN.open(urllib.request.Request(url, headers=h), timeout=12) as r:
            return r.status, r.headers, r.read(5_000_000), None
    except urllib.error.HTTPError as e:
        loc = e.headers.get("location") if 300 <= e.code < 400 else None
        return e.code, e.headers, b"", urljoin(url, loc) if loc else None

class Robots:                                            # RFC 9309
    def __init__(self, text):
        groups, agents, body, self.sitemaps = {}, [], False, []
        self.temp = False
        for line in text.splitlines():
            k, _, v = line.split("#")[0].partition(":"); k, v = k.strip().lower(), v.strip()
            if k == "sitemap": self.sitemaps.append(v)
            elif k == "user-agent":
                if body: agents, body = [], False
                agents.append(v.lower())
            elif k in ("allow", "disallow", "crawl-delay"):
                body = True
                for a in agents: groups.setdefault(a, []).append((k, v))
        rules = groups.get("baghbot", groups.get("*", []))
        self.delay = 3.0
        for k, v in rules:
            if k == "crawl-delay" and v.replace(".", "", 1).isdigit(): self.delay = max(3.0, min(float(v), 60))
        self.rules = [(len(v), k == "allow", re.compile(re.escape(v).replace(r"\*", ".*").replace(r"\$", "$")))
                      for k, v in rules if k != "crawl-delay" and v]
    def ok(self, url):
        p = urlsplit(url); path = p.path + ("?" + p.query if p.query else "")
        hit = [(n, a) for n, a, rx in self.rules if rx.match(path)]
        return max(hit)[1] if hit else True

def retry_after(v):                                     # সেকেন্ড বা HTTP তারিখ
    try: s = int(v) if v and v.strip().isdigit() else parsedate_to_datetime(v).timestamp() - time.time()
    except Exception: s = 300
    return int(max(30, min(s, DAY)))

def robots(origin):
    url = origin + "/robots.txt"
    for _ in range(4):
        st, _, body, loc = get(url)
        if loc: url = loc; continue
        if st == 429: raise OSError("robots.txt: 429")
        if st == 200: return Robots(body.decode("utf-8", "replace"))
        if st in (401, 403) or st >= 500: break
        return Robots("")
    r = Robots("User-agent: *\nDisallow: /"); r.temp = True      # সাময়িক সমস্যা: পেজ মোছা হবে না
    return r

VOID = set("area base br col embed hr img input link meta source track wbr".split())
HIDE = re.compile(r"display:none|visibility:hidden|font-size:0(?![.\d])")

class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.title, self.text, self.links, self.feeds, self.tag, self.meta = "", [], [], [], "", ""
        self.stack, self.row, self.cell, self.facts = [], [], None, []
    def handle_starttag(self, t, a):
        a = dict(a); self.tag = t
        if t == "a" and a.get("href") and "nofollow" not in (a.get("rel") or ""): self.links.append(a["href"])
        elif t == "link" and a.get("href") and re.search(r"(rss|atom)\+xml", a.get("type") or ""): self.feeds.append(a["href"])
        elif t == "meta" and (a.get("name") or "").lower() in ("robots", "baghbot"): self.meta += " " + (a.get("content") or "").lower()
        if t in VOID: return
        if t in ("p", "li", "tr", "td", "th") and self.stack and self.stack[-1][0] == t: self.stack.pop()
        hide = (t in ("script", "style", "noscript", "template") or "hidden" in a or a.get("aria-hidden") == "true"
                or bool(HIDE.search((a.get("style") or "").replace(" ", "").lower())))     # লুকানো লেখা (প্রম্পট-ইনজেকশন) বাদ
        self.stack.append((t, hide or self.hidden()))
        if t == "tr": self.row = []
        elif t in ("td", "th"): self.cell = []
    def hidden(self): return bool(self.stack) and self.stack[-1][1]
    def handle_endtag(self, t):
        if t in ("td", "th") and self.cell is not None: self.row.append(" ".join(self.cell)); self.cell = None
        elif t == "tr":                                     # দুই ঘরের সারি → "রাজধানী: ঢাকা"
            if len(self.row) == 2 and 0 < len(self.row[0]) <= 40 and 0 < len(self.row[1]) <= 120:
                self.facts.append(f"{self.row[0].rstrip(' :ঃ')}: {self.row[1]}")
            self.row = []
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == t: del self.stack[i:]; break
        self.tag = ""
    def handle_data(self, d):
        if self.hidden(): return
        if self.tag == "title": self.title += d
        elif d.strip():
            self.text.append(d.strip())
            if self.cell is not None: self.cell.append(d.strip())

def render(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page(user_agent=UA)
            def utf8(route):                              # charset না থাকলে বাংলা ভেঙে যেত
                r = route.fetch(); h = dict(r.headers); ct = h.get("content-type", "")
                if "html" in ct and "charset" not in ct and b"charset=" not in r.body()[:2000]:
                    h["content-type"] = ct + "; charset=utf-8"
                route.fulfill(response=r, headers=h)
            pg.route(url, utf8); pg.goto(url, timeout=20000, wait_until="networkidle"); return pg.content()
        finally: b.close()

def parse(url, ct, body, js, out):
    if body[:2] == b"\x1f\x8b": body = gzip.decompress(body)
    if body[:5] == b"%PDF-":
        if shutil.which("pdftotext"):
            t = subprocess.run(["pdftotext", "-", "-"], input=body, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
            out["doc"] = (unquote(url.rsplit("/", 1)[-1]), " ".join(t.split())[:20000])
        return
    m = re.search(r"charset=([\w-]+)", ct)
    s = body.decode(m.group(1) if m else "utf-8", "replace")
    if re.search(r"<(urlset|sitemapindex|rss|feed|rdf:RDF)\b", s[:600]):     # সাইটম্যাপ / RSS / Atom
        found = re.findall(r"<(?:loc|link)>\s*(?:<!\[CDATA\[)?([^<\s\]]+)", s) + re.findall(r'<link[^>]+href="([^"]+)"', s)
        out["hubs" if "<sitemapindex" in s[:600] else "links"] += [urljoin(url, x.replace("&amp;", "&")) for x in found[:500]]
        return
    if "html" not in ct: return
    if js: s = render(url)
    p = Page(); p.feed(s)
    out["hubs"] += [urljoin(url, h) for h in p.feeds[:3]]
    meta = set(re.split(r"[,\s]+", p.meta))
    if not meta & {"nofollow", "none"}: out["links"] += [urljoin(url, h) for h in p.links[:300]]
    if meta & {"noindex", "none"}: out["noindex"] = True
    else: out["doc"] = (" ".join(p.title.split()), " ".join(" ".join([" · ".join(p.facts[:8])] + p.text).split())[:20000])

def work(url, rb, etag, lm, js):
    out = dict(rb=rb, kind="fail", doc=None, links=[], hubs=[], etag=etag, lm=lm)
    try:
        p = urlsplit(url)
        if rb is None:
            origin = f"{p.scheme}://{p.netloc}"
            out["rb"] = rb = robots(origin); time.sleep(1)
            out["hubs"] += rb.sitemaps[:3] or [origin + "/sitemap.xml"]
        if not rb.ok(url): out["kind"] = "skip" if rb.temp else "drop"; return out
        t0 = time.time(); st, hd, body, loc = get(url, etag, lm); out["took"] = time.time() - t0
        if st in (429, 503): out.update(kind="busy", wait=retry_after(hd.get("retry-after")))
        elif st == 304: out["kind"] = "same"
        elif loc: out["kind"] = "drop" if st in (301, 308) else "skip"; out["links"].append(loc)
        elif st in (404, 410): out["kind"] = "gone"
        elif st in (401, 403): out["kind"] = "skip"
        elif st == 200:
            parse(url, hd.get("content-type") or "", body, js, out)
            out.update(kind="ok", etag=hd.get("etag"), lm=hd.get("last-modified"))
        if st in (200, 304):
            tags = ",".join(hd.get_all("x-robots-tag") or []).lower().replace("baghbot:", "").split(",")
            if out.get("noindex") or {"noindex", "none"} & {t.strip() for t in tags}: out["kind"] = "drop"
    except Exception as e:
        print("⚠️", url, type(e).__name__, flush=True)
    return out

def open_db():
    db = sqlite3.connect(os.environ.get("BAGH_SPIDER_DB", os.path.join(BASE, "spider.sqlite")))
    db.executescript("""CREATE TABLE IF NOT EXISTS q(url TEXT PRIMARY KEY, host TEXT, depth INT, done INT DEFAULT 0, pop INT DEFAULT 1);
        CREATE TABLE IF NOT EXISTS links(src TEXT, dst TEXT, PRIMARY KEY(src,dst));
        CREATE TABLE IF NOT EXISTS dups(url TEXT PRIMARY KEY, original TEXT);
        CREATE TABLE IF NOT EXISTS sim(url TEXT PRIMARY KEY, h TEXT, b0 INT, b1 INT, b2 INT, b3 INT);
        CREATE INDEX IF NOT EXISTS s0 ON sim(b0); CREATE INDEX IF NOT EXISTS s1 ON sim(b1);
        CREATE INDEX IF NOT EXISTS s2 ON sim(b2); CREATE INDEX IF NOT EXISTS s3 ON sim(b3);""")
    have = {r[1] for r in db.execute("PRAGMA table_info(q)")}
    for c in ("tries INT DEFAULT 0", "due INT DEFAULT 0", "ivl INT DEFAULT 0", "hub INT DEFAULT 0",
              "dead INT DEFAULT 0", "etag TEXT", "lm TEXT", "sha TEXT"):
        if c.split()[0] not in have:
            db.execute("ALTER TABLE q ADD COLUMN " + c)
            if c.startswith("due"): db.execute("UPDATE q SET due=? WHERE done=1", (int(time.time()) + DAY,))
    db.execute("CREATE INDEX IF NOT EXISTS qd ON q(due,host)")
    return db

def near_dup(db, url, text, sha):
    """যে পেজের কপি তার url, নইলে None।"""
    same = db.execute("SELECT url FROM q WHERE sha=? AND url!=?", (sha, url)).fetchone()
    if same: return same[0]
    words = text.split()
    if len(words) < 50: return None
    v = [0] * 64
    for w in words:
        h = int.from_bytes(hashlib.md5(w.encode()).digest()[:8], "big")
        for i in range(64): v[i] += 1 if h >> i & 1 else -1
    h = sum(1 << i for i in range(64) if v[i] > 0)
    b = [(h >> s) & 0xffff for s in (0, 16, 32, 48)]
    for o, src in db.execute("SELECT h,url FROM sim WHERE (b0=? OR b1=? OR b2=? OR b3=?) AND url!=?", (*b, url)):
        if bin(int(o, 16) ^ h).count("1") <= 3: return src
    db.execute("INSERT OR REPLACE INTO sim VALUES (?,?,?,?,?,?)", (url, format(h, "x"), *b))
    return None

def save(url, title, text):
    if store.add_page(url, title, text, src="spider"): return 1
    c = store.conn(); c.execute("UPDATE pages SET title=?, text=? WHERE url=?", (title, text, url)); c.commit()
    return 0

def main():
    ap = argparse.ArgumentParser()
    for n, d in (("pages", 2000), ("workers", 32), ("per-host", 500), ("depth", 6), ("minutes", 0)):
        ap.add_argument("--" + n, type=int, default=d)
    ap.add_argument("--export", action="store_true"); ap.add_argument("--seeds", nargs="*")
    A = ap.parse_args()
    db = open_db()
    count = dict(db.execute("SELECT host,COUNT(*) FROM q WHERE due=0 GROUP BY host"))
    def add(u, depth, hub=0):
        u = norm(u)
        if not u or depth > A.depth: return None
        p = urlsplit(u)
        if any(p.hostname == d or p.hostname.endswith("." + d) for d in NOGO): return None
        if SKIP.search(p.path) and not p.path.endswith(".xml.gz"): return None
        if db.execute("SELECT 1 FROM q WHERE url=?", (u,)).fetchone():
            if hub: db.execute("UPDATE q SET hub=1 WHERE url=?", (u,))
            return u
        if count.get(p.netloc, 0) >= A.per_host: return None
        count[p.netloc] = count.get(p.netloc, 0) + 1
        db.execute("INSERT INTO q(url,host,depth,hub) VALUES (?,?,?,?)", (u, p.netloc, depth, hub))
        return u
    base = lambda h: h.removeprefix("www.")
    hand = A.seeds or [l.strip() for l in open(os.path.join(BASE, "seeds.txt"), encoding="utf-8") if l.startswith("http")]
    auto = [] if A.seeds else [u for u in lines("seeds_auto.txt") if u.startswith("http")]
    trusted = {base(urlsplit(s).netloc.lower()) for s in hand}
    for s in hand + auto:
        u = add(s, 0)
        if u: db.execute("UPDATE q SET due=0 WHERE url=?", (u,))
    db.execute("UPDATE q SET due=0 WHERE hub=1")
    block, jsites = lines("blocklist.txt"), set(lines("js_sites.txt"))
    rbs, ready, busy, running = {}, {}, set(), {}
    fetched = added = 0; start = time.time()
    with cf.ThreadPoolExecutor(A.workers) as ex:
        while True:
            late = A.minutes and time.time() - start > A.minutes * 60
            if not late and fetched + len(running) < A.pages and len(running) < A.workers:
                for url, host, depth, etag, lm, _ in db.execute(
                        "SELECT url,host,depth,etag,lm,MAX((due=0)*1000000+pop) FROM q WHERE due<=? GROUP BY host", (int(time.time()),)).fetchall():
                    if len(running) >= A.workers or fetched + len(running) >= A.pages: break
                    if host in busy or ready.get(host, 0) > time.time(): continue
                    busy.add(host)
                    running[ex.submit(work, url, rbs.get(host), etag, lm, urlsplit(url).hostname in jsites)] = (url, host, depth)
            if not running:
                soon = db.execute("SELECT DISTINCT host FROM q WHERE due<=?", (time.time() + 60,)).fetchall()
                if late or fetched >= A.pages or all(ready.get(h, 0) > time.time() + 60 for h, in soon): break
                time.sleep(0.5); continue
            done, _ = cf.wait(running, timeout=0.5, return_when=cf.FIRST_COMPLETED)
            for f in done:
                url, host, depth = running.pop(f); r = f.result()
                busy.discard(host); fetched += 1
                if r["rb"]: rbs[host] = r["rb"]
                # ধীর সার্ভারে বেশি বিরতি
                ready[host] = time.time() + max(r["rb"].delay if r["rb"] else 3, min(2 * r.get("took", 0), 30))
                tries, ivl, old, hub = db.execute("SELECT tries,ivl,sha,hub FROM q WHERE url=?", (url,)).fetchone()
                now, sha, dead, kind = int(time.time()), old, 0, r["kind"]
                if kind == "busy":                              # সার্ভার "ধীরে" বলেছে: পুরো হোস্ট অপেক্ষা
                    due = now + r["wait"]; ready[host] = time.time() + r["wait"]
                    db.execute("UPDATE q SET due=MAX(due,?) WHERE host=? AND due<=?", (due, host, now))
                elif kind == "fail":                              # ৩ বার পর্যন্ত আবার চেষ্টা
                    tries += 1
                    due = now + (20 * tries if tries < 3 else DAY); tries %= 3
                elif kind == "gone":
                    due, dead = now + 30 * DAY, 1
                    store.remove(url)
                elif kind == "drop":                              # noindex / robots.txt / স্থায়ী রিডাইরেক্ট
                    due, dead, sha = now + (DAY if depth == 0 or hub else 7 * DAY), 1, None
                    r["etag"] = r["lm"] = None
                    store.remove(url)
                    for t in ("sim", "dups"): db.execute(f"DELETE FROM {t} WHERE url=?", (url,))
                elif kind == "skip": due = now + 7 * DAY
                else:                                           # বদলালে ঘন ঘন, না বদলালে দেরিতে
                    first, doc = (DAY if depth == 0 or hub else 7 * DAY), r["doc"]
                    if doc: sha = hashlib.sha1(doc[1].encode()).hexdigest()
                    if kind == "same" or (old and sha == old): ivl = min(30 * DAY, (ivl or first) * 2)
                    else:
                        ivl = max(6 * HOUR, ivl // 2) if old else first
                        if (doc and len(doc[1]) >= 50 and not SPAM.search(url + " " + doc[0])
                                and not any(w in (doc[0] + doc[1]).lower() for w in block)):
                            src = near_dup(db, url, doc[1], sha)
                            if src: db.execute("INSERT OR REPLACE INTO dups VALUES (?,?)", (url, src))
                            else:
                                db.execute("DELETE FROM dups WHERE url=?", (url,))
                                added += save(url, doc[0] or url, doc[1])
                    due, tries = now + ivl, 0
                db.execute("UPDATE q SET tries=?,ivl=?,due=?,dead=?,etag=?,lm=?,sha=? WHERE url=?",
                           (tries, ivl, due, dead, r["etag"], r["lm"], sha, url))
                for link, is_hub in [(x, 1) for x in r["hubs"]] + [(x, 0) for x in r["links"]]:
                    n = norm(link)
                    if not n or not (base(host) in trusted or base(urlsplit(n).netloc) == base(host)): continue
                    n = add(n, depth if is_hub else depth + 1, is_hub)
                    if n and not is_hub and db.execute("INSERT OR IGNORE INTO links VALUES (?,?)", (url, n)).rowcount:
                        db.execute("UPDATE q SET pop=pop+1 WHERE url=?", (n,))
            db.commit()
    db.commit()
    print(f"✅ আনা: {fetched} | নতুন পেজ: {added} | {time.time()-start:.0f} সেকেন্ড")
    if A.export:
        import apps; apps.run(); export(db)

def pagerank(db, rounds=20, d=0.85):
    nodes = {u for u, in db.execute("SELECT url FROM q WHERE sha IS NOT NULL")}
    out = {}
    for s, t in db.execute("SELECT src,dst FROM links"):
        if s in nodes and t in nodes and s != t: out.setdefault(s, []).append(t)
    r = dict.fromkeys(nodes, 1.0)
    for _ in range(rounds):
        nx = dict.fromkeys(nodes, 1 - d)
        for s, ts in out.items():
            for t in ts: nx[t] += d * r[s] / len(ts)
        r = nx
    return r

def export(db, limit=3000):
    """স্ট্যাটিক হোস্টিংয়ের bagh_index.db: অ্যাপ, সবচেয়ে নতুন, তারপর PageRank অনুযায়ী।"""
    store.import_text_db()
    rank = pagerank(db)
    dead = {u for u, in db.execute("SELECT url FROM q WHERE dead=1")}
    rows = [r for r in store.conn().execute("SELECT url,title,text,added FROM pages") if r["url"] not in dead]
    app = lambda r: r["url"].startswith("https://apps.apple.com/")
    keep = [r for r in rows if app(r)][:limit // 10]
    rows = [r for r in rows if not app(r)]
    limit -= len(keep)
    new = sorted(rows, key=lambda r: -r["added"])[:limit // 3]
    have = {r["url"] for r in new}
    best = sorted((r for r in rows if r["url"] not in have), key=lambda r: -rank.get(r["url"], 0))[:limit - len(new)]
    tmp = store.TXT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(f"{r['url']}\t{r['title']}\t{r['text'][:500]}\n" for r in keep + new + best)
    os.replace(tmp, store.TXT)
    print(f"📦 bagh_index.db: {len(keep) + len(new) + len(best)} পেজ")

if __name__ == "__main__":
    main()

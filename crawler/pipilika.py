#!/usr/bin/env python3
"""পিপীলিকা: বাঘ সার্চের ক্রলার। শুধু Python 3.9+, কোনো pip লাগে না।"""
import asyncio, gzip, hashlib, io, ipaddress, json, os, re, shutil, signal, socket, sqlite3, sys, threading, time, unicodedata
import urllib.error as E, urllib.request as U
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

os.chdir(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.abspath(os.environ.get('PIPI_DATA', '../../pipilika_data'))   # key ও ডেটাবেস সাইটের ফোল্ডারের বাইরে
os.makedirs(DATA, exist_ok=True)
if os.path.exists(DATA + '/.env'):
    for ln in open(DATA + '/.env', encoding='utf-8'):
        if '=' in ln and not ln.startswith('#'):
            k, v = ln.strip().split('=', 1); os.environ.setdefault(k, v)
env = os.environ.get
DB, DELAY, WORKERS = env('PIPI_DB', DATA + '/pipilika.sqlite'), float(env('DELAY', '2')), int(env('WORKERS', '8'))
SITE, DKEY = env('BOT_SITE', 'https://bagh-search.edgeone.dev').rstrip('/'), env('DEMAND_KEY', '')
UA = f"PipilikaBot/1.0 (+{SITE}; {env('BOT_CONTACT','ahaansultan141@gmail.com')})"
LOCAL = env('ALLOW_LOCAL') == '1'          # শুধু পরীক্ষার জন্য
SEARX, GKEY = env('SEARXNG_URL', '').rstrip('/'), env('GEMINI_API_KEY', '')
API_LIMIT, MAXQ = int(env('API_LIMIT', '50')), 50000
BAD = re.compile(r'/(log-?in|sign-?in|sign-?up|register|account|cart|checkout|wp-admin)\b|\.(jpe?g|png|gif|webp|pdf|zip|mp3|mp4|apk|css|js)(\?|$)', re.I)

db = sqlite3.connect(DB)
db.executescript("""PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY,url TEXT UNIQUE,title,body,hash,sim,lang,fetched REAL,seed INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS ih ON pages(hash);
CREATE TABLE IF NOT EXISTS queue(url TEXT PRIMARY KEY,host,kind,pri INT,due REAL,tries INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS done(url TEXT PRIMARY KEY,at REAL);
CREATE TABLE IF NOT EXISTS media(url TEXT PRIMARY KEY,kind,page,alt,thumb);
CREATE TABLE IF NOT EXISTS stats(day,k,n,PRIMARY KEY(day,k));
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(url UNINDEXED,title,body,tokenize="unicode61 remove_diacritics 0 categories 'L* M* N* Co'");""")

def one(sql, *a): return db.execute(sql, a).fetchone()
def bump(k):
    db.execute('INSERT INTO stats VALUES(?,?,1) ON CONFLICT(day,k) DO UPDATE SET n=n+1', (time.strftime('%F'), k))
def clean(t): return ' '.join(unicodedata.normalize('NFC', t).split())
def fold(t): return clean(t).replace('\u200c', '').replace('\u200d', '')
def redact(t):   # ইমেইল ও বাংলাদেশি মোবাইল নম্বর জমা হবে না
    t = re.sub(r'[\w.+-]+@[\w-]+\.[\w.-]+', '', t)
    return re.sub(r'(?<!\d)(\+?(88|৮৮)[- ]?)?[0০][1১][3-9৩-৯]\d{2}[- ]?\d{6}(?!\d)', '', t)
def bangla(t): return len(re.findall('[\u0980-\u09ff]', t)) > len(t) * .2

def norm(u):
    try:
        p = urlsplit(u.strip())
        if p.scheme.lower() not in ('http', 'https') or not p.hostname or p.username: return None
        host = p.hostname.encode('idna').decode()
        if ':' in host: host = f'[{host}]'
        if p.port and p.port != {'http': 80, 'https': 443}[p.scheme.lower()]: host += f':{p.port}'
        q = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not re.match(r'(utm_.*|fbclid|gclid)$', k, re.I)])
        return urlunsplit((p.scheme.lower(), host, quote(p.path, safe="/%:@!$&'()*+,;=-._~").rstrip('/'), q, ''))
    except ValueError: return None

# ---------- নেটওয়ার্ক ----------
def safe(u):   # ভেতরের/প্রাইভেট ঠিকানায় যাবে না
    if LOCAL: return True
    try: return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(urlsplit(u).hostname, None))
    except (OSError, ValueError): return False
class Redirect(U.HTTPRedirectHandler):
    def redirect_request(s, req, fp, code, msg, h, new):
        if not safe(new): raise E.URLError('private address')
        return super().redirect_request(req, fp, code, msg, h, new)
opener = U.build_opener(Redirect)

def get(url, data=None, headers=None, trusted=False):
    """(status, final_url, content_type, text, retry_after)"""
    try:
        if not trusted and not safe(url): return 403, url, '', '', 0
        req = U.Request(url, data, {'User-Agent': UA, 'Accept-Encoding': 'gzip', **(headers or {})})
        with opener.open(req, timeout=20) as r:
            raw = r.read(3_000_000)
            if raw[:2] == b'\x1f\x8b': raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(3_000_000)
            cs = r.headers.get_content_charset()
            if not cs:
                m = re.search(rb'charset=["\']?([\w-]+)', raw[:2000]); cs = m.group(1).decode() if m else 'utf-8'
            try: text = raw.decode(cs, 'replace')
            except LookupError: text = raw.decode('utf-8', 'replace')
            return r.status, r.geturl(), r.headers.get_content_type(), text, 0
    except E.HTTPError as e:
        ra = e.headers.get('Retry-After', '') if e.headers else ''
        return e.code, url, '', '', int(ra) if ra.isdigit() else 0
    except Exception: return 0, url, '', '', 0

robots, ready, delay, busy = {}, {}, {}, set()
async def allowed(url):   # None = robots.txt এখন পাওয়া যাচ্ছে না
    p = urlsplit(url); base = f'{p.scheme}://{p.netloc}'
    rp, at = robots.get(base, (None, 0))
    if time.time() - at > 3600:
        st, _, _, text, _ = await asyncio.to_thread(get, base + '/robots.txt')
        await asyncio.sleep(DELAY)
        if st == 0 or st == 429 or st >= 500: return None
        rp = RobotFileParser(); rp.parse(text.splitlines() if st == 200 else [])
        robots[base] = rp, time.time()
        delay[p.netloc] = max(DELAY, float(rp.crawl_delay('PipilikaBot') or 0))
        for s in (rp.site_maps() or [])[:3]: add(s, 'sitemap', 2)
    return rp

# ---------- পেজ পড়া (Web, Image, Video) ----------
class Page(HTMLParser):
    SKIP = ('script', 'style', 'noscript', 'svg', 'nav', 'footer')
    def __init__(s, base):
        super().__init__(); s.base = base; s.title = ''; s.text = []; s.links = []; s.media = []; s.skip = 0; s.intitle = False; s.meta = {}
    def abs(s, v):
        try: return norm(urljoin(s.base, v)) if v else None
        except ValueError: return None
    def handle_starttag(s, t, a):
        a = {k: v or '' for k, v in a}
        if t in s.SKIP: s.skip += 1
        if t == 'title' and not s.skip: s.intitle = True
        if t == 'meta': s.meta[(a.get('property') or a.get('name', '')).lower()] = a.get('content', '')
        if t == 'a' and 'nofollow' not in a.get('rel', '') and (u := s.abs(a.get('href'))): s.links.append(u)
        if t == 'img':   # ছবির লিংকে এক্সটেনশন থাকে, ফাইল নামানো হয় না
            if u := s.abs(a.get('src')): s.media.append((u, 'image', a.get('alt', ''), u))
        if t in ('video', 'iframe', 'source') and (u := s.abs(a.get('src'))):
            if t == 'video' or re.search(r'youtube\.com/embed|player\.vimeo|\.mp4|\.webm', u):
                s.media.append((u, 'video', a.get('title', ''), s.abs(a.get('poster')) or ''))
    def handle_endtag(s, t):
        if t in s.SKIP and s.skip: s.skip -= 1
        if t == 'title': s.intitle = False
    def handle_data(s, d):
        if s.intitle: s.title += d
        elif not s.skip: s.text.append(d)

# ---------- ডুপ্লিকেট (hash + SimHash) ----------
sims, bands = {}, {}
def simhash(t):
    w, v = t.split()[:1500], [0] * 64
    for i in range(len(w) - 2):
        h = int.from_bytes(hashlib.blake2b(' '.join(w[i:i+3]).encode(), digest_size=8).digest(), 'big')
        for b in range(64): v[b] += 1 if h >> b & 1 else -1
    return sum(1 << b for b in range(64) if v[b] > 0)
def keys(h): return [(i, h >> 16 * i & 0xffff) for i in range(4)]
def remember(url, h):
    sims[url] = h
    for k in keys(h): bands.setdefault(k, set()).add(url)
def duplicate(url, hsh, h, long):
    if one('SELECT 1 FROM pages WHERE hash=? AND url!=?', hsh, url): return True
    return long and any(u != url and bin(sims[u] ^ h).count('1') <= 3 for k in keys(h) for u in bands.get(k, ()) if u in sims)
def drop(url):
    if r := one('SELECT id FROM pages WHERE url=?', url):
        db.execute('DELETE FROM fts WHERE rowid=?', r); db.execute('DELETE FROM pages WHERE id=?', r); sims.pop(url, None)

def save(url, title, body, seed=0, fetched=None):
    hsh, h = hashlib.sha1(body.encode()).hexdigest(), simhash(fold(body))
    if not seed and duplicate(url, hsh, h, len(body.split()) > 30): bump('dup'); return   # অ্যাপের পুরোনো তালিকা অক্ষত থাকে
    row = (title, body, hsh, str(h), 'bn' if bangla(body) else 'en', time.time() if fetched is None else fetched)
    if r := one('SELECT id FROM pages WHERE url=?', url):
        i = r[0]; db.execute('UPDATE pages SET title=?,body=?,hash=?,sim=?,lang=?,fetched=? WHERE id=?', row + (i,)); db.execute('DELETE FROM fts WHERE rowid=?', (i,))
    else:
        i = db.execute('INSERT INTO pages(title,body,hash,sim,lang,fetched,url,seed) VALUES(?,?,?,?,?,?,?,?)', row + (url, seed)).lastrowid
        if not seed: bump('pages')
    db.execute('INSERT INTO fts(rowid,url,title,body) VALUES(?,?,?,?)', (i, url, fold(title), fold(body)))
    remember(url, h)

# ---------- সারি ----------
def add(u, kind='web', pri=2, force=False):
    u = norm(u)
    if not u or (kind == 'web' and BAD.search(u)): return
    if not force and (one('SELECT 1 FROM done WHERE url=?', u) or one('SELECT 1 FROM pages WHERE url=?', u)): return
    db.execute('INSERT INTO queue(url,host,kind,pri,due) VALUES(?,?,?,?,0) ON CONFLICT(url) DO UPDATE SET pri=min(pri,excluded.pri),due=0', (u, urlsplit(u).netloc, kind, pri))
def finish(url):
    db.execute('DELETE FROM queue WHERE url=?', (url,)); db.execute('INSERT OR REPLACE INTO done VALUES(?,?)', (url, time.time()))
def retry(url, tries):
    bump('fail')
    if tries >= 2: finish(url)
    else: db.execute('UPDATE queue SET tries=tries+1,due=? WHERE url=?', (time.time() + 600 * (tries + 1), url))
def pick():   # Demand (pri 0) সবার আগে; এক ডোমেইনে একবারে একটাই অনুরোধ
    now = time.time()
    for r in db.execute('SELECT url,host,kind,pri,tries,MIN(pri*1e11+due) m FROM queue WHERE due<=? GROUP BY host ORDER BY m LIMIT 200', (now,)):
        if r[1] not in busy and ready.get(r[1], 0) <= now: return r[:5]

async def process(url, host, kind, pri, tries):
    rp = await allowed(url)
    if rp is None: return retry(url, tries)
    if not rp.can_fetch('PipilikaBot', url): finish(url); return bump('blocked')
    st, final, ctype, text, wait = await asyncio.to_thread(get, url)
    if st in (429, 503): ready[host] = time.time() + max(wait, 600); return retry(url, tries)
    if st != 200:
        if st in (404, 410): drop(url)
        if st == 0 or st >= 500: return retry(url, tries)
        finish(url); return bump('fail')
    final = norm(final) or url
    if urlsplit(final).netloc != host:
        r2 = await allowed(final)
        if r2 is None or not r2.can_fetch('PipilikaBot', final): return finish(url)
    finish(url)
    if kind in ('news', 'sitemap'):   # News ও Sitemap বট
        try: root = ET.fromstring(re.sub(r'^\s*<\?xml.*?\?>', '', text.lstrip('\ufeff')).strip())
        except ET.ParseError: return bump('fail')
        index = root.tag.endswith('sitemapindex')
        for n, el in enumerate(x for x in root.iter() if x.tag.split('}')[-1] == ('link' if kind == 'news' else 'loc')):
            if n >= 500: break
            link = (el.get('href') or el.text or '').strip()
            if link and el.get('rel', 'alternate') == 'alternate':
                add(link, 'sitemap' if index else 'web', 1 if kind == 'news' else 2)
        db.execute('INSERT OR REPLACE INTO queue(url,host,kind,pri,due) VALUES(?,?,?,?,?)', (url, host, kind, pri, time.time() + (1800 if kind == 'news' else 86400)))
        return
    if 'html' not in ctype: return
    p = Page(final); p.feed(text)
    rules = p.meta.get('robots', '').lower()
    title = redact(clean(p.title or p.meta.get('og:title', ''))); body = redact(clean(' '.join(p.text)))
    if 'nofollow' not in rules and one('SELECT COUNT(*) FROM queue')[0] < MAXQ:
        for l in p.links[:150]: add(l, 'web', 1 if bangla(body) or urlsplit(l).netloc.endswith('.bd') else 2)
    if final != url: drop(url)
    if 'noindex' in rules or len(body) < 80: return
    save(final, title, body[:20000])
    extra = [(p.abs(p.meta.get(k)), kind_, title, '') for k, kind_ in (('og:image', 'image'), ('og:video', 'video'))]
    for m, k, alt, thumb in [x for x in extra if x[0]] + p.media[:40]:
        db.execute('INSERT OR IGNORE INTO media VALUES(?,?,?,?,?)', (m, k, final, redact(clean(alt or title)), thumb))

async def worker(once):
    while True:
        job = pick()
        if not job:
            if once and not busy and not one('SELECT 1 FROM queue WHERE due<=?', time.time() + 60): return
            await asyncio.sleep(.2); continue
        url, host = job[:2]; busy.add(host)
        try: await process(*job)
        except Exception as e: print('ত্রুটি', url, repr(e)); finish(url); bump('fail')
        finally:
            ready[host] = max(ready.get(host, 0), time.time() + delay.get(host, DELAY)); busy.discard(host)

# ---------- Scout, Demand, Fresh ----------
async def find(query):
    urls = []
    for src in ('searx', 'gemini'):
        if not (SEARX if src == 'searx' else GKEY): continue
        used = one('SELECT n FROM stats WHERE day=? AND k=?', time.strftime('%F'), 'api')
        if used and used[0] >= API_LIMIT: break
        bump('api')
        if src == 'searx':
            st, _, _, t, _ = await asyncio.to_thread(get, f'{SEARX}/search?format=json&q={quote(query)}', None, None, True)
            try: urls += [r['url'] for r in json.loads(t)['results'][:10]]
            except (ValueError, KeyError, TypeError): print('SearXNG ফল পড়া যায়নি, status', st)
        else:
            data = json.dumps({'contents': [{'parts': [{'text': f'"{query}" বিষয়ে ১০টা আসল ওয়েব পেজের URL দাও, শুধু URL।'}]}]}).encode()
            st, _, _, t, _ = await asyncio.to_thread(get, f"https://generativelanguage.googleapis.com/v1beta/models/{env('GEMINI_MODEL','gemini-flash-latest')}:generateContent", data, {'Content-Type': 'application/json', 'x-goog-api-key': GKEY})
            if st != 200: print('Gemini status', st)
            urls += re.findall(r'https?://[^\s"\\<>)\]*`]+', t)[:10] if st == 200 else []
    return urls   # প্রতিটি URL খোলার পরই ইনডেক্সে যায়, কাল্পনিক ঠিকানা বাদ পড়ে

async def demand():
    if not (SEARX or GKEY): return
    path = DATA + '/demand.txt'
    if DKEY:   # অ্যাপ থেকে আসা ফলহীন প্রশ্ন
        st, _, _, t, _ = await asyncio.to_thread(get, SITE + '/api/demand', None, {'X-Demand-Key': DKEY}, True)
        try: new = [clean(q) for q in json.loads(t)['items']]
        except (ValueError, KeyError, TypeError): new = []; print('অ্যাপের প্রশ্ন আনা যায়নি, status', st)
        with open(path, 'a', encoding='utf-8') as f: f.writelines(q + '\n' for q in new)
    if not os.path.exists(path): return
    for q in filter(None, map(str.strip, open(path, encoding='utf-8'))):
        if one('SELECT 1 FROM done WHERE url=?', 'q:' + q): continue
        for u in await find(q): add(u, 'web', 0, True)
        finish('q:' + q)

async def every(sec, fn):
    while True:
        try: await fn()
        except Exception as e: print('ত্রুটি', fn.__name__, repr(e))
        await asyncio.sleep(sec)
async def scout():
    if not (SEARX or GKEY): return
    topics = 'শিক্ষা স্বাস্থ্য কৃষি চাকরি খেলা প্রযুক্তি আইন পর্যটন'.split()
    day = int(time.time() // 3600)
    topic = min(topics[day % 8:] + topics[:day % 8], key=lambda t: one('SELECT COUNT(*) FROM fts WHERE fts MATCH ?', t)[0])
    for u in await find(topic + ' বাংলাদেশ ওয়েবসাইট'): add(u, 'web', 1)
async def fresh():
    for (u,) in db.execute('SELECT url FROM pages WHERE fetched<? ORDER BY fetched LIMIT 100', (time.time() - 7 * 86400,)).fetchall():
        add(u, 'web', 3, True); db.execute('UPDATE pages SET fetched=? WHERE url=?', (time.time(), u))
async def commit(): db.commit()

# ---------- আমদানি, রপ্তানি, সার্চ ----------
def load():
    for u, h in db.execute('SELECT url,sim FROM pages'): remember(u, int(h))
    src = env('APP_INDEX', '../bagh_index.db')
    if os.path.exists(src):
        for ln in open(src, encoding='utf-8', errors='replace'):
            f = ln.rstrip('\n').split('\t', 2)
            if len(f) == 3 and (u := norm(f[0])) and not one('SELECT 1 FROM pages WHERE url=? UNION SELECT 1 FROM done WHERE url=?', u, u): save(u, f[1], f[2], seed=1, fetched=0)
        db.commit()
def strip_boiler(rows, n=8, k=10):
    # অনেক পেজে হুবহু থাকা অংশ (মেনু, হেডার) বাদ দেয়
    words = [(b or '').split() for _, _, b in rows]
    df = {}
    for w in words:
        for h in {tuple(w[i:i+n]) for i in range(len(w)-n+1)}: df[h] = df.get(h, 0) + 1
    out = []
    for (u, t, _), w in zip(rows, words):
        drop = set()
        for i in range(len(w)-n+1):
            if df[tuple(w[i:i+n])] >= k: drop.update(range(i, i+n))
        out.append((u, t, ' '.join(x for i, x in enumerate(w) if i not in drop) or t))
    return out
def export(path=None):
    path = path or env('EXPORT', '../bagh_index.db')
    if not one('SELECT 1 FROM pages'): return
    if os.path.exists(path) and not os.path.exists(DATA + '/bagh_index.db.bak'): shutil.copy(path, DATA + '/bagh_index.db.bak')
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    rows = db.execute('SELECT url,title,body FROM pages ORDER BY seed DESC,fetched DESC LIMIT ?', (int(env('EXPORT_LIMIT', '3000')),))
    rows = strip_boiler(rows.fetchall())
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        for u, t, b in rows: f.write(f'{u}\t{clean(t)}\t{clean(b)[:1500]}\n')
    os.replace(path + '.tmp', path)
    m = db.execute("SELECT url,kind,page,alt,thumb FROM media WHERE alt!='' AND url LIKE 'https:%' AND page LIKE 'https:%' LIMIT 3000").fetchall()
    with open(os.path.join(os.path.dirname(path), 'media.json'), 'w', encoding='utf-8') as f: json.dump(m, f, ensure_ascii=False)
def search(q, n=10):
    words = [w for w in (x.strip('?!।,.;:"\'()') for x in fold(q).split()) if w]
    if not words: return []
    m = ' '.join('"%s"' % w.replace('"', '""') for w in words)
    return db.execute('SELECT p.url,p.title FROM fts JOIN pages p ON p.id=fts.rowid WHERE fts MATCH ? ORDER BY bm25(fts,0,10,1) LIMIT ?', (m, n)).fetchall()

class Dash(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        c = sqlite3.connect(DB); n = lambda q: c.execute(q).fetchone()[0]
        today = dict(c.execute('SELECT k,n FROM stats WHERE day=?', (time.strftime('%F'),)))
        rows = [('মোট পেজ', n('SELECT COUNT(*) FROM pages')), ('আজকের নতুন পেজ', today.get('pages', 0)), ('আজ ব্যর্থতা', today.get('fail', 0)),
                ('আজ ডুপ্লিকেট', today.get('dup', 0)), ('robots.txt-এ বাধা', today.get('blocked', 0)), ('সারির দৈর্ঘ্য', n('SELECT COUNT(*) FROM queue')),
                ('ছবি', n("SELECT COUNT(*) FROM media WHERE kind='image'")), ('ভিডিও', n("SELECT COUNT(*) FROM media WHERE kind='video'"))]
        c.close()
        html = ('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><meta http-equiv=refresh content=5>'
                '<style>:root{color-scheme:light dark}body{font:18px sans-serif;max-width:420px;margin:24px auto;padding:0 16px}td{padding:8px 24px 8px 0}</style>'
                '<h2>🐜 পিপীলিকা</h2><table>' + ''.join(f'<tr><td>{k}<td><b>{v}</b>' for k, v in rows) + '</table>')
        s.send_response(200); s.send_header('Content-Type', 'text/html; charset=utf-8'); s.end_headers(); s.wfile.write(html.encode())

async def run(once=False, seeds='seeds.txt'):
    load()
    if os.path.exists(seeds):
        for ln in open(seeds, encoding='utf-8'):
            f = ln.split()
            if len(f) == 2 and f[0] in ('web', 'news', 'sitemap'): add(f[1], f[0], 1, True)
    bg = []
    if not once:
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', int(env('PORT', '8088'))), Dash)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            print('ড্যাশবোর্ড: http://127.0.0.1:%d' % srv.server_port)
        except OSError as e: print('ড্যাশবোর্ড চালু হয়নি:', e)
        async def save_index(): export()
        bg = [asyncio.create_task(every(*x)) for x in ((10, demand), (3600, scout), (600, fresh), (3, commit), (600, save_index))]
    try: await asyncio.gather(*(worker(once) for _ in range(WORKERS)))
    finally:
        for t in bg: t.cancel()
        db.commit(); export()

def stop(*_): raise KeyboardInterrupt
if __name__ == '__main__':
    cmd, arg = (sys.argv[1:2] or ['run'])[0], ' '.join(sys.argv[2:])
    if cmd in ('run', 'once'):
        signal.signal(signal.SIGTERM, stop)
        try: asyncio.run(run(cmd == 'once'))
        except KeyboardInterrupt: print('থামানো হলো, সব সেভ হয়েছে')
    elif cmd == 'search': load(); print(*(f'{t}\n  {u}' for u, t in search(arg)), sep='\n')
    elif cmd == 'ask' and arg:
        open(DATA + '/demand.txt', 'a', encoding='utf-8').write(arg + '\n'); print('সারিতে যোগ হলো' if SEARX or GKEY else 'যোগ হলো, তবে .env-এ SEARXNG_URL বা GEMINI_API_KEY লাগবে')
    elif cmd == 'export': load(); export(); print('রপ্তানি শেষ')
    else: print('ব্যবহার: pipilika.py run | once | search <প্রশ্ন> | ask <প্রশ্ন> | export')

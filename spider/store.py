"""🗄️ store — বাঘের সব পেজের মূল ভান্ডার: SQLite (bagh.sqlite) + FTS5 পূর্ণ-পাঠ সার্চ।

কেন SQLite:
  • নতুন পেজ ঢুকলেই সঙ্গে সঙ্গে সার্চে আসে (C ইনডেক্স রিবিল্ডের ২০ সেকেন্ড অপেক্ষা লাগে না)
  • ডুপ্লিকেট ধরা O(1) (আগে প্রতিবার পুরো টেক্সট ফাইল স্ক্যান হতো)
  • বাইরের সার্চ উৎস (Google/SearXNG/Brave/DDG) থেকে আনা ফলাফল জমে থাকে → পরেরবার নিজের ইনডেক্সেই মেলে

C ইঞ্জিন (BM25 + স্টেমার + ফাজি) আগের মতোই থাকে। তার খোরাক `bagh_index.db` (টেক্সট) —
`add_page` নতুন পেজ SQLite-এ রাখার পাশাপাশি ওই ফাইলেও এক লাইন যোগ করে, তাই দুটো সবসময় মিলে থাকে।
C ক্রলার (`./bagh crawl`) সরাসরি টেক্সট ফাইলে লেখে; `import_text_db()` সেগুলো SQLite-এ তুলে নেয়।
"""
import os, re, sqlite3, threading, time

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("BAGH_SQLITE", os.path.join(BASE, "bagh.sqlite"))
TXT = os.path.join(BASE, "bagh_index.db")
_tl = threading.local()
_wlock = threading.RLock()          # লেখা (SQLite + টেক্সট ফাইল) একসাথে একজনই করবে
TOK = re.compile(r"[0-9A-Za-z\u0980-\u09FF\u200c\u200d]+")   # বাংলা যুক্তাক্ষর/কার-চিহ্ন না ভেঙে শব্দ কাটে

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages(
  id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, title TEXT NOT NULL DEFAULT '',
  text TEXT NOT NULL DEFAULT '', src TEXT NOT NULL DEFAULT 'crawl', added INTEGER NOT NULL DEFAULT 0);
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
  title, text, content='pages', content_rowid='id', tokenize='unicode61 remove_diacritics 0');
CREATE TRIGGER IF NOT EXISTS pages_ai AFTER INSERT ON pages BEGIN
  INSERT INTO pages_fts(rowid,title,text) VALUES (new.id,new.title,new.text); END;
CREATE TRIGGER IF NOT EXISTS pages_ad AFTER DELETE ON pages BEGIN
  INSERT INTO pages_fts(pages_fts,rowid,title,text) VALUES ('delete',old.id,old.title,old.text); END;
CREATE TRIGGER IF NOT EXISTS pages_au AFTER UPDATE ON pages BEGIN
  INSERT INTO pages_fts(pages_fts,rowid,title,text) VALUES ('delete',old.id,old.title,old.text);
  INSERT INTO pages_fts(rowid,title,text) VALUES (new.id,new.title,new.text); END;
CREATE TABLE IF NOT EXISTS qlog(q TEXT PRIMARY KEY, ts INTEGER NOT NULL, n INTEGER NOT NULL DEFAULT 0, prov TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS quota(day TEXT NOT NULL, prov TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day,prov));
"""

_ready = None                      # কোন ফাইলে স্কিমা বানানো হয়েছে

def conn():
    """থ্রেডপ্রতি একটা কানেকশন (sqlite3 কানেকশন থ্রেড-শেয়ার করা যায় না); স্কিমা ফাইলপ্রতি একবার।"""
    global _ready
    c = getattr(_tl, "c", None)
    if c is None or getattr(_tl, "path", None) != DB:
        c = sqlite3.connect(DB, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
        with _wlock:
            if _ready != DB:
                c.executescript(SCHEMA); _ready = DB
        _tl.c, _tl.path = c, DB
    return c

def _clean(s):
    return " ".join(str(s or "").replace("\t", " ").replace("\x00", " ").split())

def count():
    return conn().execute("SELECT COUNT(*) FROM pages").fetchone()[0]

def _append_txt(url, title, text):
    """C ইঞ্জিনের খোরাক-ফাইলে এক লাইন (url \\t title \\t text)। শেষ লাইনে \\n না থাকলে আগে বসায়।"""
    nl = True
    if os.path.exists(TXT) and os.path.getsize(TXT):
        with open(TXT, "rb") as f:
            f.seek(-1, 2); nl = f.read(1) == b"\n"
    with open(TXT, "a", encoding="utf-8") as f:
        f.write(("" if nl else "\n") + f"{url}\t{title}\t{text}\n")

def add_page(url, title, text, src="peek", min_len=20, to_text=True):
    """নতুন পেজ হলে True। url একই থাকলে বিদ্যমান পেজ বদলায় না (শুধু আগেরটা খুব ছোট হলে লম্বা টেক্সটে হালনাগাদ)।"""
    url, title, text = _clean(url)[:1000], _clean(title)[:300], _clean(text)[:20000]
    if not url or len(title + text) < min_len:
        return False
    with _wlock:
        c = conn()
        cur = c.execute("INSERT OR IGNORE INTO pages(url,title,text,src,added) VALUES (?,?,?,?,?)",
                        (url, title, text, src, int(time.time())))
        if cur.rowcount == 0:
            old = c.execute("SELECT id,text FROM pages WHERE url=?", (url,)).fetchone()
            if old and len(text) > len(old["text"]) + 200:      # আগে শুধু স্নিপেট ছিল, এখন পুরো লেখা
                c.execute("UPDATE pages SET text=?, title=? WHERE id=?", (text, title or url, old["id"]))
            c.commit(); return False
        c.commit()
        if to_text:
            _append_txt(url, title, text)
        return True

def remove(url):
    """SQLite ও টেক্সট ফাইল — দুই জায়গা থেকেই মোছে, নইলে ইমপোর্টে পেজটা ফিরে আসে।"""
    url = _clean(url)[:1000]
    with _wlock:
        c = conn(); c.execute("DELETE FROM pages WHERE url=?", (url,)); c.commit()
        if not os.path.exists(TXT): return
        with open(TXT, encoding="utf-8", errors="replace") as f: old = f.readlines()
        new = [l for l in old if l.split("\t", 1)[0] != url]
        if len(new) != len(old):
            with open(TXT + ".tmp", "w", encoding="utf-8") as f: f.writelines(new)
            os.replace(TXT + ".tmp", TXT)

def import_text_db(path=None):
    """C ক্রলারের লেখা টেক্সট ফাইল থেকে SQLite-এ নতুন পেজ তুলে আনে। কতগুলো নতুন যোগ হলো তা ফেরত দেয়।"""
    path = path or TXT
    if not os.path.exists(path):
        return 0
    rows = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.rstrip("\r\n").split("\t", 2)
            if len(p) == 3 and p[0]:
                rows.append((_clean(p[0])[:1000], _clean(p[1])[:300], _clean(p[2])[:20000], "crawl", int(time.time())))
    with _wlock:
        c = conn(); before = c.execute("SELECT COUNT(*) FROM pages").fetchone()[0]   # total_changes ট্রিগারের লেখাও গোনে — তাই COUNT
        c.executemany("INSERT OR IGNORE INTO pages(url,title,text,src,added) VALUES (?,?,?,?,?)", rows)
        c.commit()
        return c.execute("SELECT COUNT(*) FROM pages").fetchone()[0] - before

def tokens(q):
    return [t.lower() for t in TOK.findall(q or "")][:12]

def _fts_expr(toks, op):
    # প্রতিটা শব্দ কোট করা (FTS সিনট্যাক্স ইনজেকশন নেই); ২+ অক্ষরের শব্দে প্রিফিক্স (বাংলাদেশ* → বাংলাদেশের)
    return f" {op} ".join('"%s"%s' % (t.replace('"', ""), "*" if len(t) >= 2 else "") for t in toks)

def search(q, limit=300, offset=0):
    """FTS5 সার্চ: আগে সব শব্দ মেলে (AND), না পেলে যেকোনো শব্দ (OR), তাও না পেলে LIKE। শিরোনামের ওজন বেশি।"""
    toks = tokens(q)
    if not toks:
        return []
    c = conn(); limit = max(1, min(int(limit), 5000)); offset = max(0, int(offset))
    sql = ("SELECT p.url,p.title,p.src,snippet(pages_fts,1,'','',' … ',32) AS sn, p.text "
           "FROM pages_fts JOIN pages p ON p.id=pages_fts.rowid WHERE pages_fts MATCH ? "
           "ORDER BY bm25(pages_fts,6.0,1.0) LIMIT ? OFFSET ?")
    rows = []
    for op in ("AND", "OR"):
        try:
            rows = c.execute(sql, (_fts_expr(toks, op), limit, offset)).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if rows or len(toks) == 1:
            break
    if not rows:                                            # শেষ ভরসা: সাবস্ট্রিং
        like = "%" + toks[0].replace("%", "").replace("_", "") + "%"
        rows = c.execute("SELECT url,title,src,substr(text,1,240) AS sn,text FROM pages "
                         "WHERE title LIKE ? OR text LIKE ? OR url LIKE ? LIMIT ? OFFSET ?",
                         (like, like, like, limit, offset)).fetchall()
    return [{"url": r["url"], "title": r["title"] or r["url"], "snippet": (r["sn"] or r["text"][:240])[:300],
             "src": r["src"]} for r in rows]

# ── বাইরের উৎস থেকে আনার হিসাব (ক্যাশ + দৈনিক কোটা) ──
def q_seen(q, ttl):
    r = conn().execute("SELECT ts FROM qlog WHERE q=?", (q.strip().lower(),)).fetchone()
    return bool(r and time.time() - r["ts"] < ttl)

def q_mark(q, n, prov):
    with _wlock:
        c = conn()
        c.execute("INSERT OR REPLACE INTO qlog(q,ts,n,prov) VALUES (?,?,?,?)", (q.strip().lower(), int(time.time()), n, prov))
        c.commit()

def quota_used(prov):
    r = conn().execute("SELECT n FROM quota WHERE day=? AND prov=?", (time.strftime("%Y-%m-%d", time.gmtime()), prov)).fetchone()
    return r["n"] if r else 0

def quota_add(prov, k=1):
    with _wlock:
        c = conn(); d = time.strftime("%Y-%m-%d", time.gmtime())
        c.execute("INSERT INTO quota(day,prov,n) VALUES (?,?,?) ON CONFLICT(day,prov) DO UPDATE SET n=n+?", (d, prov, k, k))
        c.commit()

def init():
    """চালুর সময়: টেবিল বানায় + টেক্সট ফাইলের পেজ তুলে আনে।"""
    conn()
    return import_text_db()

"""ইন্টারনেট ছাড়া পরীক্ষা: python3 test_pipilika.py"""
import asyncio, os, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
d = tempfile.mkdtemp()
os.environ.update(PIPI_DATA=d, PIPI_DB=d+'/t.sqlite', ALLOW_LOCAL='1', DELAY='0.05', APP_INDEX=d+'/none', EXPORT=d+'/out.db', SEARXNG_URL='', GEMINI_API_KEY='')
import pipilika as P
TEXT = 'বাংলাদেশের ক্রিকেট দল আজ ঢাকায় অনুশীলন করেছে এবং আগামী ম্যাচের জন্য প্রস্তুতি নিচ্ছে বলে কোচ জানিয়েছেন সাংবাদিকদের'
def html(t, extra=''): return f'<title>{t[:20]}</title><p>{t}</p>{extra}'
S = {'/robots.txt': 'User-agent: *\nDisallow: /secret',
     '/home': html(TEXT, '<a href="/copy"></a><a href="/secret"></a><a href="/gone"></a><img src="/a.jpg" alt="ছবি"><video src="/v.mp4"></video> ফোন 01712345678'),
     '/copy': html(TEXT, ' ফোন 01812345678'), '/secret': html('গোপন ' * 40),
     '/feed': '<?xml version="1.0"?><rss><channel><item><link>{B}/news1</link></item></channel></rss>',
     '/map': '<urlset><url><loc>{B}/deep</loc></url></urlset>',
     '/news1': html('পদ্মা নদীতে ইলিশ মাছ ধরা শুরু হয়েছে ' * 4), '/deep': html('কৃষকেরা এবার ধানের ভালো ফলন পেয়েছেন ' * 4)}
class H(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        body = S.get(s.path)
        s.send_response(200 if body else 404)
        s.send_header('Content-Type', ('text/xml' if s.path in ('/feed', '/map') else 'text/plain' if s.path == '/robots.txt' else 'text/html') + '; charset=utf-8')
        s.end_headers(); s.wfile.write((body or '').replace('{B}', B).encode())
srv = ThreadingHTTPServer(('127.0.0.1', 0), H); B = f'http://127.0.0.1:{srv.server_port}'
threading.Thread(target=srv.serve_forever, daemon=True).start()
open(d+'/seeds', 'w').write(f'web {B}/home\nnews {B}/feed\nsitemap {B}/map\n')
asyncio.run(asyncio.wait_for(P.run(True, d+'/seeds'), 60))
q = lambda s: P.db.execute(s).fetchone()[0]
checks = {
    'তিন বট থেকে ৩টা আলাদা পেজ': q('SELECT COUNT(*) FROM pages') == 3,
    'হুবহু ডুপ্লিকেট বাদ': q("SELECT n FROM stats WHERE k='dup'") == 1,
    'robots.txt মানা': q("SELECT n FROM stats WHERE k='blocked'") == 1,
    'কাছাকাছি ডুপ্লিকেট ধরা': bin(P.simhash(' '.join(f'w{i}' for i in range(600))) ^ P.simhash(' '.join(f'w{i}' for i in range(601)))).count('1') <= 3,
    'বাংলা সার্চ': len(P.search('ক্রিকেট')) == 1 and len(P.search('ইলিশ মাছ?')) == 1,
    'বাংলা শব্দ ভাঙে না': not P.search('ক') and not P.search('রিকেট'),
    'ফোন নম্বর মোছা': not q("SELECT COUNT(*) FROM pages WHERE body LIKE '%017123%' OR body LIKE '%018123%'"),
    'ছবি ও ভিডিও': q('SELECT COUNT(DISTINCT kind) FROM media') == 2,
    'অ্যাপের media.json': os.path.exists(d+'/media.json'),
    'রপ্তানি ফরম্যাট': all(len(l.split('\t')) == 3 for l in open(d+'/out.db', encoding='utf-8'))}
for k, v in checks.items(): print('✅' if v else '❌', k)
srv.shutdown(); raise SystemExit(not all(checks.values()))

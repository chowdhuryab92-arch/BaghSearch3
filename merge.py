#!/usr/bin/env python3
"""নতুন ডাটা পুরোনোর সাথে মেলায়, চাপা দেয় না।  python3 merge.py <ফোল্ডার>"""
import json, os, sys, hashlib
LIMIT, BODY = int(os.getenv('INDEX_LIMIT', '10000')), 600   # পূর্ণ হলে সবচেয়ে পুরোনো পেজ বাদ যায়
src = sys.argv[1]
def key(u): return u.split('://', 1)[-1].removeprefix('www.').rstrip('/').lower()
def hid(u): return hashlib.md5(key(u).encode()).hexdigest()[:10]
def text(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''
def rows(p):
    for l in text(p).split('\n'):
        r = l.split('\t', 2)
        if len(r) == 3 and r[0].startswith('http'): yield [r[0], r[1], r[2][:BODY]]
def js(p):
    try: v = json.loads(text(p))
    except ValueError: return []
    return v if isinstance(v, list) else []
old = {key(r[0]): r for r in rows('bagh_index.db')}
seen = set(text('index-seen.txt').split()) | {hid(r[0]) for r in old.values()}
new = {}
for r in rows(os.path.join(src, 'bagh_index.db')):
    k = key(r[0])
    if k in old: old[k] = r
    elif hid(r[0]) not in seen: new[k] = r
out = (list(new.values()) + list(old.values()))[:LIMIT]
seen |= {hid(r[0]) for r in new.values()}
def save(p, s):
    open(p + '.tmp', 'w', encoding='utf-8').write(s); os.replace(p + '.tmp', p)
save('bagh_index.db', ''.join('\t'.join(r) + '\n' for r in out))
save('index-seen.txt', '\n'.join(sorted(seen)) + '\n')
save('index-ids.txt', '\n'.join(hid(r[0]) for r in out) + '\n')
media, got = [], set()
for m in js(os.path.join(src, 'media.json')) + js('media.json'):
    k = json.dumps(m[0] if isinstance(m, list) and m else m)
    if k not in got: got.add(k); media.append(m)
save('media.json', json.dumps(media[:3000], ensure_ascii=False, separators=(',', ':')))
for f in ('news.json', 'scores.json'):      # খালি হলে আগেরটাই থাকে
    s = text(os.path.join(src, f))
    if len(s.strip()) > 2: save(f, s)
print(f'merge {src}: নতুন {len(new)} | মোট {len(out)}')

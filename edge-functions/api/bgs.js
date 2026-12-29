// বাঘ API, ধাপ ২: নিবন্ধন ও চাবি তৈরি
// Environment variables: FB_PROJECT_ID, FB_CLIENT_EMAIL, FB_PRIVATE_KEY_1, FB_PRIVATE_KEY_2

const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
};

const reply = (status, data) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { ...CORS, 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
  });

const b64url = (bytes) =>
  btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

const text = (s) => new TextEncoder().encode(s);

async function sha256(s) {
  const h = await crypto.subtle.digest('SHA-256', text(s));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// Firebase সেটিং পড়া; কী-এর দুই ভাগ জোড়া লাগানো
function firebaseConfig(env) {
  const projectId = env?.FB_PROJECT_ID?.trim();
  const clientEmail = env?.FB_CLIENT_EMAIL?.trim();
  const part1 = env?.FB_PRIVATE_KEY_1;
  const part2 = env?.FB_PRIVATE_KEY_2;
  if (!projectId || !clientEmail || !part1 || !part2) return null;
  const privateKey = (part1 + part2).replace(/-----[^-]+-----|\\n|[^A-Za-z0-9+/=]/g, '');
  return { project_id: projectId, client_email: clientEmail, private_key: privateKey };
}

// সার্ভিস অ্যাকাউন্ট দিয়ে Google থেকে অস্থায়ী টোকেন নেওয়া
async function googleToken(sa) {
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(text(JSON.stringify({ alg: 'RS256', typ: 'JWT' })));
  const claim = b64url(text(JSON.stringify({
    iss: sa.client_email,
    scope: 'https://www.googleapis.com/auth/datastore',
    aud: 'https://oauth2.googleapis.com/token',
    iat: now,
    exp: now + 3600,
  })));
  const pem = sa.private_key.replace(/-----[^-]+-----|\s/g, '');
  const der = Uint8Array.from(atob(pem), (c) => c.charCodeAt(0));
  const key = await crypto.subtle.importKey(
    'pkcs8', der, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, text(head + '.' + claim));
  const res = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer&assertion='
      + head + '.' + claim + '.' + b64url(sig),
  });
  if (!res.ok) throw new Error('token ' + res.status);
  return (await res.json()).access_token;
}

// BGS@ + ১২টি অক্ষর/সংখ্যা + GCturbo
function newKey() {
  const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  let out = '';
  while (out.length < 12) {
    for (const b of crypto.getRandomValues(new Uint8Array(16))) {
      if (b < 248 && out.length < 12) out += abc[b % 62];
    }
  }
  return 'BGS@' + out + 'GCturbo';
}

export async function onRequest({ request, env }) {
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  if (request.method !== 'POST') return reply(405, { ok: false, message: 'শুধু POST অনুরোধ চলবে' });

  let body;
  try { body = await request.json(); } catch { body = null; }
  const name = String(body?.name ?? '').trim();
  const link = String(body?.link ?? '').trim();
  const device = String(body?.device ?? '').trim();

  if (name.length < 2 || name.length > 80) return reply(400, { ok: false, message: 'প্রজেক্টের নাম দিন (২ থেকে ৮০ অক্ষর)' });
  if (!/^https?:\/\/[^\s]+\.[^\s]+$/.test(link) || link.length > 300) return reply(400, { ok: false, message: 'সাইট বা অ্যাপের সঠিক link দিন (https://...)' });
  if (device.length < 16 || device.length > 128) return reply(400, { ok: false, message: 'ডিভাইস পরিচয় পাওয়া যায়নি' });
  const sa = firebaseConfig(env);
  if (!sa) return reply(503, { ok: false, message: 'Firebase সেটিং অসম্পূর্ণ' });

  try {
    const token = await googleToken(sa);
    const root = 'projects/' + sa.project_id + '/databases/(default)/documents';
    const key = newKey();
    const keyId = await sha256(key);
    const deviceId = await sha256(device);
    const str = (v) => ({ stringValue: v });
    const created = { timestampValue: new Date().toISOString() };

    // দুটো নথি একসাথে লেখা হয়; ডিভাইসটি আগে থেকে থাকলে কিছুই লেখা হয় না
    const res = await fetch('https://firestore.googleapis.com/v1/' + root + ':commit', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        writes: [
          {
            update: { name: root + '/bgs_devices/' + deviceId, fields: { keyId: str(keyId), created } },
            currentDocument: { exists: false },
          },
          {
            update: { name: root + '/bgs_keys/' + keyId, fields: { name: str(name), link: str(link), created } },
            currentDocument: { exists: false },
          },
        ],
      }),
    });

    if (res.status === 409) return reply(409, { ok: false, message: 'এই ডিভাইসে আগে থেকেই একটি চাবি আছে' });
    if (!res.ok) throw new Error('firestore ' + res.status);
    return reply(200, { ok: true, key, message: 'চাবিটি এখনই সেভ করুন, পরে আর দেখানো হবে না' });
  } catch (e) {
    const m = String(e.message);
    return reply(502, { ok: false, message: 'সার্ভারে সমস্যা হয়েছে', code: /^(token|firestore) \d+$/.test(m) ? m : 'setup' });
  }
}

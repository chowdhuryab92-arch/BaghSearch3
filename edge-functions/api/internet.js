// সার্ভার থেকে ইন্টারনেট সার্চ (RSS) — কোনো key লাগে না
const dec=s=>String(s||'').replace(/<!\[CDATA\[|\]\]>/g,'').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;|&apos;/g,"'").replace(/&nbsp;/g,' ').replace(/&amp;/g,'&').replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
async function rss(url,from){
  try{
    const r=await fetch(url,{headers:{'User-Agent':'Mozilla/5.0 (compatible; BaghSearch/1.0)'}});
    const x=await r.text();
    const items=(x.match(/<item[\s>][\s\S]*?<\/item>/g)||[]).slice(0,10).map(b=>{
      const t=n=>dec((b.match(new RegExp('<'+n+'[^>]*>([\\s\\S]*?)</'+n+'>'))||[])[1]);
      return {site:(b.match(/<source[^>]*url="([^"]+)"/)||[])[1]||'',title:t('title'),link:t('link'),source:t('source')||t('News:Source')||from,date:t('pubDate'),text:t('description').slice(0,300)};
    }).filter(i=>i.title&&/^https?:/.test(i.link));
    return {from,status:r.status,items};
  }catch(e){return {from,status:0,items:[]}}
}
async function _onRequest({request}){
  const p=new URL(request.url).searchParams,q=(p.get('q')||'').slice(0,300),news=p.get('news');
  const l=/[\u0980-\u09FF]/.test(q)||news?'bn':'en',e=encodeURIComponent(q);
  const jobs=q?[rss(`https://news.google.com/rss/search?q=${e}&hl=${l}&gl=BD&ceid=BD:${l}`,'Google News'),rss(`https://www.bing.com/news/search?q=${e}&format=rss`,'Bing News')]:[];
  if(q&&!news)jobs.unshift(rss(`https://www.bing.com/search?q=${e}&format=rss`,'Web'));
  const res=await Promise.all(jobs),items=[];
  for(let i=0;i<10;i++)res.forEach(r=>r.items[i]&&items.push(r.items[i]));
  return new Response(JSON.stringify({items,sources:res.map(r=>({from:r.from,status:r.status,count:r.items.length}))}),{headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':items.length?'public, max-age=600':'no-store'}});
}

// ব্যবহার-সীমা: এক IP থেকে প্রতি মিনিটে সর্বোচ্চ অনুরোধ
const _hits=new Map();
function _over(r,max){const ip=(r.eo&&r.eo.clientIp)||r.headers.get('EO-Client-IP')||'',k=ip+'|'+Math.floor(Date.now()/6e4);if(_hits.size>5000)_hits.clear();const n=(_hits.get(k)||0)+1;_hits.set(k,n);return !!ip&&n>max}
const _busy=o=>new Response(JSON.stringify(o),{status:429,headers:{'Content-Type':'application/json; charset=utf-8','Retry-After':'60','Cache-Control':'no-store'}});
export async function onRequest(c){if(_over(c.request,40))return _busy({items:[],sources:[]});return _onRequest(c)}

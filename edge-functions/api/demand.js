// ইনডেক্সে না-পাওয়া প্রশ্ন জমা রাখে, পিপীলিকা পড়ে নেয়। EdgeOne KV binding: BAGH_KV, env: DEMAND_KEY
export async function onRequest({request,env}){
  const out=(o,s=200)=>new Response(JSON.stringify(o),{status:s,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});
  if(typeof BAGH_KV==='undefined')return out({ok:false},503);
  if(request.method==='POST'){
    const q=(new URL(request.url).searchParams.get('q')||'').replace(/\s+/g,' ').trim().slice(0,100);
    if(q.length<2||/@|https?:|[0-9০-৯]{7}/.test(q))return out({ok:false});
    const hash=await crypto.subtle.digest('SHA-1',new TextEncoder().encode(q.toLowerCase()));
    await BAGH_KV.put('q_'+[...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join(''),q);
    return out({ok:true});
  }
  if(!env.DEMAND_KEY||request.headers.get('X-Demand-Key')!==env.DEMAND_KEY)return out({ok:false},403);
  const list=await BAGH_KV.list({prefix:'q_',limit:100}),items=[];
  for(const k of list.keys){const id=k.key||k.name,v=await BAGH_KV.get(id);if(v)items.push(v);await BAGH_KV.delete(id);}
  return out({ok:true,items});
}

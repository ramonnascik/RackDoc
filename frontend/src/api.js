const cookie=n=>decodeURIComponent(document.cookie.split('; ').find(x=>x.startsWith(n+'='))?.split('=').slice(1).join('=')||'');
function readableError(detail){
 if(typeof detail==='string') return detail;
 if(Array.isArray(detail)) return detail.map(x=>[x.loc?.filter(v=>v!=='body').join('.'),x.msg].filter(Boolean).join(': ')).join(' | ');
 if(detail&&typeof detail==='object') return detail.message||detail.msg||JSON.stringify(detail);
 return 'Falha na API';
}
export async function api(path,opts={}){
 const method=(opts.method||'GET').toUpperCase(),headers={'Content-Type':'application/json',...(opts.headers||{})};
 if(!['GET','HEAD','OPTIONS'].includes(method))headers['X-CSRF-Token']=cookie('rackdoc_csrf');
 const r=await fetch('/api'+path,{...opts,method,headers,credentials:'include'});
 if(r.status===204)return null;
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(readableError(d.detail??d));
 return d;
}

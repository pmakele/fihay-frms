// Only ordinary farm-record forms may be queued. Account, administration,
// login, recovery and farm-switch forms must always use a live connection.
const DB='fihay-offline-v2', STORE='queue';
const queuePatterns=[
  /^\/(?:plots|crops|harvests|sales|expenses|livestock|water|inventory|incidents)(?:\/\d+\/edit)?$/,
  /^\/crops\/\d+\/(?:updates|applications)(?:\/\d+\/edit)?$/,
  /^\/livestock\/\d+\/(?:animals|events)(?:\/\d+\/edit)?$/,
  /^\/inventory\/\d+\/transactions(?:\/\d+\/edit)?$/,
  /^\/produce-adjustments$/, /^\/knowledge$/
];
function allowedRecordPath(action, origin){
  try{
    const u=new URL(action,origin);
    return u.origin===origin && !u.search && !u.hash && queuePatterns.some(p=>p.test(u.pathname));
  }catch(e){return false;}
}
function credentialFields(fields){
  return Object.keys(fields||{}).some(k=>/(password|secret|token|credential|api[_-]?key)/i.test(k) && k!=='_csrf');
}
function sanitizeRecord(fields){
  const clean={};
  for(const [k,v] of Object.entries(fields||{})) if(k!=='_csrf'&&typeof v==='string')clean[k]=v;
  return clean;
}
if(typeof module!=='undefined'&&module.exports)module.exports={allowedRecordPath,credentialFields,sanitizeRecord};
if(typeof window!=='undefined'){
function openDb(){return new Promise((res,rej)=>{const r=indexedDB.open(DB,1);r.onupgradeneeded=()=>{if(!r.result.objectStoreNames.contains(STORE))r.result.createObjectStore(STORE,{keyPath:'id',autoIncrement:true});};r.onsuccess=()=>res(r.result);r.onerror=()=>rej(r.error);});}
async function changeQueue(fn){const db=await openDb();return new Promise((res,rej)=>{const tx=db.transaction(STORE,'readwrite');fn(tx.objectStore(STORE));tx.oncomplete=()=>{db.close();res()};tx.onerror=()=>{db.close();rej(tx.error)};});}
async function queueRecord(record){return changeQueue(s=>s.add(record));}
async function updateQueued(record){return changeQueue(s=>s.put(record));}
async function removeQueued(id){return changeQueue(s=>s.delete(id));}
async function allQueued(){const db=await openDb();return new Promise((res,rej)=>{const r=db.transaction(STORE).objectStore(STORE).getAll();r.onsuccess=()=>{db.close();res(r.result)};r.onerror=()=>{db.close();rej(r.error)}});}
function showOffline(msg){const b=document.getElementById('offlineBanner');if(b){b.hidden=false;b.textContent=msg||'Offline: supported text records can be saved on this device and synced when the same account and farm reconnect.';}}
function hideOffline(){const b=document.getElementById('offlineBanner');if(b)b.hidden=true;}
async function context(){
  try{
    const r=await fetch('/api/context',{cache:'no-store',credentials:'same-origin'});
    if(!r.ok||r.redirected||!r.headers.get('Content-Type')?.includes('application/json'))return null;
    const c=await r.json();return c.user_id&&c.farm_id&&c.csrf_token?c:null;
  }catch(e){return null;}
}
// Old releases could queue account/password forms. Remove these unsafe rows
// without transmitting them; preserve legitimate farm-record rows.
async function cleanQueue(){
  const rows=await allQueued();
  for(const r of rows){
    if(!allowedRecordPath(r.action,location.origin)||credentialFields(r.fields)){
      await removeQueued(r.id);
    }else if(Object.hasOwn(r.fields||{},'_csrf')){
      r.fields=sanitizeRecord(r.fields);await updateQueued(r);
    }
  }
}
let syncing=false;
async function syncQueue(){
  if(syncing||!navigator.onLine)return;
  syncing=true;
  try{
    await cleanQueue();
    const rows=await allQueued();
    if(!rows.length)return;
    const ctx=await context();
    if(!ctx){showOffline('Queued records are waiting for you to sign in.');return;}
    let synced=0;
    for(const row of rows){
      if(String(row.userId)!==String(ctx.user_id)||String(row.farmId)!==String(ctx.farm_id)){
        showOffline('Offline records belong to a different farm/account. Switch back before syncing.');continue;
      }
      if(row.state==='sending'||row.state==='review'){
        showOffline('A previously submitted offline record needs review. Check the farm register before entering it again; FiHay will not retry it automatically.');continue;
      }
      const body=new URLSearchParams(sanitizeRecord(row.fields));
      // Mark before sending so an interrupted response cannot silently create duplicates.
      row.state='sending';await updateQueued(row);
      try{
        const resp=await fetch(row.action,{method:'POST',headers:{
          'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8',
          'X-CSRF-Token':ctx.csrf_token,'X-FiHay-Farm-ID':String(ctx.farm_id),'X-FiHay-User-ID':String(ctx.user_id)
        },body,redirect:'follow',credentials:'same-origin'});
        const u=new URL(resp.url,location.origin);
        const businessError=[...u.searchParams.keys()].some(k=>k.includes('error'));
        if(resp.ok&&resp.redirected&&u.origin===location.origin&&u.pathname!=='/login'&&!businessError){
          await removeQueued(row.id);synced++;
        }else if([401,403,409].includes(resp.status)||u.pathname==='/login'){
          row.state='pending';await updateQueued(row);
          showOffline('Sync paused: sign in again and verify the active farm.');return;
        }else{
          row.state='review';await updateQueued(row);
          showOffline('An offline record needs review before retrying. Check the register.');return;
        }
      }catch(e){
        row.state='review';await updateQueued(row);
        showOffline('Connection interrupted during sync. Check the register before entering this record again.');return;
      }
    }
    if(synced)location.reload();
  }catch(e){showOffline('Unable to check offline records.');}
  finally{syncing=false;}
}
window.addEventListener('online',syncQueue);
window.addEventListener('offline',()=>showOffline());
document.addEventListener('DOMContentLoaded',()=>{
  cleanQueue().then(()=>{if(navigator.onLine)syncQueue();else showOffline();})
    .catch(()=>showOffline('Unable to check offline records.'));
  document.querySelectorAll('form[method="post"],form[method="POST"]').forEach(form=>form.addEventListener('submit',async ev=>{
    // Online: let the browser submit normally. Never queue a server-side error.
    if(navigator.onLine)return;
    ev.preventDefault();
    if(form.dataset.noOfflineQueue==='true'||!allowedRecordPath(form.action,location.origin)||form.querySelector('input[type="password"]')){
      alert('Please reconnect to complete this action.');return;
    }
    const fd=new FormData(form), files=[...form.querySelectorAll('input[type="file"]')].filter(x=>x.files&&x.files.length);
    if(files.length){alert('Reconnect before submitting a file attachment.');return;}
    if(!window.FIHAY_USER_ID||!window.FIHAY_FARM_ID){alert('Sign into a farm before capturing an offline record.');return;}
    const fields={};fd.forEach((v,k)=>{if(typeof v==='string')fields[k]=v;});
    if(credentialFields(fields)){alert('Sensitive forms cannot be stored offline.');return;}
    try{
      await queueRecord({action:form.action,fields:sanitizeRecord(fields),userId:window.FIHAY_USER_ID,
        farmId:window.FIHAY_FARM_ID,created:new Date().toISOString(),state:'pending'});
      showOffline();alert('Saved on this device. Sync when the same farm account reconnects.');
    }catch(e){alert('Could not save the offline record. Reconnect and try again.');}
  }));
});
}

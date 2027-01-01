// Draw normalized vector strokes; sensitive wage acknowledgements are never queued offline.
(()=> {
  const pad=document.getElementById('signaturePad'), form=document.getElementById('wageSignatureForm');
  if(!pad||!form)return;
  const context=pad.getContext('2d'), input=document.getElementById('signatureData');
  const status=document.getElementById('signatureStatus'),submit=document.getElementById('signatureSubmit');
  let lines=[], stroke=null, pointer=null, count=0, distance=0;
  const point=(event)=>{const r=pad.getBoundingClientRect();return [Math.max(0,Math.min(1,(event.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(event.clientY-r.top)/r.height))];};
  function refresh(){
    context.clearRect(0,0,pad.width,pad.height);context.lineWidth=2.5;context.strokeStyle='#183b2d';context.lineCap='round';context.lineJoin='round';
    for(const line of lines){if(line.length<2)continue;context.beginPath();context.moveTo(line[0][0]*pad.width,line[0][1]*pad.height);for(const [x,y] of line.slice(1))context.lineTo(x*pad.width,y*pad.height);context.stroke();}
    const usable=lines.some(line=>line.length>=3)&&distance>=0.025;
    submit.disabled=!usable||!navigator.onLine;
    input.value=usable?JSON.stringify(lines.filter(l=>l.length>=2).map(l=>l.map(p=>p.map(n=>Math.round(n*1e5)/1e5)))):'';
    status.textContent=!navigator.onLine?'Reconnect before saving this receipt.':usable?'Signature captured.':'No signature captured.';
  }
  pad.addEventListener('pointerdown',e=>{if(pointer!==null||lines.length>=30||count>=2300)return;e.preventDefault();pointer=e.pointerId;pad.setPointerCapture(pointer);stroke=[point(e)];lines.push(stroke);count++;refresh();});
  pad.addEventListener('pointermove',e=>{if(pointer!==e.pointerId||!stroke||count>=2300||stroke.length>=1200)return;e.preventDefault();const p=point(e),old=stroke[stroke.length-1];const dist=Math.hypot(p[0]-old[0],p[1]-old[1]);if(dist<.001)return;distance+=dist;stroke.push(p);count++;refresh();});
  function finish(e){if(e.pointerId!==pointer)return;pointer=null;stroke=null;refresh();}
  pad.addEventListener('pointerup',finish);pad.addEventListener('pointercancel',finish);pad.addEventListener('lostpointercapture',finish);
  document.getElementById('clearSignature').addEventListener('click',()=>{lines=[];stroke=null;pointer=null;count=0;distance=0;refresh();});
  window.addEventListener('online',refresh);window.addEventListener('offline',refresh);form.addEventListener('submit',e=>{if(submit.disabled||!input.value){e.preventDefault();status.textContent='Draw the signature and reconnect before submitting.';}});
  refresh();
})();

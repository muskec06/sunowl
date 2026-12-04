// Camera scenes over real app screenshots (2x PNGs, 1920-wide logical coordinates).
// shot = {id, imgs:[{src,t0}], cam:[[t,x,y,w]], hl:[{t0,t1,r:[x,y,w,h],label,pos}], cur:[[t,x,y,click]], title:{k,h,t0}}
const SHOT_CSS=`.cam{position:absolute;inset:0;overflow:hidden;background:var(--bg)}
.cam .layer{position:absolute;left:0;top:0;width:1920px;transform-origin:0 0}
.cam img{position:absolute;left:0;top:0;width:1920px}
.hl{position:absolute;border:4px solid var(--cu);border-radius:12px;box-shadow:0 0 0 3000px rgba(4,7,15,.45),0 0 50px rgba(247,162,27,.55)}
.lbl2{position:absolute;padding:14px 22px;border-radius:12px;background:var(--cu);color:#1a1003;font-weight:750;font-size:30px;white-space:nowrap;box-shadow:0 14px 40px rgba(0,0,0,.5)}
.ring{position:absolute;width:70px;height:70px;border-radius:50%;border:4px solid var(--cu);margin:-35px 0 0 -35px}
.stitle{position:absolute;left:70px;top:110px;padding:22px 30px;border-radius:16px;background:rgba(7,12,24,.88);border:1px solid var(--rule);box-shadow:0 20px 60px rgba(0,0,0,.5);z-index:5}
.stitle .kicker{font-size:18px}.stitle .t{font-size:44px;font-weight:750;letter-spacing:-.02em;margin-top:6px}`;
function camT(cam,lt){if(lt<=cam[0][0])return cam[0].slice(1);const L=cam[cam.length-1];if(lt>=L[0])return L.slice(1);
 for(let i=0;i<cam.length-1;i++)if(lt>=cam[i][0]&&lt<=cam[i+1][0]){const a=cam[i],b=cam[i+1];const k=E.inout((lt-a[0])/Math.max(.001,b[0]-a[0]));return [lerp(a[1],b[1],k),lerp(a[2],b[2],k),lerp(a[3],b[3],k)]}}
function shotHTML(s){return `<section class="scene" id="${s.id}"><div class="cam"><div class="layer">${s.imgs.map(i=>`<img src="../assets/${i.src}" data-t0="${i.t0||0}">`).join('')}</div>${(s.hl||[]).map(()=>`<div class="hl"></div><div class="lbl2"></div>`).join('')}${(s.cur||[]).length?`<div class="ring"></div><div class="cursor">${CURSOR}</div>`:''}${s.title?`<div class="stitle"><div class="kicker">${s.title.k}</div><div class="t">${s.title.h}</div></div>`:''}</div></section>`}
function buildShots(SHOTS,host){
 const st=document.createElement('style');st.textContent=SHOT_CSS;document.head.appendChild(st);
 host.insertAdjacentHTML('beforeend',SHOTS.map(shotHTML).join(''));
 for(const s of SHOTS){const root=document.getElementById(s.id);const layer=root.querySelector('.layer');const imgs=[...layer.querySelectorAll('img')];const hls=[...root.querySelectorAll('.hl')],lbs=[...root.querySelectorAll('.lbl2')];const ti=root.querySelector('.stitle');
  (s.hl||[]).forEach((h,i)=>{lbs[i].textContent=h.label||''});
  scene(s.id,(lt)=>{const [x,y,w]=camT(s.cam,lt);const sc=1920/w;const T=(px,py)=>[(px-x)*sc,(py-y)*sc];
   layer.style.transform=`scale(${sc}) translate(${-x}px,${-y}px)`;
   imgs.forEach((im,i)=>{if(i>0)im.style.opacity=E.inout(prog(lt,+im.dataset.t0,.6))});
   if(ti)show(ti,lt,s.title.t0??.3,.6,{x:-40,y:0,t1:s.title.t1??null});
   (s.hl||[]).forEach((h,i)=>{const [a,b]=T(h.r[0],h.r[1]);const el=hls[i],lb=lbs[i];Object.assign(el.style,{left:a+'px',top:b+'px',width:h.r[2]*sc+'px',height:h.r[3]*sc+'px'});
    const k=E.out(prog(lt,h.t0,.45))*(1-E.inout(prog(lt,h.t1??99,.4)));el.style.opacity=k;lb.style.opacity=h.label?k:0;
    let lx=a, ly=b+h.r[3]*sc+16; if(h.pos==='above')ly=b-76; const lw=lb.offsetWidth;
    if(h.pos==='left'){lx=a-24-lw;ly=b+h.r[3]*sc/2-30} if(h.pos==='right'){lx=a+h.r[2]*sc+24;ly=b+h.r[3]*sc/2-30}
    lx=Math.max(30,Math.min(lx,1890-lw)); ly=Math.max(30,Math.min(ly,990));
    Object.assign(lb.style,{left:lx+'px',top:ly+'px'});});
   if(s.cur&&s.cur.length){const c=root.querySelector('.cursor'),r=root.querySelector('.ring');const cs=s.cur;let px=cs[0][1],py=cs[0][2];
    for(let i=0;i<cs.length-1;i++){if(lt>=cs[i][0]&&lt<=cs[i+1][0]){const k=E.inout((lt-cs[i][0])/(cs[i+1][0]-cs[i][0]));px=lerp(cs[i][1],cs[i+1][1],k);py=lerp(cs[i][2],cs[i+1][2],k)}else if(lt>cs[i+1][0]){px=cs[i+1][1];py=cs[i+1][2]}}
    const [cx,cy]=T(px,py);Object.assign(c.style,{left:cx+'px',top:cy+'px'});c.style.opacity=prog(lt,cs[0][0]-.3,.3);
    let ro=0,rsc=1;for(const q of cs)if(q[3]){const d=lt-q[0];if(d>=0&&d<.6){ro=1-d/.6;rsc=.5+d*2}}Object.assign(r.style,{left:cx+'px',top:cy+'px',opacity:ro,transform:`scale(${rsc})`});}
  })}
}
async function imgsReady(){await Promise.all($$('img').map(i=>i.complete?0:new Promise(r=>{i.onload=i.onerror=r})))}

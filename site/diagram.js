// The docs' picture of the whole system: a message goes out on one track and its answer
// comes back on the other. The steps under it are a plain list until this turns them into
// buttons. Everything shown is worked out from one clock, so any step can be shown at once.
const journey=document.getElementById('journey'),stage=journey.querySelector('.system'),list=journey.querySelector('ol');
const calm=matchMedia('(prefers-reduced-motion:reduce)');
const LANE=11,BLUE=lineColors.blue;
const glyph=d=>'<span class="roundel"><svg viewBox="0 0 24 24" class="glyph"><path d="'+d+'"/></svg></span>';
const senders=[
 {name:'You',icon:glyph('M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1')},
 {name:'Your agents',icon:glyph('M12 3v4M6 7h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3ZM8.5 12v2m7-2v2')}
];
const hub={name:'Subway',icon:'<img src="icon.svg" width="54" height="54" alt="">'};
const places=[['claude','Claude plan'],['openai','Codex plan'],['openai','OpenAI key'],['zo','Zo credit']].map(([mark,name])=>({name,icon:roundel(mark,'')}));
// When each step starts, in seconds, and when the last one ends.
const cues=[0,3.4,7.4,11,16.2,20.4],END=cues.at(-1),PART=.55;

const node=(x,cls)=>'<div class="'+cls+'">'+x.icon+'<span class="label"><strong>'+x.name+'</strong><span class="status"></span></span></div>';
stage.innerHTML='<svg><g class="rest"></g><g class="lit"></g><g class="rings"></g><g class="ball"><circle class="done" r="13" pathLength="1"/><circle class="dot" r="7.5"/></g></svg>'+
 senders.map(x=>node(x,'sender')).join('')+node(hub,'hub')+places.map(x=>node(x,'place')).join('');
const svg=stage.querySelector('svg'),ball=svg.querySelector('.ball'),carried=svg.querySelector('.done'),all=q=>[...stage.querySelectorAll(q)];
const nodes={senders:all('.sender'),hub:stage.querySelector('.hub'),places:all('.place')};
svg.querySelector('.rings').innerHTML=places.map(()=>'<circle r="26" pathLength="1"/>').join('');
const rings=all('.rings circle');

// Both tracks follow one route, half a lane to either side of it. The route is a list of
// corners. At each, the inner track turns more tightly, so the two stay parallel.
function beside(points,side){
 const unit=(a,b)=>{const x=b[0]-a[0],y=b[1]-a[1],d=Math.hypot(x,y);return [x/d,y/d]};
 return points.map((p,i)=>{
  const before=unit(...(i?[points[i-1],p]:[p,points[1]])),after=unit(...(points[i+1]?[p,points[i+1]]:[points[i-1],p]));
  const turn=before[0]*after[1]-before[1]*after[0],reach=side*LANE/2/(1+before[0]*after[0]+before[1]*after[1]);
  return [p[0]+(before[1]+after[1])*reach,p[1]-(before[0]+after[0])*reach,turn*side>0?1:0]
 })
}
// Across the page when there is room, straight down it when there is not.
function layout(width){
 if(width>=540){
  const top=46,right=width-168,rows=[136,218,300,382];
  return {height:416,hub:[222,top],from:[[20,top],[20,152]],stops:rows.map(y=>[right,y]),
   routes:[[[20,top],[right,top],[right,rows[3]]],[[20,152],[66,152],[172,top],[right,top],[right,rows[3]]]]}
 }
 const rows=[232,290,348,406],x=24,agents=x+120;
 return {height:430,hub:[x,164],from:[[x,24],[agents,24]],stops:rows.map(y=>[x,y]),
  routes:[[[x,24],[x,rows[3]]],[[agents,24],[agents,44],[x,agents-x+44],[x,rows[3]]]]}
}
let plan,round=0;
const put=(el,[x,y])=>el.style.cssText='left:'+x+'px;top:'+y+'px';
function lay(){
 const width=stage.clientWidth;
 plan=layout(width);
 journey.classList.toggle('across',width>=540);
 stage.style.height=plan.height+'px';svg.setAttribute('viewBox','0 0 '+width+' '+plan.height);
 plan.from.forEach((at,i)=>put(nodes.senders[i],at));put(nodes.hub,plan.hub);
 plan.stops.forEach((at,i)=>{put(nodes.places[i],at);rings[i].setAttribute('cx',at[0]);rings[i].setAttribute('cy',at[1])});
 const line=points=>'<path d="'+track(points,LANE)+'"/>';
 const pairs=plan.routes.map(points=>[beside(points,1),beside(points,-1).reverse()]);
 svg.querySelector('.rest').innerHTML=pairs.flat().map(line).join('');
 svg.querySelector('.lit').innerHTML=pairs.flat().map(line).join('');
 const paths=all('.lit path');
 plan.trips=pairs.map((_,i)=>{
  const [out,back]=paths.slice(i*2,i*2+2),long=out.getTotalLength(),home=back.getTotalLength();
  let hub=0,near=1e9;
  for(let at=0;at<long;at+=2){const p=out.getPointAtLength(at),d=Math.hypot(p.x-plan.hub[0],p.y-plan.hub[1]);if(d<near){near=d;hub=at}}
  const up=plan.stops.map(([,y])=>plan.stops.at(-1)[1]-y);
  return {out,back,long,home,hub,at:up.map(d=>long-d),from:up}
 })
}

const part=(t,from,to)=>Math.min(1,Math.max(0,(t-from)/(to-from)));
const ease=x=>x*x*(3-2*x),mix=(a,b,x)=>a+(b-a)*x;
function write(el,html){if(el.shown!==html){el.shown=html;el.innerHTML=html}}
// Everything on the map at one moment.
function show(t){
 const trip=plan.trips[round%2],other=plan.trips[(round+1)%2];
 const sent=ease(part(t,.8,2.7)),down=ease(part(t,5.5,7.1)),on=ease(part(t,12,13)),home=ease(part(t,16.5,18.6));
 const first=part(t,7.5,10.9)*PART,rest=PART+part(t,13.1,15.8)*(1-PART);
 const out=on?mix(trip.at[1],trip.at[2],on):down?mix(trip.hub,trip.at[1],down):sent*trip.hub;
 const back=mix(trip.from[2],trip.home,home),fade=1-part(t,END-.5,END);
 const path=home?trip.back:trip.out,p=path.getPointAtLength(home?back:out);
 ball.setAttribute('transform','translate('+p.x+' '+p.y+')');
 // It leaves the sender, and is out of sight while a stop has it.
 ball.style.opacity=t<.3?part(t,0,.3):t>18.6?1-part(t,18.6,18.9):1;
 // What the stopped plan had done goes along to the next stop.
 const holding=t>=11.5&&t<13.1;
 carried.style.opacity=holding?1:0;carried.style.strokeDasharray=PART+' 1';
 trip.out.style.strokeDasharray=out+' '+trip.long;
 trip.back.style.strokeDasharray='0 '+trip.from[2]+' '+(back-trip.from[2])+' '+trip.home;
 trip.out.style.opacity=fade;trip.back.style.opacity=home?fade:0;
 other.out.style.opacity=other.back.style.opacity=0;

 const ends=t>=11.2,over=t>=END-.3;
 const states=[['At limit','unchecked'],ends?['At limit','unchecked']:t>=7.4?['Answering','live']:['Ready','live'],t>=15.8?['Answered','live']:t>=13.1?['Answering','live']:['Ready','live'],['Ready','live']];
 nodes.places.forEach((el,i)=>{
  const known=t>=3.7+i*.38&&!over;
  write(el.querySelector('.status'),known?connectionLabel(states[i][0],'disc-'+states[i][1]):'');
  el.classList.toggle('out',known&&states[i][0]==='At limit');
  const amount=over?0:i===1&&!ends?first:i===2&&t>=13.1?rest:0;
  rings[i].style.strokeDasharray=amount+' 1';rings[i].style.opacity=amount?1:0
 });
 nodes.hub.classList.toggle('busy',t>=3.5&&t<5.3);
 nodes.senders.forEach((el,i)=>write(el.querySelector('.status'),i===round%2&&t>=18.6&&!over?connectionLabel('Answered','disc-live'):''))
}

const items=[...list.children].map((li,i)=>{
 const title=li.querySelector('strong').textContent.replace(':',''),text=document.createElement('p'),button=document.createElement('button');
 li.querySelector('strong').remove();text.innerHTML=li.innerHTML.trim();
 button.type='button';button.dataset.step=i;button.innerHTML=title+'<i></i>';
 li.replaceChildren(button,text);
 return {li,button,bar:button.lastElementChild}
});
list.setAttribute('role','list');
const toggle=document.createElement('button');
toggle.type='button';toggle.className='toggle';journey.append(toggle);
// `until` is where the clock stops by itself: after one step, when someone picks it.
let t=0,until=Infinity,playing=!calm.matches,visible=false,last=0,frame=0;
function draw(){
 show(t);
 const now=cues.findLastIndex(cue=>t>=cue);
 items.forEach(({li,button,bar},i)=>{
  li.classList.toggle('now',i===now);
  if(i===now)button.setAttribute('aria-current','step');else button.removeAttribute('aria-current');
  bar.style.transform='scaleX('+(i===now?part(t,cues[i],cues[i+1]):0)+')'
 })
}
function tick(time){
 frame=0;
 if(!playing||!visible)return;
 t+=Math.min(.1,(time-(last||time))/1000);last=time;
 if(t>=until){t=until;play(false)}
 else if(t>=END){t=0;round++}
 draw();
 if(playing)frame=requestAnimationFrame(tick)
}
function wake(){last=0;if(playing&&visible&&!frame)frame=requestAnimationFrame(tick)}
function play(on){
 playing=on;
 toggle.setAttribute('aria-label',on?'Pause':'Play');
 toggle.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(on?'M7 5h3.5v14H7zM13.5 5H17v14h-3.5z':'M8 4.5v15l12-7.5z')+'"/></svg>';
 wake()
}
list.addEventListener('click',e=>{
 const button=e.target.closest('[data-step]');
 if(!button)return;
 const i=+button.dataset.step;
 until=cues[i+1]-(i===4?.6:.01);t=calm.matches?until:cues[i];
 draw();play(!calm.matches)
});
toggle.addEventListener('click',()=>{until=Infinity;play(!playing)});
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;wake()},{threshold:.3}).observe(stage);

journey.classList.add('ready');toggle.hidden=calm.matches;
let laid=0;
new ResizeObserver(()=>{if(stage.clientWidth!==laid){laid=stage.clientWidth;lay();draw()}}).observe(stage);
if(calm.matches)t=cues[3]-.01;
lay();draw();play(playing);

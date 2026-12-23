// The docs' picture of the whole system: you talk to an agent, and the agent gets its answers
// from a route. A message goes out on one track and its answer comes back on the other. Then
// the route changes and the agent does not. The steps under it are a plain list until this
// turns them into buttons. Everything shown is worked out from one clock, so any step can be
// shown at once.
const journey=document.getElementById('journey'),stage=journey.querySelector('.system'),list=journey.querySelector('ol');
const calm=matchMedia('(prefers-reduced-motion:reduce)');
const LANE=11,CHAT=lineColors.silver;
const glyph=d=>'<span class="roundel"><svg viewBox="0 0 24 24" class="glyph"><path d="'+d+'"/></svg></span>';
const people=[
 {name:'You',icon:glyph('M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1')},
 {name:'Your agent',icon:glyph('M12 3v4M6 7h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3ZM8.5 12v2m7-2v2')}
];
// Each time around, the agent moves to the other route.
const lines=[
 {name:'Everyday',color:'blue',stops:[['claude','Claude plan','Claude Opus 5.6'],['openai','Codex plan','GPT 6.3 Astra'],['openai','OpenAI key','GPT 6.3 Astra'],['zo','Zo credit','Claude Opus 5.6']]},
 {name:'Big refactors',color:'red',stops:[['openai','Codex plan','GPT 6.3 Astra'],['claude','Claude plan','Claude Fable 5.2'],['claude','Anthropic key','Claude Fable 5.2'],['zo','Zo credit','GPT 6.3 Astra']]}
];
// Where each stop goes when the third is moved to the top.
const moved=[1,2,0,3];
// When each step starts, in seconds, and when the last one ends.
const cues=[0,2.9,7,11.2,16.4,21,28],END=cues.at(-1),PART=.55;

const node=(cls,icon='',name='')=>'<div class="'+cls+'"><span class="mark">'+icon+'</span><span class="label"><strong>'+name+'</strong><span class="status"></span></span></div>';
stage.innerHTML='<svg><g class="rest"></g><g class="fresh"></g><g class="sent"></g><g class="came"></g><g class="rings"></g><g class="ball"><circle class="done" r="13" pathLength="1"/><circle class="dot" r="7.5"/></g></svg>'+
 people.map(x=>node('person',x.icon,x.name)).join('')+node('hub')+lines[0].stops.map(()=>node('place')).join('');
const svg=stage.querySelector('svg'),ball=svg.querySelector('.ball'),carried=svg.querySelector('.done'),all=q=>[...stage.querySelectorAll(q)];
const nodes={people:all('.person'),hub:stage.querySelector('.hub'),places:all('.place')};
svg.querySelector('.rings').innerHTML=lines[0].stops.map(()=>'<circle r="26" pathLength="1"/>').join('');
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
  const top=46,right=width-168,rows=[136,218,300,382],across=x=>Math.round(20+(right-20)*x);
  return {height:416,people:[[20,top],[across(.33),top]],hub:[across(.69),top],stops:rows.map(y=>[right,y]),route:[[20,top],[right,top],[right,rows[3]]]}
 }
 const rows=[258,316,374,432],x=24;
 return {height:456,people:[[x,24],[x,100]],hub:[x,184],stops:rows.map(y=>[x,y]),route:[[x,24],[x,rows[3]]]}
}
let plan,round=0;
const put=(el,[x,y])=>{el.style.left=x+'px';el.style.top=y+'px'};
function lay(){
 const width=stage.clientWidth;
 plan=layout(width);
 journey.classList.toggle('across',width>=540);
 stage.style.height=plan.height+'px';svg.setAttribute('viewBox','0 0 '+width+' '+plan.height);
 plan.people.forEach((at,i)=>put(nodes.people[i],at));put(nodes.hub,plan.hub);
 plan.stops.forEach((at,i)=>{rings[i].setAttribute('cx',at[0]);rings[i].setAttribute('cy',at[1])});
 // The route in its own color, with your chat with the agent drawn over the first part.
 const [out,back]=[beside(plan.route,1),beside(plan.route,-1).reverse()].map(points=>track(points,LANE));
 const pair=d=>'<path class="line" d="'+d+'"/><path class="chat" stroke="'+CHAT+'" d="'+d+'"/>';
 svg.querySelector('.rest').innerHTML=pair(out)+pair(back);
 svg.querySelector('.fresh').innerHTML='<path d="'+out+'"/><path d="'+back+'"/>';
 svg.querySelector('.sent').innerHTML=pair(out);svg.querySelector('.came').innerHTML=pair(back);
 const draw=group=>all('.'+group+' path'),far=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
 plan.rest=draw('rest');plan.fresh=draw('fresh');plan.sent=draw('sent');plan.came=draw('came');
 plan.long=plan.sent[0].getTotalLength();plan.home=plan.came[0].getTotalLength();
 plan.chat=far(...plan.people);plan.start=far(plan.people[0],plan.hub);
 plan.up=plan.stops.map(([,y])=>plan.stops.at(-1)[1]-y);plan.at=plan.up.map(d=>plan.long-d);
 dash(plan.rest[1],0,plan.chat,plan.long);dash(plan.rest[3],plan.home-plan.chat,plan.home,plan.home)
}
// Draws only the part of a path between two distances along it.
function dash(path,from,to,long){path.style.strokeDasharray='0 '+from+' '+Math.max(0,to-from)+' '+long}

const part=(t,from,to)=>Math.min(1,Math.max(0,(t-from)/(to-from)));
const ease=x=>x*x*(3-2*x),mix=(a,b,x)=>a+(b-a)*x;
function write(el,html){if(el.shown!==html){el.shown=html;el.innerHTML=html}}
const badge=line=>lineBadge(line.name,line.color);
// Everything on the map at one moment.
function show(t){
 const {long,home,chat,start,at,up,sent,came,rest,fresh}=plan;
 const line=lines[round%2],next=lines[(round+1)%2];
 const ask=ease(part(t,.7,2)),call=ease(part(t,3.1,4.1)),down=ease(part(t,7.1,8.5)),on=ease(part(t,12.2,13.2));
 const reply=ease(part(t,16.6,18)),tell=ease(part(t,18.6,19.7));
 const first=part(t,8.8,11.1)*PART,last=PART+part(t,13.3,16)*(1-PART);
 const out=on?mix(at[1],at[2],on):down?mix(start,at[1],down):call?mix(chat,start,call):ask*chat;
 const back=tell?mix(home-chat,home,tell):mix(up[2],home-chat,reply),fade=1-part(t,20.4,20.9);
 const p=reply?came[0].getPointAtLength(back):sent[0].getPointAtLength(out);
 ball.setAttribute('transform','translate('+p.x+' '+p.y+')');
 // It leaves you, and is out of sight while a stop has it.
 ball.style.opacity=t<.3?part(t,0,.3):1-part(t,19.7,20);
 // What the stopped plan had done goes along to the next stop.
 carried.style.opacity=t>=11.7&&t<13.3?1:0;carried.style.strokeDasharray=PART+' 1';
 dash(sent[0],0,out,long);dash(sent[1],0,Math.min(out,chat),long);
 dash(came[0],up[2],back,home);dash(came[1],home-chat,Math.max(back,home-chat),home);
 svg.querySelector('.sent').style.opacity=fade;svg.querySelector('.came').style.opacity=reply?fade:0;

 // The last step: a stop moves up, then the agent moves to the other route.
 const shift=ease(part(t,21.8,23)),wipe=mix(chat,long+30,ease(part(t,24.1,26.2))),past=d=>t>=24.1&&wipe>=d,done=t>=26.2;
 stage.style.setProperty('--line',lineColors[line.color]);stage.style.setProperty('--next',lineColors[next.color]);
 svg.classList.toggle('changed',done);
 dash(fresh[0],chat,wipe,long);dash(fresh[1],home-wipe,home-chat,home);
 svg.querySelector('.fresh').style.opacity=t<24.1?0:1-part(t,26.4,27.2);
 // Whatever the new line reaches fades out as the old thing and in as the new one.
 const turn=d=>t<24.1||done?1:Math.min(1,Math.abs(wipe-d)/26);

 // The others make way one at a time, as it passes them.
 const lane=i=>mix(plan.stops[i][1],plan.stops[moved[i]][1],i===0?ease(part(shift,.5,1)):i===1?ease(part(shift,0,.5)):shift),risen=lane(2);
 const ends=t>=11.4,over=t>=20.4;
 const states=[['At limit','unchecked'],ends?['At limit','unchecked']:t>=8.6?['Answering','live']:['Ready','live'],t>=16?['Answered','live']:t>=13.3?['Answering','live']:['Ready','live'],['Ready','live']];
 nodes.places.forEach((el,i)=>{
  const slot=shift<1?i:moved[i],swapped=past(at[slot]),[mark,name,model]=swapped?next.stops[slot]:line.stops[i];
  const known=t>=4.5+i*.38&&!over,y=lane(i),held=i===2&&t>=21.4&&t<23.2;
  put(el,[plan.stops[i][0],y]);el.style.opacity=turn(at[slot]);
  write(el.querySelector('.mark'),roundel(mark,''));write(el.querySelector('strong'),name);
  write(el.querySelector('.status'),known?connectionLabel(states[i][0],'disc-'+states[i][1]):model);
  el.classList.toggle('out',known&&states[i][0]==='At limit');el.classList.toggle('held',held);
  el.querySelector('.label').style.opacity=shift>0&&shift<1&&!held?part(Math.abs(y-risen),16,50):'';
  const amount=over?0:i===1&&!ends?first:i===2&&t>=13.3?last:0;
  rings[i].style.strokeDasharray=amount+' 1';rings[i].style.opacity=amount?1:0
 });
 const route=past(start)?next:line;
 write(nodes.hub.querySelector('.mark'),badge(route));write(nodes.hub.querySelector('strong'),route.name);
 write(nodes.hub.querySelector('.status'),'Subway route');
 nodes.hub.style.opacity=turn(start);
 nodes.hub.classList.toggle('busy',t>=4.2&&t<6.2);
 nodes.people[1].classList.toggle('busy',t>=2&&t<3.2||t>=17.9&&t<18.8);
 nodes.people[0].classList.toggle('busy',t>=19.7&&t<20.5)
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
 until=cues[i+1]-(i===4?.7:.01);t=calm.matches?until:cues[i];
 draw();play(!calm.matches)
});
toggle.addEventListener('click',()=>{until=Infinity;play(!playing)});
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;wake()},{threshold:.3}).observe(stage);

journey.classList.add('ready');toggle.hidden=calm.matches;
let laid=0;
new ResizeObserver(()=>{if(stage.clientWidth!==laid){laid=stage.clientWidth;lay();draw()}}).observe(stage);
if(calm.matches)t=cues[4]-.01;
lay();draw();play(playing);

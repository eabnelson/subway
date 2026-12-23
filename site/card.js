// Draws one moment of the link preview: seek(seconds). The video is LENGTH seconds long and
// ends where it starts, and its first frame is the still picture. The routes and the rules
// are the front page's own, from ride.js.
const SCENE=4,SETTLED=3.3,STEP=.36;
// Each scene is a route, one of its messages and what the pointer does before it is sent.
// What is switched off stays off in the next scene, and the last one turns it all on again.
const scenes=[
 {route:routes[0],message:2,flips:[['macbook',1.15]]},
 {route:routes[1],message:0,flips:[['claude',1.15]]},
 {route:routes[2],message:0,flips:[],lift:{from:2,to:0,start:1.05,end:1.6}},
 {route:routes[3],message:0,flips:[['claude',1],['macbook',1.5]]}
];
const shared=['macbook','claude'];
const LENGTH=SCENE*scenes.length;
const clamp=v=>Math.max(0,Math.min(1,v)),part=(t,from,to)=>clamp((t-from)/(to-from));
const out=v=>1-(1-v)**3,both=v=>v<.5?4*v**3:1-(2-2*v)**3/2;
const map=document.getElementById('map'),side=document.getElementById('side');
const bubble='<span class="roundel sent"><svg viewBox="0 0 24 24"><path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/></svg></span>';
let tracks=[];

function drawTracks(){
 // The page's diagram, drawn taller than the picture so the lines spread across it.
 const w=innerWidth,h=w*.93,top=(h-innerHeight)*.44;
 map.setAttribute('viewBox','0 '+top+' '+w+' '+innerHeight);
 // Where each trunk is in its run when the video starts, picked for a colorful still.
 const starts=[.13,.71,.93,.53,.31,.81,.43,.06];
 tracks=subwayDiagram(w,h,w).flatMap((trunk,i)=>trunk.lines.map(points=>{
  const path=document.createElementNS('http://www.w3.org/2000/svg','path');
  path.setAttribute('d',track(points,trunk.lane));path.setAttribute('pathLength',100);
  path.setAttribute('stroke',lineColors[trunk.color]);path.setAttribute('stroke-width',trackWidth(trunk.lane));
  map.append(path);
  return {path,start:starts[i],back:i%2?-1:1}
 }))
}
// What is off at each point of a scene: [seconds, Set], oldest first.
{
 let down=new Set();
 for(const scene of scenes){
  scene.states=[[-Infinity,down]];
  for(const [id,at] of scene.flips){down=new Set(down);if(!down.delete(id))down.add(id);scene.states.push([at,down])}
  const {lift,route}=scene,order=[...route.stops];
  if(lift)order.splice(lift.to,0,...order.splice(lift.from,1));
  scene.order=order;scene.down=down;scene.answer=ride(order,down).answer;
  scene.send=(lift?lift.end:scene.flips.at(-1)[1])+.35
 }
}
const stateAt=(scene,t)=>scene.states.findLast(([at])=>t>=at);
const place=s=>{const x=things[s.needs[0]];return x.kind==='machine'?x:{name:'Zo Cloud',icon:'cloud'}};
const switches=document.querySelector('.switches'),pointer=document.getElementById('pointer');
function drawScenes(){
 switches.innerHTML=shared.map(id=>{const x=things[id];return '<div><span>'+(x.kind==='machine'?device(x.icon):roundel(x.icon,''))+'</span><div><strong>'+esc(x.name)+'</strong><span></span></div></div>'}).join('');
 side.innerHTML=scenes.map(({route,message})=>{
  const color=lineColors[route.color];
  return '<div class="scene" style="--line:'+color+';--on-line:'+letterInk(color)+'"><div class="rail"></div><div class="trip"><i></i></div>'+
   '<div class="row">'+lineBadge(route.name,route.color)+'<span class="name">'+esc(route.name)+'</span></div>'+
   '<div class="row">'+bubble+'<strong>'+esc(route.messages[message])+'</strong></div>'+
   route.stops.map(x=>{const via=things[x.needs.at(-1)],on=place(x);return '<div class="row stop">'+roundel(x.mark,x.model)+'<div class="about"><div class="named"><strong>'+esc(x.model)+'</strong><span class="state"></span></div><span class="stopMeta"><span>'+roundel(via.icon,'')+esc(via.name)+'</span><span>'+device(on.icon)+esc(on.name)+'</span></span></div></div>'}).join('')+'</div>'
 }).join('')
}
// The switches stay put while the routes change.
function drawSwitches(scene,t){
 shared.forEach((id,i)=>{
  const box=switches.children[i],flip=scene.flips.find(([x])=>x===id),at=flip?flip[1]:-9;
  const off=stateAt(scene,t)[1].has(id),since=t<at?1:part(t,at,at+.2),v=off?since:1-since,{kind}=things[id];
  box.firstChild.style.filter='grayscale('+v+') brightness('+(1-.4*v)+')';
  box.querySelector('strong').style.opacity=1-.4*v;
  box.lastChild.lastChild.innerHTML=off?connectionLabel(downReasons[kind],'disc-'+(stopDiscs[downReasons[kind]]||'offline')):connectionLabel(kind==='machine'?'Online':'Ready','disc-live');
  box.lastChild.lastChild.style.opacity=since;
  box.style.transform='scale('+(1-.05*Math.sin(Math.PI*part(t,at-.1,at+.18)))+')'
 })
}
// The pointer glides in, does its work and fades. Places are measured from the panel.
function drawPointer(box,scene,t){
 const from=at=>{let x=0,y=0;for(let e=at;e&&e.tagName!=='MAIN';e=e.offsetParent){x+=e.offsetLeft;y+=e.offsetTop}return [x,y]};
 const {lift}=scene,points=scene.flips.map(([id,at])=>{const e=switches.children[shared.indexOf(id)],[x,y]=from(e);return [at,x+e.offsetWidth*.8,y+e.offsetHeight*.62]});
 if(lift){
  const rows=box.querySelectorAll('.stop'),[x,y]=from(rows[lift.from]),top=from(rows[lift.to])[1];
  points.push([lift.start,x+330,y+34],[lift.end,x+330,top+34])
 }
 const [first,last]=[points[0],points.at(-1)];
 let [,x,y]=[0,first[1]+70,first[2]+120];
 let before=first[0]-.6;
 for(const [at,px,py] of points){const v=both(part(t,before,at-(lift?0:.06)));x+=(px-x)*v;y+=(py-y)*v;before=at}
 pointer.style.opacity=part(t,first[0]-.55,first[0]-.35)*(1-part(t,last[0]+.25,last[0]+.5));
 pointer.style.transform='translate('+x+'px,'+y+'px)'
}
function drawScene(box,scene,t){
 // t runs from 0 to SCENE, then a little longer while the next route arrives.
 const leaving=part(t,SCENE,SCENE+.3),shown=t>=0&&leaving<1;
 box.style.display=shown?'':'none';
 if(!shown)return;
 box.style.opacity=1-leaving;box.style.transform='translateY('+(-14*out(leaving))+'px)';
 const rows=[...box.querySelectorAll('.row')],middle=i=>rows[i].offsetTop+rows[i].offsetHeight/2,{lift,answer,send,order}=scene;
 // How far each row has been carried from where it began.
 const carried=rows.map(()=>0);
 if(lift){
  const height=rows[3].offsetTop-rows[2].offsetTop,by=both(part(t,lift.start,lift.end))*(lift.to-lift.from);
  carried[lift.from+2]=by*height;
  for(let i=lift.to;i<lift.from;i++)carried[i+2]=height*both(clamp(-by-(lift.from-i)+1));
  const row=rows[lift.from+2],held=part(t,lift.start-.12,lift.start)*(1-part(t,lift.end,lift.end+.2));
  row.classList.toggle('lifted',held>0);row.style.setProperty('--lift',held)
 }
 rows.forEach((row,i)=>{
  const v=out(part(t,.1+i*.045,.5+i*.045));
  row.style.opacity=v;row.style.transform='translateY('+(18*(1-v)+carried[i])+'px)'
 });
 const rail=box.querySelector('.rail'),trip=box.querySelector('.trip');
 rail.style.top=middle(1)+'px';rail.style.height=(middle(rows.length-1)-middle(1))*out(part(t,.25,.75))+'px';
 let at=middle(1),reached=0;
 for(let i=0;i<=answer;i++){
  const v=both(part(t,send+i*STEP,send+.28+i*STEP));
  at+=(middle(i+2)-middle(i+1))*v;if(v>=.9)reached=i+1
 }
 trip.style.top=middle(1)+'px';trip.style.height=at-middle(1)+'px';
 trip.firstChild.style.opacity=part(t,send-.05,send+.03)*(reached>answer?0:1);
 // Before the pointer lets go of a stop, the old order counts.
 const {stops}=scene.route,moved=lift?lift.end:9e9,came=send+answer*STEP+.25;
 const look=when=>{
  const down=stateAt(scene,when)[1],now=when>=moved?order:stops,{answer:next}=ride(now,down);
  return stops.map(s=>({why:ride([s],down).skipped[0]?.reason||'',next:now.indexOf(s)===next}))
 };
 const times=[...scene.states.slice(1).map(x=>x[0]),moved].filter(x=>x<=t),last=times.at(-1)??-9,is=look(t),was=look(last-.001);
 stops.forEach((s,i)=>{
  const row=rows[i+2],icon=row.querySelector('.roundel'),state=row.querySelector('.state'),since=part(t,last,last+.22),{why,next}=is[i];
  const dim=(was[i].why?1-since:0)+(why?since:0),chosen=s===order[answer]&&t>=came,ring=part(t,came,came+.2);
  icon.style.filter=dim?'grayscale('+dim+') brightness('+(1-.4*dim)+')':'';
  icon.style.boxShadow=chosen?'0 0 0 '+4.5*ring+'px #17181b,0 0 0 '+9*ring+'px var(--ink)':'';
  icon.style.transform='scale('+(chosen?1+.13*Math.sin(Math.PI*part(t,came,came+.34)):1)+')';
  for(const words of row.querySelectorAll('strong,.stopMeta'))words.style.opacity=1-.42*dim;
  state.innerHTML=stopStatus(why,next);
  state.style.opacity=why===was[i].why&&next===was[i].next?1:since
 })
}
function seek(seconds){
 const now=seconds%LENGTH;
 for(const {path,start,back} of tracks){
  const v=(now/LENGTH+start)%1;
  path.style.strokeDashoffset=back*(101-202*v)
 }
 scenes.forEach((scene,i)=>{
  let t=now+SETTLED-i*SCENE;
  if(t<0)t+=LENGTH;
  if(t>=LENGTH)t-=LENGTH;
  drawScene(side.children[i],scene,t);
  if(t>=0&&t<SCENE){drawSwitches(scene,t);drawPointer(side.children[i],scene,t)}
 })
}
function drawDocs(){
 document.body.className='docs';switches.remove();pointer.remove();document.getElementById('line').textContent='Docs';
 side.innerHTML='<div class="stations">'+['Quick start','Set up with an agent','Routes and stops','Share with your agents','Machines'].map(name=>'<div class="row"><i></i><strong>'+name+'</strong></div>').join('')+'</div>';
 scenes.length=0
}
drawTracks();
document.getElementById('line').innerHTML='Set up custom<br>routes your<br>agents can share';
if(location.hash==='#docs')drawDocs();else drawScenes();
seek(0);

// Draws one moment of the link preview: seek(seconds). The video is LENGTH seconds long and
// ends where it starts, and its first frame is the still picture.
const SCENE=3.25,SETTLED=2.15;
const stop=(mark,model,by,on,place,state,via=mark)=>({mark,model,by,on,place,state,via});
const scenes=[
 {name:'Everyday',color:'blue',text:'Fix the failing checkout test',stops:[
  stop('claude','Claude Opus 5.6','Claude','macbook','laptop','Offline'),
  stop('claude','Claude Opus 5.6','Claude','cloud','cloud',''),
  stop('openai','GPT 6.3 Astra','OpenAI API','Zo Cloud','cloud','')]},
 {name:'Big refactors',color:'red',text:'Split up the billing service',stops:[
  stop('claude','Claude Fable 5.2','Claude','studio','studio','At limit'),
  stop('openai','GPT 6.3 Astra','Codex','studio','studio',''),
  stop('claude','Claude Opus 5.6','Zo','Zo Cloud','cloud','','zo')]},
 {name:'Overnight agents',color:'purple',text:'Review today’s pull requests',stops:[
  stop('openai','GPT 6.3 Astra','Codex','cloud','cloud',''),
  stop('claude','Claude Opus 5.6','Claude','cloud','cloud',''),
  stop('openrouter','Kimi K3.1 Pro','OpenRouter','Zo Cloud','cloud','')]},
 {name:'Quick answers',color:'yellow',text:'Translate this to Spanish',stops:[
  stop('gemini','Gemini Helium','Gemini','macbook','laptop','Offline'),
  stop('claude','Claude Haiku 5.5','Claude','macbook','laptop','Offline'),
  stop('openai','GPT 6 Luna','OpenAI API','Zo Cloud','cloud','')]}
];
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
function drawScenes(){
 side.innerHTML=scenes.map(s=>{
  const color=lineColors[s.color];
  return '<div class="scene" style="--line:'+color+';--on-line:'+letterInk(color)+'"><div class="rail"></div><div class="trip"><i></i></div>'+
   '<div class="row">'+lineBadge(s.name,s.color)+'<span class="name">'+esc(s.name)+'</span></div>'+
   '<div class="row">'+bubble+'<strong>'+esc(s.text)+'</strong></div>'+
   s.stops.map(x=>'<div class="row stop">'+roundel(x.mark,x.model)+'<div class="about"><div class="named"><strong>'+esc(x.model)+'</strong><span class="state"></span></div><span class="stopMeta"><span>'+roundel(x.via,'')+esc(x.by)+'</span><span>'+device(x.place)+esc(x.on)+'</span></span></div></div>').join('')+'</div>'
 }).join('')
}
function drawScene(box,scene,t){
 // t runs from 0 to SCENE, then a little longer while the next route arrives.
 const leaving=part(t,SCENE,SCENE+.3),shown=t>=0&&leaving<1;
 box.style.display=shown?'':'none';
 if(!shown)return;
 box.style.opacity=1-leaving;box.style.transform='translateY('+(-14*out(leaving))+'px)';
 const rows=[...box.querySelectorAll('.row')],middle=i=>rows[i].offsetTop+rows[i].offsetHeight/2;
 rows.forEach((row,i)=>{
  const v=out(part(t,.16+i*.055,.62+i*.055));
  row.style.opacity=v;row.style.transform='translateY('+(18*(1-v))+'px)'
 });
 const rail=box.querySelector('.rail'),trip=box.querySelector('.trip');
 rail.style.top=middle(1)+'px';rail.style.height=(middle(4)-middle(1))*out(part(t,.3,.85))+'px';
 const answer=scene.stops.findIndex(s=>!s.state);
 let at=middle(1),reached=0;
 for(let i=0;i<=answer;i++){
  const v=both(part(t,.85+i*.36,1.13+i*.36));
  at+=(middle(i+2)-middle(i+1))*v;if(v>=.9)reached=i+1
 }
 trip.style.top=middle(1)+'px';trip.style.height=at-middle(1)+'px';
 trip.firstChild.style.opacity=part(t,.8,.88)*(reached>answer?0:1);
 scene.stops.forEach((s,i)=>{
  const row=rows[i+2],came=.85+i*.36+.25,since=part(t,came,came+.2),chosen=i===answer,passed=i<answer&&t>=came;
  const icon=row.firstChild,state=row.querySelector('.state'),pop=chosen&&t>=came?1+.13*Math.sin(Math.PI*part(t,came,came+.34)):1;
  icon.style.filter=passed?'grayscale('+since+') brightness('+(1-.4*since)+')':'';
  icon.style.boxShadow=chosen&&t>=came?'0 0 0 '+4.5*since+'px #17181b,0 0 0 '+9*since+'px var(--ink)':'';
  icon.style.transform='scale('+pop+')';
  for(const words of row.querySelectorAll('strong,.stopMeta'))words.style.opacity=passed?1-.42*since:1;
  const settled=.85+answer*.36+.25,label=i<=answer?t>=came:t>=settled+.1;
  state.innerHTML=label?stopStatus(s.state,chosen):'';
  state.style.opacity=i<=answer?since:part(t,settled+.1,settled+.35)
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
  drawScene(side.children[i],scene,t)
 })
}
function drawDocs(){
 document.body.className='docs';document.getElementById('line').textContent='Docs';
 side.innerHTML='<div class="stations">'+['Quick start','Set up with an agent','Routes and stops','Share with your agents','Machines'].map(name=>'<div class="row"><i></i><strong>'+name+'</strong></div>').join('')+'</div>';
 scenes.length=0
}
drawTracks();
document.getElementById('line').innerHTML='Set up custom<br>routes your<br>agents can share';
if(location.hash==='#docs')drawDocs();else drawScenes();
seek(0);

// The front page example: four routes that share the same machines, plans and keys, and
// switches for those. It plays by itself until a visitor uses it. ride.js holds the rules.
const box=document.getElementById('example'),frame=document.getElementById('demo');
const still=matchMedia('(prefers-reduced-motion:reduce)'),wide=matchMedia('(min-width:800px)');
const wait=ms=>new Promise(done=>setTimeout(done,ms));
// What is down each time around while the example plays by itself.
const outages=[['macbook'],['macbook','claude'],[],['codex','gemini'],['macbook','studio','openai','anthropic'],['claude','codex']];
const chevron=way=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(way<0?'M5 15l7-7 7 7':'M5 9l7 7 7-7')+'"/></svg>';
const icon=x=>x.kind==='machine'?device(x.icon):roundel(x.icon,'');
const placeOf=stop=>things[stop.needs[0]].kind==='machine'?things[stop.needs[0]]:{name:'Zo Cloud',icon:'cloud'};
const nameOf=stop=>stop.model+(things[stop.needs[0]].kind==='machine'?' on ':' through ')+things[stop.needs[0]].name;
const list=parts=>parts.length<3?parts.join(' and '):parts.slice(0,-1).join(', ')+' and '+parts.at(-1);

const down=new Set();
let theirs=false,visible=true,seen=()=>{};

box.innerHTML='<div class="supply" role="group" aria-labelledby="supply-title"><div class="between"><h3 id="supply-title">Turn things on or off</h3><button type="button" class="link" data-reset>Reset</button></div><div class="switches">'+
 Object.entries(things).map(([id,x])=>'<button type="button" role="switch" data-thing="'+id+'" aria-label="'+esc(x.name+({plan:' plan',credit:' credit'}[x.kind]||''))+'"><span class="icon" aria-hidden="true">'+icon(x)+'</span><strong>'+esc(x.name)+'</strong><span aria-hidden="true"></span></button>').join('')+'</div></div>'+
 routes.map((r,i)=>'<div class="card"><label class="routeName"><input type="radio" name="route" value="'+i+'">'+lineBadge(r.name,r.color).replace('<span','<span aria-hidden="true"')+'<strong>'+esc(r.name)+'</strong></label>'+
  '<div class="track" style="--line:'+lineColors[r.color]+';--on-line:'+letterInk(lineColors[r.color])+'"><div class="trip"></div><div class="dot"></div><div class="route"><div class="flow">'+
  '<span class="roundel sent"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/></svg></span>'+
  '<strong class="text"></strong><button type="button" class="primary" data-send>Send</button></div><ol role="list" aria-label="'+esc(r.name)+' stops, in order"></ol></div></div>'+
  '<p class="outcome" role="status" aria-live="off"><strong></strong><span></span></p></div>').join('');
const switches=box.querySelector('.switches');
// Each route on the page: its own order, message and trip.
const lines=[...box.querySelectorAll('.card')].map((card,i)=>({route:routes[i],card,rail:card.querySelector('.track'),ol:card.querySelector('ol'),text:card.querySelector('.text'),result:card.querySelector('.outcome'),delay:i*260,at:0,run:0}));
let now=lines[0];
const rows=line=>[...line.ol.children];
const outcome=line=>ride(line.order,down);

function fresh(line){
 line.order=[...line.route.stops];line.turn=0;line.sent=false;
 line.text.textContent=line.route.messages[0];
 line.ol.replaceChildren(...line.order.map(stop=>{
  const row=document.createElement('li'),via=things[stop.needs.at(-1)],place=placeOf(stop);
  row.className='flow';row.stop=stop;
  row.innerHTML='<span aria-hidden="true">'+roundel(stop.mark,'')+'</span><div class="about"><div class="named"><strong>'+esc(stop.model)+'</strong><span></span></div><span class="stopMeta"><span><span aria-hidden="true">'+roundel(via.icon,'')+'</span>'+esc(via.name)+'</span><span>'+device(place.icon)+esc(place.name)+'</span></span></div>'+
   '<div class="moves"><button type="button" data-move="-1" aria-label="Move '+esc(nameOf(stop))+' up">'+chevron(-1)+'</button><button type="button" data-move="1" aria-label="Move '+esc(nameOf(stop))+' down">'+chevron(1)+'</button></div>';
  return row
 }));
 rest(line)
}
// Every stop's status as Subway sees it now. A ring marks the stop that has answered.
function mark(line,answered=false){
 const {answer,skipped}=outcome(line),last=line.order.length-1;
 rows(line).forEach((row,i)=>{
  const why=skipped.find(x=>x.at===i)||ride([row.stop],down).skipped[0];
  row.classList.toggle('out',!!why);
  row.classList.toggle('chosen',answered&&i===answer);
  row.querySelector('.named').lastElementChild.outerHTML=stopStatus(why?.reason,i===answer);
  row.querySelector('[data-move="-1"]').disabled=!i;
  row.querySelector('[data-move="1"]').disabled=i===last
 })
}
// The switches are shared, so one change can move messages on every route.
function supply(){
 for(const button of switches.children){
  const id=button.dataset.thing,out=down.has(id),{kind}=things[id];
  button.setAttribute('aria-checked',!out);
  button.lastElementChild.innerHTML=connectionLabel(out?downReasons[kind]:kind==='machine'?'Online':'Ready','disc-'+(out?stopDiscs[downReasons[kind]]||'offline':'live'))
 }
 lines.forEach(rest)
}
function reach(line,to,ms){
 const {rail}=line,middle=row=>row.offsetTop+row.offsetHeight/2,flows=rail.querySelectorAll('.flow'),top=middle(flows[0]),far=middle(flows[line.at=to])-top;
 rail.style.setProperty('--top',top+'px');rail.style.setProperty('--far',far);rail.style.setProperty('--ride',ms+'ms')
}
function say(line,strong,rest=''){line.result.children[0].textContent=strong;line.result.children[1].textContent=rest}
const because=skipped=>list([...new Set(skipped.map(x=>x.cause))].map(id=>things[id].name+' is '+{machine:'offline',plan:'at its limit',key:'at its limit',credit:'out of credit'}[things[id].kind]));
// Something changed, so the message goes back to the start.
function rest(line){
 line.run++;line.busy=false;reach(line,0,0);mark(line);
 const {answer,skipped}=outcome(line);
 if(answer<0)say(line,'No stop is available.',because(skipped)+'.');
 else say(line,'Next stop: '+nameOf(line.order[answer])+'.',skipped.length?because(skipped)+'.':'')
}
function arrive(line){
 const {answer,skipped,again}=outcome(line),stops=line.order;
 line.run++;line.busy=false;reach(line,answer<0?stops.length:answer+1,still.matches?0:200);mark(line,true);
 if(answer<0)say(line,'No stop is available.',because(skipped)+'.'+(again.length?' Subway asked '+list(again.map(i=>placeOf(stops[i]).name))+' once more first.':''));
 else say(line,nameOf(stops[answer])+' answered.',skipped.length?'Skipped '+skipped.length+(skipped.length>1?' stops: ':' stop: ')+because(skipped)+'.':'It was the first stop, and it was ready.')
}
async function send(line,delay=0){
 const {answer}=outcome(line),{messages}=line.route,end=answer<0?line.order.length:answer+1,mine=++line.run;
 if(line.sent)line.turn=(line.turn+1)%messages.length;
 line.sent=line.busy=true;
 line.text.textContent=messages[line.turn];say(line,'');reach(line,0,0);mark(line);
 if(!still.matches){
  line.text.animate([{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:280,delay,fill:'backwards',easing:'ease-out'});
  await wait(500+delay);
  for(let i=1;i<=end;i++){
   if(mine!==line.run)return;
   reach(line,i,420);
   await wait(i<end?700:420)
  }
  if(mine!==line.run)return
 }
 arrive(line)
}
// The selected route has the Send button and arrows. A small screen shows only that one.
function pick(line){
 now=line;
 for(const x of lines){
  x.card.classList.toggle('selected',x===line);
  x.result.setAttribute('aria-live',theirs&&x===line?'polite':'off')
 }
 // Only a small screen leaves out what this route doesn't use.
 for(const button of switches.children)button.classList.toggle('spare',!line.route.stops.some(stop=>stop.needs.includes(button.dataset.thing)));
 line.card.querySelector('input').checked=true;
 reach(line,line.at,0)
}
// Move a stop, and let the others slide out of its way.
function move(line,row,to,dragged){
 const before=rows(line).map(x=>[x,x.offsetTop]),{order}=line,from=order.indexOf(row.stop);
 order.splice(to,0,...order.splice(from,1));
 line.ol.insertBefore(row,rows(line)[to>from?to+1:to]||null);
 if(!still.matches)for(const [x,top] of before){
  const by=top-x.offsetTop;
  if(by&&x!==dragged)x.animate([{transform:'translateY('+by+'px)'},{transform:'none'}],{duration:180,easing:'ease-out'})
 }
 rest(line)
}

// From the first touch, click or key press, the example belongs to the visitor.
function take(){
 if(theirs)return;
 theirs=true;
 for(const line of lines)if(line.busy)arrive(line);
 // What is showing now was not their doing, so only what follows is read out.
 setTimeout(()=>now.result.setAttribute('aria-live','polite'))
}
const lineAt=x=>lines.find(line=>line.card.contains(x));
box.addEventListener('pointerdown',take);
box.addEventListener('focusin',take);
box.addEventListener('change',e=>{if(e.target.name==='route')pick(lines[e.target.value])});
box.addEventListener('click',e=>{
 take();
 const button=e.target.closest('button'),line=lineAt(e.target);
 if(line&&line!==now)pick(line);
 if(!button)return;
 const {thing,move:by}=button.dataset;
 if(thing){if(!down.delete(thing))down.add(thing);supply()}
 else if('send' in button.dataset)send(line);
 else if('reset' in button.dataset){down.clear();lines.forEach(fresh);supply()}
 else{
  const row=button.closest('li'),to=line.order.indexOf(row.stop)+ +by;
  move(line,row,to);
  say(line,'Moved to stop '+(to+1)+' of '+line.order.length+'.',line.result.firstChild.textContent);
  (button.disabled?row.querySelector('.moves button:enabled'):button).focus()
 }
});

// Drag with a mouse or pen. On a touch screen a drag scrolls the page, so the arrows move stops.
for(const line of lines)line.ol.addEventListener('pointerdown',e=>{
 const {ol}=line,row=e.target.closest('li');
 if(!row||e.button||e.pointerType==='touch'||e.target.closest('button'))return;
 let start=e.clientY,moved=false;
 const drag=e=>{
  if(!moved&&Math.abs(e.clientY-start)<5)return;
  // The list holds the pointer, because a row lets go of it when it moves in the page.
  if(!moved){moved=true;if(line!==now)pick(line);ol.setPointerCapture(e.pointerId);row.classList.add('dragged')}
  const all=rows(line),i=all.indexOf(row),by=e.clientY-start,next=all[i+Math.sign(by)];
  if(next&&Math.abs(by)>next.offsetHeight/2){
   const top=row.offsetTop;
   move(line,row,i+Math.sign(by),row);start+=row.offsetTop-top
  }
  row.style.transform='translateY('+(e.clientY-start)+'px)'
 };
 const drop=()=>{
  for(const [type,does] of events)ol.removeEventListener(type,does);
  row.classList.remove('dragged');row.style.transform=''
 };
 const events=[['pointermove',drag],['pointerup',drop],['pointercancel',drop],['lostpointercapture',drop]];
 for(const [type,does] of events)ol.addEventListener(type,does)
});

async function play(){
 for(let round=0;;round++){
  // Nothing changes under a pointer that is about to click, or out of sight.
  while(!theirs&&(!visible||box.matches(':hover')))await(visible?wait(200):new Promise(done=>seen=done));
  if(theirs||still.matches)return;
  if(round&&!wide.matches){
   box.classList.add('changing');await wait(240);box.classList.remove('changing');
   if(theirs)return;
   pick(lines[round%lines.length])
  }
  down.clear();outages[round%outages.length].forEach(id=>down.add(id));supply();
  await wait(900);
  if(theirs)return;
  await Promise.all(lines.map(line=>send(line,wide.matches?line.delay:0)));
  await wait(3200);
  if(theirs)return
 }
}
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)seen()}).observe(box);
addEventListener('resize',()=>lines.forEach(line=>reach(line,line.at,0)));
lines.forEach(fresh);pick(now);supply();
// With reduced motion, one finished trip on each route stays put until someone sends another.
if(still.matches){down.add('macbook');supply();lines.forEach(line=>{line.sent=true;arrive(line)})}else play();

// The dashboard reports its height, so it never needs its own scroll bar.
addEventListener('message',e=>{
 const height=e.source===frame.contentWindow&&e.data?.subway?.height;
 if(height)frame.style.height=height+2+'px'
});

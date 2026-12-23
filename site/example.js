// The front page example: a route to send messages down, and switches for the machines, plans
// and keys it uses. It plays by itself until a visitor uses it. ride.js holds the rules.
const box=document.getElementById('example'),frame=document.getElementById('demo');
const still=matchMedia('(prefers-reduced-motion:reduce)');
const wait=ms=>new Promise(done=>setTimeout(done,ms));
// What goes wrong each time around while the example plays by itself.
const scenes=[[0,'macbook'],[0,'macbook','claude'],[1,'claude'],[1,'studio','anthropic'],[2,'codex'],[2,'cloud'],[3,'macbook'],[3,'macbook','openai']];
const chevron=way=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(way<0?'M5 15l7-7 7 7':'M5 9l7 7 7-7')+'"/></svg>';
const icon=x=>x.kind==='machine'?device(x.icon):roundel(x.icon,'');
const placeOf=stop=>things[stop.needs[0]].kind==='machine'?things[stop.needs[0]]:{name:'Zo Cloud',icon:'cloud'};
const nameOf=stop=>stop.model+(things[stop.needs[0]].kind==='machine'?' on ':' through ')+things[stop.needs[0]].name;
const list=parts=>parts.length<3?parts.join(' and '):parts.slice(0,-1).join(', ')+' and '+parts.at(-1);

const down=new Set();
let now=0,orders,turns,sent=false,run=0,at=0,theirs=false,busy=false,visible=true,seen=()=>{};
const fresh=()=>{orders=routes.map(r=>[...r.stops]);turns=routes.map(()=>0);down.clear()};
const outcome=()=>ride(orders[now],down);

box.innerHTML='<fieldset class="routePicker"><legend class="unseen">Route</legend>'+
 routes.map((r,i)=>'<label><input type="radio" name="route" value="'+i+'"'+(i?'':' checked')+'>'+lineBadge(r.name,r.color).replace('<span','<span aria-hidden="true"')+'<strong>'+esc(r.name)+'</strong></label>').join('')+'</fieldset>'+
 '<div class="track"><div class="trip"></div><div class="dot"></div><div class="route"><div class="flow">'+
 '<span class="roundel sent"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/></svg></span>'+
 '<strong class="text"></strong><button type="button" class="primary" data-send>Send</button></div><ol role="list" aria-label="Stops, in order"></ol></div></div>'+
 '<p class="outcome" role="status" aria-live="off"><strong></strong><span></span></p>'+
 '<div class="supply" role="group" aria-labelledby="supply-title"><div class="between"><h3 id="supply-title">Turn things on or off</h3><button type="button" class="link" data-reset>Reset</button></div><div class="switches"></div></div>';
const [rail,ol,switches,text,result]=['.track','ol','.switches','.text','.outcome'].map(x=>box.querySelector(x));
const rows=()=>[...ol.children];

// A new route: its color, stops and switches.
function draw(){
 const route=routes[now],color=lineColors[route.color];
 rail.style.setProperty('--line',color);rail.style.setProperty('--on-line',letterInk(color));
 ol.replaceChildren(...orders[now].map(stop=>{
  const row=document.createElement('li'),via=things[stop.needs.at(-1)],place=placeOf(stop);
  row.className='flow';row.stop=stop;
  row.innerHTML='<span aria-hidden="true">'+roundel(stop.mark,'')+'</span><div class="about"><div class="named"><strong>'+esc(stop.model)+'</strong><span></span></div><span class="stopMeta"><span><span aria-hidden="true">'+roundel(via.icon,'')+'</span>'+esc(via.name)+'</span><span>'+device(place.icon)+esc(place.name)+'</span></span></div>'+
   '<div class="moves"><button type="button" data-move="-1" aria-label="Move '+esc(nameOf(stop))+' up">'+chevron(-1)+'</button><button type="button" data-move="1" aria-label="Move '+esc(nameOf(stop))+' down">'+chevron(1)+'</button></div>';
  return row
 }));
 const used=Object.keys(things).filter(id=>route.stops.some(stop=>stop.needs.includes(id)));
 switches.innerHTML=used.map(id=>'<button type="button" role="switch" data-thing="'+id+'" aria-label="'+esc(things[id].name+({plan:' plan',credit:' credit'}[things[id].kind]||''))+'"><span class="icon" aria-hidden="true">'+icon(things[id])+'</span><strong>'+esc(things[id].name)+'</strong><span aria-hidden="true"></span></button>').join('');
 text.textContent=route.messages[turns[now]];
 rest()
}
// Every stop's status as Subway sees it now. A ring marks the stop that has answered.
function mark(answered=false){
 const {answer,skipped}=outcome(),last=orders[now].length-1;
 rows().forEach((row,i)=>{
  const why=skipped.find(x=>x.at===i)||ride([row.stop],down).skipped[0];
  row.classList.toggle('out',!!why);
  row.classList.toggle('chosen',answered&&i===answer);
  row.querySelector('.named').lastElementChild.outerHTML=stopStatus(why?.reason,i===answer);
  row.querySelector('[data-move="-1"]').disabled=!i;
  row.querySelector('[data-move="1"]').disabled=i===last
 });
 for(const button of switches.children){
  const id=button.dataset.thing,out=down.has(id),{kind}=things[id];
  button.setAttribute('aria-checked',!out);
  button.lastElementChild.innerHTML=connectionLabel(out?downReasons[kind]:kind==='machine'?'Online':'Ready','disc-'+(out?stopDiscs[downReasons[kind]]||'offline':'live'))
 }
}
function reach(to,ms){
 const middle=row=>row.offsetTop+row.offsetHeight/2,flows=rail.querySelectorAll('.flow'),top=middle(flows[0]),far=middle(flows[at=to])-top;
 rail.style.setProperty('--top',top+'px');rail.style.setProperty('--far',far);rail.style.setProperty('--ride',ms+'ms')
}
function say(strong,rest=''){result.children[0].textContent=strong;result.children[1].textContent=rest}
const because=skipped=>list([...new Set(skipped.map(x=>x.cause))].map(id=>things[id].name+' is '+{machine:'offline',plan:'at its limit',key:'at its limit',credit:'out of credit'}[things[id].kind]));
// Something changed, so the message goes back to the start.
function rest(){
 run++;busy=false;reach(0,0);mark();
 const {answer,skipped}=outcome();
 if(answer<0)say('No stop is available.',because(skipped)+'.');
 else say('Next stop: '+nameOf(orders[now][answer])+'.',skipped.length?because(skipped)+'.':'')
}
function arrive(){
 const {answer,skipped,again}=outcome(),stops=orders[now];
 run++;busy=false;reach(answer<0?stops.length:answer+1,still.matches?0:200);mark(true);
 if(answer<0)say('No stop is available.',because(skipped)+'.'+(again.length?' Subway asked '+list(again.map(i=>placeOf(stops[i]).name))+' once more first.':''));
 else say(nameOf(stops[answer])+' answered.',skipped.length?'Skipped '+skipped.length+(skipped.length>1?' stops: ':' stop: ')+because(skipped)+'.':'It was the first stop, and it was ready.')
}
async function send(){
 const {answer}=outcome(),{messages}=routes[now],end=answer<0?orders[now].length:answer+1,mine=++run;
 if(sent)turns[now]=(turns[now]+1)%messages.length;
 sent=busy=true;
 text.textContent=messages[turns[now]];say('');reach(0,0);mark();
 if(!still.matches){
  text.animate([{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:280,easing:'ease-out'});
  await wait(500);
  for(let i=1;i<=end;i++){
   if(mine!==run)return;
   reach(i,420);
   await wait(i<end?700:420)
  }
  if(mine!==run)return
 }
 arrive()
}
function pick(route){now=route;sent=false;box.querySelectorAll('[name=route]')[route].checked=true;draw()}
function flip(id){if(!down.delete(id))down.add(id);rest()}
// Move a stop, and let the others slide out of its way.
function move(row,to,dragged){
 const before=rows().map(x=>[x,x.offsetTop]),order=orders[now],from=order.indexOf(row.stop);
 order.splice(to,0,...order.splice(from,1));
 ol.insertBefore(row,rows()[to>from?to+1:to]||null);
 if(!still.matches)for(const [x,top] of before){
  const by=top-x.offsetTop;
  if(by&&x!==dragged)x.animate([{transform:'translateY('+by+'px)'},{transform:'none'}],{duration:180,easing:'ease-out'})
 }
 rest()
}

// From the first touch, click or key press, the example belongs to the visitor.
function take(){
 if(theirs)return;
 theirs=true;
 if(busy)arrive();
 // What is showing now was not their doing, so only what follows is read out.
 setTimeout(()=>result.setAttribute('aria-live','polite'))
}
box.addEventListener('pointerdown',take);
box.addEventListener('focusin',take);
box.addEventListener('change',e=>{if(e.target.name==='route')pick(+e.target.value)});
box.addEventListener('click',e=>{
 const button=e.target.closest('button');
 if(!button)return;
 take();
 const {thing,move:by}=button.dataset;
 if(thing)flip(thing);
 else if('send' in button.dataset)send();
 else if('reset' in button.dataset){fresh();pick(now)}
 else{
  const row=button.closest('li'),to=orders[now].indexOf(row.stop)+ +by;
  move(row,to);
  say('Moved to stop '+(to+1)+' of '+orders[now].length+'.',result.firstChild.textContent);
  (button.disabled?row.querySelector('.moves button:enabled'):button).focus()
 }
});
// Drag with a mouse or pen. On a touch screen a drag scrolls the page, so the arrows move stops.
ol.addEventListener('pointerdown',e=>{
 const row=e.target.closest('li');
 if(!row||e.button||e.pointerType==='touch'||e.target.closest('button'))return;
 let start=e.clientY,moved=false;
 const drag=e=>{
  if(!moved&&Math.abs(e.clientY-start)<5)return;
  // The list holds the pointer, because a row lets go of it when it moves in the page.
  if(!moved){moved=true;ol.setPointerCapture(e.pointerId);row.classList.add('dragged')}
  const all=rows(),i=all.indexOf(row),by=e.clientY-start,next=all[i+Math.sign(by)];
  if(next&&Math.abs(by)>next.offsetHeight/2){
   const top=row.offsetTop;
   move(row,i+Math.sign(by),row);start+=row.offsetTop-top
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
 for(let i=0;;i++){
  const [route,...out]=scenes[i%scenes.length];
  // Nothing changes under a pointer that is about to click, or out of sight.
  while(!theirs&&(!visible||box.matches(':hover')))await(visible?wait(200):new Promise(done=>seen=done));
  if(theirs||still.matches)return;
  if(route!==now){
   box.classList.add('changing');await wait(240);box.classList.remove('changing');
   if(theirs)return;
   down.clear();pick(route)
  }
  await wait(900);
  if(theirs)return;
  down.clear();out.forEach(id=>down.add(id));rest();
  await wait(900);
  if(theirs)return;
  await send();
  await wait(3200);
  if(theirs)return
 }
}
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)seen()}).observe(box);
addEventListener('resize',()=>reach(at,0));
fresh();draw();
// With reduced motion, one finished trip stays put until someone sends another.
if(still.matches){down.add('macbook');sent=true;arrive()}else play();

// The dashboard reports its height, so it never needs its own scroll bar.
addEventListener('message',e=>{
 const height=e.source===frame.contentWindow&&e.data?.subway?.height;
 if(height)frame.style.height=height+2+'px'
});

// The looping examples: four routes share the same plans, keys and machines. When
// something goes down, each message moves to the first stop on its route that can answer.
const stop=(mark,model,by,on,place,needs,via)=>({mark,model,by,on,place,needs,via:via||mark});
const routes=[
 {name:'Everyday',color:'blue',stops:[
  stop('claude','Claude Opus 5.6','Claude','macbook','laptop',['macbook','claude']),
  stop('openai','GPT 6.3 Astra','Codex','macbook','laptop',['macbook','codex']),
  stop('claude','Claude Opus 5.6','Claude','cloud','cloud',['claude']),
  stop('openai','GPT 6.3 Astra','OpenAI API','Zo Cloud','cloud',['openai'])],
  messages:['Add a test for refunds','Open a pull request','Fix the failing checkout test','Tidy up the README','Explain this error','Rename the config file']},
 {name:'Big refactors',color:'red',stops:[
  stop('claude','Claude Fable 5.2','Claude','studio','studio',['studio','claude']),
  stop('openai','GPT 6.3 Astra','Codex','studio','studio',['studio','codex']),
  stop('claude','Claude Fable 5.2','Anthropic API','Zo Cloud','cloud',['anthropic']),
  stop('claude','Claude Opus 5.6','Zo','Zo Cloud','cloud',[],'zo')],
  messages:['Split up the billing service','Move the tests to match','Remove the old billing code','Merge the two user tables','Replace the date library','Break up the settings page']},
 {name:'Overnight agents',color:'purple',stops:[
  stop('openai','GPT 6.3 Astra','Codex','cloud','cloud',['codex']),
  stop('claude','Claude Opus 5.6','Claude','cloud','cloud',['claude']),
  stop('openrouter','Kimi K3.1 Pro','OpenRouter','Zo Cloud','cloud',[]),
  stop('openai','GPT 6.3 Astra','Zo','Zo Cloud','cloud',[],'zo')],
  messages:['Review today’s pull requests','Summarize the error logs','Update the changelog','Look for unused code','Check for slow queries','Sort the new bug reports']},
 {name:'Quick answers',color:'yellow',stops:[
  stop('gemini','Gemini Helium','Gemini','macbook','laptop',['macbook','gemini']),
  stop('claude','Claude Haiku 5.5','Claude','macbook','laptop',['macbook','claude']),
  stop('openai','GPT 6 Luna','OpenAI API','Zo Cloud','cloud',['openai']),
  stop('gemini','Gemini Helium','Zo','Zo Cloud','cloud',[],'zo')],
  messages:['Translate this to Spanish','Suggest a function name','What does this regex do?','Shorten this sentence','Write a commit message','Convert this to JSON']}
];
// What is down each time around. The messages above follow the same order.
const outages=[
 {macbook:'Offline'},
 {macbook:'Offline',claude:'At limit'},
 {},
 {codex:'At limit',gemini:'At limit'},
 {macbook:'Offline',studio:'Offline',openai:'At limit',anthropic:'At limit'},
 {claude:'At limit',codex:'At limit'}
];
const box=document.getElementById('example'),frame=document.getElementById('demo');
const still=matchMedia('(prefers-reduced-motion:reduce)'),wide=matchMedia('(min-width:800px)');
const wait=ms=>new Promise(done=>setTimeout(done,ms));
const message='<span class="roundel sent"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/></svg></span>';
let visible=true,seen=()=>{},run=0;

function draw(card,route){
 const color=lineColors[route.color];
 card.innerHTML='<div class="routeName">'+lineBadge(route.name,route.color)+'<strong>'+esc(route.name)+'</strong></div>'+
  '<div class="track" style="--line:'+color+';--on-line:'+letterInk(color)+'"><div class="trip"></div><div class="route">'+
  '<div class="flow">'+message+'<strong class="text"></strong></div>'+
  route.stops.map(s=>'<div class="flow">'+roundel(s.mark,s.model)+'<div class="about"><div class="named"><strong>'+esc(s.model)+'</strong><span></span></div><span class="stopMeta"><span>'+roundel(s.via,'')+esc(s.by)+'</span><span>'+device(s.place)+esc(s.on)+'</span></span></div></div>').join('')+
  '</div></div>'
}
function reach(card,i,ms){
 const rows=card.querySelectorAll('.flow'),middle=row=>row.offsetTop+row.offsetHeight/2,trip=card.querySelector('.trip');
 trip.style.transitionDuration=ms+'ms';
 trip.style.top=middle(rows[0])+'px';
 trip.style.height=middle(rows[i])-middle(rows[0])+'px'
}
function mark(card,reasons,chosen){
 card.querySelectorAll('.flow').forEach((row,i)=>{
  if(!i)return;
  row.classList.toggle('out',!!reasons[i-1]);
  row.classList.toggle('chosen',i-1===chosen);
  row.querySelector('.named').lastElementChild.outerHTML=stopStatus(reasons[i-1],i-1===chosen)
 })
}
async function send(card,route,turn,delay){
 const reasons=route.stops.map(s=>outages[turn][s.needs.find(need=>outages[turn][need])]||''),answer=reasons.indexOf('');
 const line=card.querySelector('.text');
 reach(card,0,0);mark(card,reasons,-1);
 line.textContent=route.messages[turn];
 if(!still.matches){
  line.animate([{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:280,delay,fill:'backwards',easing:'ease-out'});
  await wait(1000+delay);
  for(let i=0;i<=answer;i++){reach(card,i+1,420);await wait(i<answer?760:420)}
 }else reach(card,answer+1,0);
 mark(card,reasons,answer)
}
async function loop(){
 const mine=++run,cards=[...Array(wide.matches?4:1)].map(()=>document.createElement('div'));
 box.replaceChildren(...cards);
 // Four at once, or one at a time on a small screen.
 for(let round=0;mine===run;round++){
  const turn=round%outages.length;
  if(!visible)await new Promise(done=>seen=done);
  if(cards.length>1){if(!round)cards.forEach((card,i)=>draw(card,routes[i]))}
  else{
   if(round&&!still.matches){box.classList.add('changing');await wait(260)}
   if(mine!==run)return;
   draw(cards[0],routes[round%routes.length]);box.classList.remove('changing')
  }
  await Promise.all(cards.map((card,i)=>send(card,routes[cards.length>1?i:round%routes.length],turn,i*260)));
  // With reduced motion, one example stays put.
  if(still.matches)return;
  await wait(2600)
 }
}
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)seen()}).observe(box);
for(const query of [wide,still])query.addEventListener('change',loop);
loop();

// The dashboard reports its height, so it never needs its own scroll bar.
addEventListener('message',e=>{
 const height=e.source===frame.contentWindow&&e.data?.subway?.height;
 if(height)frame.style.height=height+2+'px'
});

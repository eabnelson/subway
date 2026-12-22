// The looping example: a message tries each stop in order and goes to the first
// one that can answer.
const stop=(mark,model,by,on,place,via)=>({mark,model,by,on,place,via:via||mark});
const routes={
 everyday:{name:'Everyday',color:'blue',stops:[
  stop('claude','Claude Opus','Claude','macbook','laptop'),
  stop('openai','GPT 6.3 Astra','Codex','macbook','laptop'),
  stop('claude','Claude Opus','Claude','cloud','cloud'),
  stop('openai','GPT 6.3 Astra','OpenAI API','Zo Cloud','cloud')]},
 refactors:{name:'Big refactors',color:'red',stops:[
  stop('claude','Claude Fable','Claude','studio','studio'),
  stop('openai','GPT 6.3 Astra','Codex','studio','studio'),
  stop('claude','Claude Fable 5.2','Anthropic API','Zo Cloud','cloud'),
  stop('claude','Claude Opus 5.6','Zo','Zo Cloud','cloud','zo')]},
 overnight:{name:'Overnight agents',color:'purple',stops:[
  stop('openai','GPT 6.3 Astra','Codex','cloud','cloud'),
  stop('claude','Claude Opus','Claude','cloud','cloud'),
  stop('openrouter','Kimi K3.1 Pro','OpenRouter','Zo Cloud','cloud'),
  stop('openai','GPT 6.3 Astra','Zo','Zo Cloud','cloud','zo')]}
};
// What is wrong with each stop, in order. The first empty one answers.
const examples=[
 ['everyday','Fix the failing checkout test',['','','','']],
 ['everyday','Add a test for refunds',['Offline','Offline','','']],
 ['everyday','Open a pull request',['Offline','Offline','At limit','']],
 ['refactors','Split up the billing service',['At limit','','','']],
 ['refactors','Update the tests to match',['Offline','Offline','','']],
 ['refactors','Remove the old billing code',['Offline','Offline','Out of credit','']],
 ['overnight','Review today’s pull requests',['','','','']],
 ['overnight','Summarize the error logs',['At limit','At limit','','']]
];
const box=document.getElementById('example'),frame=document.getElementById('demo');
const still=matchMedia('(prefers-reduced-motion:reduce)');
const wait=ms=>new Promise(done=>setTimeout(done,ms));
const message='<span class="roundel sent"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/></svg></span>';
let shown='',visible=true,seen=()=>{};

function draw(route){
 box.innerHTML='<div class="routeName">'+lineBadge(route.name,route.color)+'<strong>'+esc(route.name)+'</strong></div>'+
  '<div class="track" style="--line:'+lineColors[route.color]+'"><div class="trip"></div><div class="route">'+
  '<div class="flow">'+message+'<span class="grow txt"><strong class="text"></strong></span></div>'+
  route.stops.map(s=>'<div class="flow">'+roundel(s.mark,s.model)+'<span class="grow txt"><strong>'+esc(s.model)+'</strong><span class="stopMeta"><span>'+roundel(s.via,'')+esc(s.by)+'</span><span>'+device(s.place)+esc(s.on)+'</span></span></span><span></span></div>').join('')+
  '</div></div>'
}
function reach(i,ms){
 const rows=box.querySelectorAll('.flow'),middle=row=>row.offsetTop+row.offsetHeight/2,trip=box.querySelector('.trip');
 trip.style.transitionDuration=ms+'ms';
 trip.style.top=middle(rows[0])+'px';
 trip.style.height=middle(rows[i])-middle(rows[0])+'px'
}
function mark(reasons,chosen){
 box.querySelectorAll('.flow').forEach((row,i)=>{
  if(!i)return;
  row.classList.toggle('out',!!reasons[i-1]);
  row.classList.toggle('chosen',i-1===chosen);
  row.lastElementChild.outerHTML=stopStatus(reasons[i-1],i-1===chosen)
 })
}
async function show([id,text,reasons]){
 const moving=!still.matches,answer=reasons.indexOf('');
 if(id!==shown){
  if(shown&&moving){box.classList.add('changing');await wait(260)}
  draw(routes[id]);shown=id;box.classList.remove('changing')
 }
 const line=box.querySelector('.text');
 reach(0,0);mark(reasons,-1);
 line.textContent=text;
 if(moving){
  line.animate([{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:280,easing:'ease-out'});
  await wait(1100);
  for(let i=0;i<=answer;i++){reach(i+1,420);await wait(i<answer?760:420)}
 }else reach(answer+1,0);
 mark(reasons,answer)
}
async function loop(){
 // With reduced motion, one example stays put.
 if(still.matches)return show(examples[1]);
 for(let i=0;;i=(i+1)%examples.length){
  if(!visible)await new Promise(done=>seen=done);
  await show(examples[i]);
  await wait(2400)
 }
}
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(visible)seen()}).observe(box);
loop();

// The dashboard reports its height, so it never needs its own scroll bar.
addEventListener('message',e=>{
 const height=e.source===frame.contentWindow&&e.data?.subway?.height;
 if(height)frame.style.height=height+2+'px'
});

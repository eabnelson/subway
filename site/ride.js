// A scripted chat on a five-stop route. It follows Subway's own rule: every message
// starts at the top and goes to the first stop that can answer.
const stops=[
 {mark:'claude',model:'Claude Opus',by:'Claude',on:'macbook',place:'laptop',name:'Claude on macbook',needs:['macbook','claude']},
 {mark:'openai',model:'GPT 6.3 Astra',by:'Codex',on:'macbook',place:'laptop',name:'Codex on macbook',needs:['macbook']},
 {mark:'claude',model:'Claude Opus',by:'Claude',on:'cloud',place:'cloud',name:'Claude on cloud',needs:['claude']},
 {mark:'openai',model:'GPT 6.3 Astra',by:'OpenAI API',on:'Zo Cloud',place:'cloud',name:'OpenAI API',needs:['key']},
 {mark:'claude',via:'zo',model:'Claude Opus 5.6',by:'Zo',on:'Zo Cloud',place:'cloud',name:'Claude Opus 5.6 on Zo',needs:['zo']}
];
const changes=[
 {id:'macbook',name:'The macbook goes to sleep',why:'Offline'},
 {id:'claude',name:'The Claude plan hits its limit',why:'At limit'},
 {id:'key',name:'The OpenAI key hits its limit',why:'At limit'},
 {id:'zo',name:'Zo credit runs out',why:'Out of credit'}
];
const script=[
 ['The checkout test fails every night at midnight. Any ideas?','It compares today’s date in two time zones, so it breaks when they disagree. Freeze the clock in the test and check the UTC date. Want the change?'],
 ['Yes, but keep it small.','Two lines, both in the test: freeze the clock at 23:59 UTC, and compare against the UTC date. The checkout code stays as it is.'],
 ['Which test was that again?','The checkout test that fails at midnight. The fix is still the frozen clock and the UTC date.'],
 ['Write the commit message.','“Freeze the clock in the midnight checkout test.”']
];
const wait=ms=>new Promise(done=>setTimeout(done,ms));
const at=id=>document.getElementById(id),log=at('log'),send=at('send'),next=at('next');
const out=new Set();
let turn=0,last=null,riding=null;

const why=stop=>changes.find(change=>stop.needs.includes(change.id)&&out.has(change.id))?.why||'';
const firstReady=()=>stops.find(stop=>!why(stop));

function drawStops(){
 const selected=riding||firstReady();
 at('stops').querySelectorAll('.flow').forEach((row,i)=>{
  const reason=why(stops[i]);
  row.classList.toggle('out',!!reason);
  row.lastElementChild.outerHTML=stopStatus(reason,stops[i]===selected)
 })
}
function moveTrain(stop){
 const row=at('stops').querySelectorAll('.flow')[stops.indexOf(stop)],train=at('train');
 train.classList.add('on');
 train.style.transform='translateY('+(row.offsetTop+row.offsetHeight/2-21)+'px)'
}
function say(kind,html){
 const line=document.createElement('div');
 line.className=kind;line.innerHTML=html;
 log.append(line);log.scrollTop=log.scrollHeight;
 return line
}
const byline=stop=>'<span class="by">'+roundel(stop.mark,stop.model)+esc(stop.model+' · '+stop.name.replace(/^.* on Zo$/,'Zo'))+'</span>';
function ready(){
 const over=turn===script.length;
 next.textContent=over?'End of the line.':script[turn][0];
 send.textContent=over?'Ride again':'Send';
 send.disabled=false
}
// The chat opens with one answer already in.
function board(){
 log.replaceChildren();turn=1;last=stops[0];
 say('said',esc(script[0][0]));
 say('reply',byline(last)+'<div>'+esc(script[0][1])+'</div>');
 moveTrain(last);ready()
}
async function ride(){
 send.disabled=true;
 if(turn===script.length){board();return}
 const [question,answer]=script[turn];
 say('said',esc(question));next.textContent='';
 for(;;){
  const stop=firstReady();
  if(!stop){
   say('moved','Every stop is out. '+stops.map(s=>esc(s.name)+': '+why(s).toLowerCase()).join('; ')+'. Put one back in service and send it again.');
   break
  }
  riding=stop;drawStops();
  if(last&&last!==stop)say('moved',(why(last)?esc(last.name)+': '+why(last).toLowerCase()+'. ':'')+'Continuing with '+esc(stop.name)+'.');
  last=stop;moveTrain(stop);
  const reply=say('reply',byline(stop)+'<span class="working">Working</span>');
  // Taking the stop out partway sends the message on to the next one.
  for(let i=0;i<18&&!why(stop);i++)await wait(100);
  if(why(stop)){reply.remove();continue}
  reply.lastElementChild.outerHTML='<div>'+esc(answer)+'</div>';
  log.scrollTop=log.scrollHeight;turn++;
  break
 }
 riding=null;drawStops();ready()
}
at('stops').innerHTML=stops.map(stop=>
 '<div class="flow">'+roundel(stop.mark,stop.model)+'<span class="grow txt"><strong>'+stop.model+'</strong><span class="stopMeta"><span>'+roundel(stop.via||stop.mark,'')+stop.by+'</span><span>'+device(stop.place)+stop.on+'</span></span></span><span></span></div>').join('');
at('changes').innerHTML=changes.map(change=>
 '<button type="button" role="switch" aria-checked="false" data-change="'+change.id+'">'+change.name+'<span class="toggle"></span></button>').join('');
at('changes').addEventListener('click',e=>{
 const button=e.target.closest('[data-change]');
 if(!button)return;
 const id=button.dataset.change;
 out.has(id)?out.delete(id):out.add(id);
 button.setAttribute('aria-checked',out.has(id));
 drawStops()
});
send.addEventListener('click',ride);
drawStops();board();

// The dashboard below reports its height and each task as it is finished.
const frame=at('demo');
addEventListener('message',e=>{
 const news=e.source===frame.contentWindow&&e.data?.subway;
 if(!news)return;
 if(news.height)frame.style.height=news.height+2+'px';
 if(news.done)document.querySelector('[data-task="'+news.done+'"]')?.parentElement.classList.add('done');
 if(news.at!==undefined)scrollTo({top:frame.getBoundingClientRect().top+scrollY+news.at-innerHeight/3,behavior:'smooth'})
});
at('tasks').addEventListener('click',e=>{
 const task=e.target.closest('[data-task]');
 if(task)frame.contentWindow.postMessage({subway:{show:task.dataset.task}},'*')
});
at('copy').addEventListener('click',async e=>{
 const button=e.currentTarget,text=button.previousElementSibling.textContent;
 try{await navigator.clipboard.writeText(text);button.textContent='Copied'}
 catch{getSelection().selectAllChildren(button.previousElementSibling);button.textContent='Selected'}
 setTimeout(()=>button.textContent='Copy',2000)
});

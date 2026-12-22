// A scripted chat on a five-stop route. It follows Subway's own rule: every message
// starts at the top and goes to the first stop that can answer.
const stops=[
 {mark:'claude',model:'Claude Opus',by:'Claude',on:'macbook',place:'laptop',name:'Claude on macbook',needs:['macbook','claude']},
 {mark:'openai',model:'GPT 6.3 Astra',by:'Codex',on:'macbook',place:'laptop',name:'Codex on macbook',needs:['macbook']},
 {mark:'claude',model:'Claude Opus',by:'Claude',on:'cloud',place:'cloud',name:'Claude on cloud',needs:['claude']},
 {mark:'openai',model:'GPT 6.3 Astra',by:'OpenAI API',on:'Zo Cloud',place:'cloud',name:'OpenAI API',needs:['key']},
 {mark:'claude',via:'zo',model:'Claude Opus 5.6',by:'Zo',on:'Zo Cloud',place:'cloud',name:'Claude Opus 5.6 on Zo',needs:['zo']}
];
const switches=[
 {id:'macbook',name:'Macbook',why:'Offline'},
 {id:'claude',name:'Claude plan',why:'At limit'},
 {id:'key',name:'OpenAI key',why:'At limit'},
 {id:'zo',name:'Zo credit',why:'Out of credit'}
];
const script=[
 ['Why does the checkout test fail at midnight?','It compares dates in two time zones.'],
 ['Can you fix it?','Done. It now compares both in UTC.'],
 ['Which test was that?','The checkout test that failed at midnight.'],
 ['Write the commit message.','Compare checkout test dates in UTC']
];
const wait=ms=>new Promise(done=>setTimeout(done,ms));
const at=id=>document.getElementById(id),log=at('log'),send=at('send'),next=at('next');
const off=new Set();
let turn=0,last=null,answering=null;

const why=stop=>switches.find(item=>stop.needs.includes(item.id)&&off.has(item.id))?.why||'';
const firstReady=()=>stops.find(stop=>!why(stop));

function drawStops(){
 const selected=answering||firstReady();
 at('stops').querySelectorAll('.flow').forEach((row,i)=>{
  const reason=why(stops[i]);
  row.classList.toggle('out',!!reason);
  row.lastElementChild.outerHTML=stopStatus(reason,stops[i]===selected)
 })
}
function markCurrent(stop){
 const row=at('stops').querySelectorAll('.flow')[stops.indexOf(stop)],ring=at('current');
 ring.classList.add('on');
 ring.style.transform='translateY('+(row.offsetTop+row.offsetHeight/2-21)+'px)'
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
 next.textContent=over?'':script[turn][0];
 send.textContent=over?'Start over':'Send';
 send.disabled=false
}
// The chat opens with one answer already in.
function restart(){
 log.replaceChildren();turn=1;last=stops[0];
 say('said',esc(script[0][0]));
 say('reply',byline(last)+'<div>'+esc(script[0][1])+'</div>');
 markCurrent(last);ready()
}
async function reply(){
 send.disabled=true;
 if(turn===script.length){restart();return}
 const [question,answer]=script[turn];
 say('said',esc(question));next.textContent='';
 for(;;){
  const stop=firstReady();
  if(!stop){
   say('moved','Nothing is available. Turn something back on.');
   break
  }
  answering=stop;drawStops();
  if(last&&last!==stop)say('moved','Switched to '+esc(stop.name));
  last=stop;markCurrent(stop);
  const line=say('reply',byline(stop)+'<span class="working">Working</span>');
  // Turning the stop off partway sends the message on to the next one.
  for(let i=0;i<18&&!why(stop);i++)await wait(100);
  if(why(stop)){line.remove();continue}
  line.lastElementChild.outerHTML='<div>'+esc(answer)+'</div>';
  log.scrollTop=log.scrollHeight;turn++;
  break
 }
 answering=null;drawStops();ready()
}
at('stops').innerHTML=stops.map(stop=>
 '<div class="flow">'+roundel(stop.mark,stop.model)+'<span class="grow txt"><strong>'+stop.model+'</strong><span class="stopMeta"><span>'+roundel(stop.via||stop.mark,'')+stop.by+'</span><span>'+device(stop.place)+stop.on+'</span></span></span><span></span></div>').join('');
at('switches').innerHTML=switches.map(item=>
 '<button type="button" role="switch" aria-checked="true" data-switch="'+item.id+'">'+item.name+'<span class="toggle"></span></button>').join('');
at('switches').addEventListener('click',e=>{
 const button=e.target.closest('[data-switch]');
 if(!button)return;
 const id=button.dataset.switch;
 off.has(id)?off.delete(id):off.add(id);
 button.setAttribute('aria-checked',!off.has(id));
 drawStops()
});
send.addEventListener('click',reply);
drawStops();restart();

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

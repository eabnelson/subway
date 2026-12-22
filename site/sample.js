// The demo: sample data and an in-page stand-in for Subway's server. Nothing here
// is real and nothing leaves the page. Reloading starts over.
(()=>{
const now=()=>Date.now()/1000|0,start=now(),HOUR=3600,DAY=86400;
const copy=value=>JSON.parse(JSON.stringify(value));
const pause=ms=>new Promise(done=>setTimeout(done,ms));
const embedded=window.parent!==window;

const limits=(short,shortReset,weekly,weeklyReset)=>[
 {label:'5 hours',left:short,reset:start+shortReset*HOUR,group:'main'},
 {label:'Weekly',left:weekly,reset:start+weeklyReset*DAY,group:'main'}
];
const GPT=['gpt-6.3-astra','gpt-6.2-sol','gpt-6.1-terra','gpt-6-luna'];
const CLAUDE=['fable','opus','sonnet','haiku'];
const GEMINI=['gemini-4-neon-high','gemini-4-neon-low','gemini-helium'];
const plan=(account,name,models,windows)=>({signed:true,state:'connected',plan:name,models,windows,account,blocked:false});
const codex=plan('c1','ChatGPT Pro',GPT,limits(71,2.4,58,3.2));
const claude=plan('a1','Max 20x',CLAUDE,limits(46,1.3,37,2.1));
const claudeStudio=plan('a2','Max 5x',CLAUDE,limits(100,4.8,0,1.4));
const gemini=plan('g1','Ultra',GEMINI,limits(88,3.5,91,6.2));
const machines=[
 {name:'macbook',kind:'Connected',hardware:'MacBook Pro',paused:false,providers:{codex,claude,gemini}},
 {name:'studio',kind:'Connected',hardware:'Mac Studio',paused:false,providers:{codex,claude:claudeStudio}},
 {name:'cloud',kind:'Managed',paused:false,providers:{codex,claude}}
];

const usage=rows=>Object.fromEntries(rows.map(([id,cost,requests])=>[id,{cost,requests}]));
const key=(id,name,balance,models,spent)=>({id,name,status:'ok',key:'con_'+id,balance,models,modelUsage:usage(spent),limits:[],retry:null});
const backends=[
 key('openai','OpenAI',213.58,GPT,[['gpt-6.3-astra',86.42,1204],['gpt-6.2-sol',31.18,2210],['gpt-6-luna',2.07,8941]]),
 key('anthropic','Anthropic',160.87,['claude-fable-5-2','claude-opus-5-6','claude-sonnet-5-6','claude-haiku-5-5'],[['claude-opus-5-6',64.9,811],['claude-sonnet-5-6',22.35,1630]]),
 key('openrouter','OpenRouter',41.26,['deepseek/deepseek-v4.1-flash','moonshot/kimi-k3.1-pro','zai/glm-5.3-flash'],[['moonshot/kimi-k3.1-pro',5.92,388],['deepseek/deepseek-v4.1-flash',2.76,5120]])
];
const cloud={backends,balance:112.4,
 modelUsage:usage([['anthropic/claude-opus-5-6',19.55,240],['openai/gpt-6.3-astra',14.2,166],['google/gemini-4-neon',4.31,208],['xai/grok-4.7',3.08,97]]),
 models:['anthropic/claude-fable-5-2','anthropic/claude-opus-5-6','anthropic/claude-sonnet-5-6','google/gemini-4-neon','google/gemini-helium','moonshot/kimi-k3.1-pro','openai/gpt-6-luna','openai/gpt-6.2-sol','openai/gpt-6.3-astra','xai/grok-4.7']};

const sub=(machine,provider,model)=>({source:'subscription',machine,provider,model});
const api=(provider,model)=>({source:'api',provider,model});
const zo=model=>({source:'zo',provider:'Zo',model});
const route=(id,name,color,...stops)=>({id,revision:1,doc:{version:1,name,color,stops}});
const routes=[
 route('everyday','Everyday','blue',sub('macbook','claude','opus'),sub('macbook','codex','gpt-6.3-astra'),sub('cloud','claude','opus'),api('openai','gpt-6.3-astra'),zo('anthropic/claude-opus-5-6')),
 route('refactors','Big refactors','red',sub('studio','claude','fable'),sub('studio','codex','gpt-6.3-astra'),api('anthropic','claude-fable-5-2')),
 route('overnight','Overnight agents','purple',sub('cloud','codex','gpt-6.3-astra'),sub('cloud','claude','opus'),api('openrouter','moonshot/kimi-k3.1-pro'),zo('openai/gpt-6.3-astra')),
 route('quick','Quick answers','yellow',sub('macbook','gemini','gemini-helium'),sub('macbook','claude','haiku'),api('openai','gpt-6-luna'))
];

// The same order of checks as the server.
function reason(stop){
 if(stop.source==='zo')return cloud.models.includes(stop.model)?'':'Unavailable';
 if(stop.source==='api')return backends.find(b=>b.id===stop.provider)?.models.includes(stop.model)?'':'Unavailable';
 const machine=machines.find(m=>m.name===stop.machine),found=machine?.providers[stop.provider];
 if(!machine)return 'Unavailable';
 if(machine.paused)return 'Paused';
 if(!found)return 'Sign-in needed';
 if(found.windows.some(w=>w.left<=0))return 'At limit';
 return found.models.includes(stop.model)?'':'Unavailable'
}
function state(){
 return copy({zo:true,cloudOnline:true,cloud,inventory:[],
  machines:machines.map(m=>({...m,checked:now()-20})),
  routes:routes.map(r=>({...r,reasons:r.doc.stops.map(reason)}))})
}
function current({id,revision}){
 const found=routes.find(r=>r.id===id);
 if(!found||found.revision!==revision)throw Error('This route changed. Reload and try again.');
 return found
}
const tell=message=>embedded&&parent.postMessage({subway:message},'*');
const done=task=>tell({done:task});
let loaded=false;
const operations={
 async state(){await pause(loaded?200:embedded?1500:3500);loaded=true;return state()},
 async color(data){const r=current(data);r.doc.color=data.color;return {revision:++r.revision}},
 async save({id,revision,doc}){
  await pause(350);
  if(revision){const r=current({id,revision});r.doc=copy(doc);r.revision++}
  else{routes.push({id,revision:1,doc:copy(doc)});done('add')}
  return state()
 },
 async delete(data){await pause(250);routes.splice(routes.indexOf(current(data)),1);return state()},
 async pause({name,paused}){
  await pause(250);
  machines.find(m=>m.name===name).paused=paused;
  if(paused&&name==='macbook')done('pause');
  return state()
 },
 async run(data){
  await pause(1400);
  const {stops}=current(data).doc,reasons=stops.map(reason),at=reasons.indexOf('');
  const label=stop=>stop.model.split('/').pop()+(stop.machine?' on '+stop.machine:'');
  if(at<0)throw Error('No stop is available. '+stops.map((s,i)=>label(s)+': '+reasons[i].toLowerCase()).join('; ')+'.');
  const skipped=stops.slice(0,at).map((s,i)=>label(s)+' ('+reasons[i].toLowerCase()+')');
  done('run');
  return {stop:stops[at],skipped:[],text:'This is a sample reply. No model was called.\n\n'+
   (skipped.length?'Skipped '+skipped.join(', ')+', so stop '+(at+1)+' answered.':'The first stop was ready, so it answered.')}
 }
};
window.fetch=async(url,options)=>{
 const {op,...data}=JSON.parse(options.body);
 let body;
 try{body=await operations[op](data)}catch(e){body={error:e.message}}
 return {ok:true,json:async()=>body}
};
if(!embedded)return;

// Inside the landing page, the frame grows with the dashboard, and the page can
// ask it to point at the control a task needs.
document.documentElement.classList.add('embed');
const find=action=>document.querySelector('[data-do="'+action+'"]');
const open=(row,inside)=>{
 if(find(row)?.getAttribute('aria-expanded')==='false')find(row).click();
 return document.querySelector(inside)
};
const targets={
 open:()=>find('profile:0'),
 pause:()=>open('computer:0','.machineInfo [data-do="toggle"]'),
 run:()=>open('profile:0','[data-do="runForm"]'),
 add:()=>find('new')
};
addEventListener('message',e=>{
 const target=targets[e.data?.subway?.show]?.();
 if(!target)return;
 document.querySelector('.beacon')?.classList.remove('beacon');
 target.classList.add('beacon');
 target.focus({preventScroll:true});
 tell({at:target.getBoundingClientRect().top+scrollY})
});
document.addEventListener('click',e=>{
 document.querySelector('.beacon')?.classList.remove('beacon');
 if(e.target.closest('[data-do="profile:0"]'))done('open')
},true);
addEventListener('DOMContentLoaded',()=>{
 const main=document.querySelector('main');
 const measure=()=>{
  const menu=document.getElementById('pickMenu'),loading=document.getElementById('loading');
  if(loading)return;
  tell({height:Math.ceil(Math.max(main.offsetHeight,menu&&!menu.hidden?menu.offsetTop+menu.offsetHeight+16:0))})
 };
 new ResizeObserver(measure).observe(main);
 new MutationObserver(measure).observe(document.body,{subtree:true,attributes:true,attributeFilter:['hidden','style']})
})
})();

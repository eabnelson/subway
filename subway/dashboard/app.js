const $=s=>document.getElementById(s);
const paths={copy:'M9 9h11v12H9zM15 6V3H4v12h2',user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1',plus:'M5 12h14M12 5v14',left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7',arrow:'M4 12h16m-6-6 6 6-6 6',down:'M5 9l7 7 7-7',grip:'M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01',close:'M6 6l12 12M18 6 6 18',check:'M4 12l5 5L20 6',layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',code:'m7 7-5 5 5 5m10-10 5 5-5 5m-3-14-4 18',search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0zM16 16l5 5',server:'M5 3h14q2 0 2 2v4q0 2-2 2H5q-2 0-2-2V5q0-2 2-2zM5 13h14q2 0 2 2v4q0 2-2 2H5q-2 0-2-2v-4q0-2 2-2zM7 7h1m-1 10h1',laptop:'M4 16V6q0-2 2-2h12q2 0 2 2v10M2 17h20l-1 2q-.5 1-2 1H5q-1.5 0-2-1Z',key:'M21 8a6 6 0 0 1-7.5 5.8L11 16H8v3H5v2H2v-5l7.2-7.2A6 6 0 1 1 21 8ZM16 7h.5',bot:'M12 3v4M6 7h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3ZM8.5 12v2m7-2v2M1 13h2m18 0h2',edit:'M4 20l1-5L16 4q1-1 2 0l2 2q1 1 0 2L9 19l-5 1ZM14 6l4 4',pulse:'M2 12h5l3-9 4 18 3-9h5',send:'m3 10 18-7-7 18-3-8-8-3Zm8 3L21 3',ext:'M7 17 18 6M8 6h10v10'};
const ic=(key,cls='')=>'<svg aria-hidden="true" class="'+cls+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[key]+'"/></svg>';
const button=(act,label,cls='',extra='')=>'<button type="button" class="'+cls+'" data-do="'+act+'" '+extra+'>'+label+'</button>';
const iconButton=(act,k,label,disabled=false)=>button(act,ic(k),'icon','aria-label="'+esc(label)+'" title="'+esc(label)+'" '+(disabled?'disabled':''));
const keys=['codex','claude','gemini'];
const spec=[{name:'Codex',tone:'var(--codex)'},{name:'Claude',tone:'var(--orange)'},{name:'Gemini',tone:'var(--blue)'},{name:'OpenAI'},{name:'Anthropic'},{name:'Zo',tone:'var(--ink)'}];
let profiles=[],machines=[],cloud={},connected=false,workspace=false,scenario='normal',draft,idx,busy=false;
const stamp=t=>t?new Date(1000*t).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'unavailable';
const currency=n=>n==null?'—':Number(n)>0&&Number(n)<0.01?'<$0.01':'$'+Number(n).toFixed(2);
const tagId=i=>i.slice(-6);
async function rpc(op,payload={}){
 const result=await fetch('api/router',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,...payload})}).then(async res=>{if(!res.ok)throw Error('Request failed. Check your access.');return res.json()});
 if(result.error)throw Error(result.error);
 return result
}
const routeName=r=>spec[r.id].name+(isKey(r.id)?' API':'');
const routeSource=r=>r.id<3?r.raw.machine:r.id===5?vendorName(vendor(r.model)):spec[r.id].plan;
const via=r=>r.id<3?routeName(r)+' on '+routeSource(r):r.id===5?routeSource(r)+' via Zo':routeName(r)+(spec.filter(p=>p.name===spec[r.id].name&&p.key).length>1?' · '+routeSource(r):'');
// The stop that answered, in the words used on its route.
function stopLabel(raw){
 const stop=profiles.flatMap(p=>p.order).find(r=>JSON.stringify(r.raw)===JSON.stringify(raw));
 return stop?modelTitle(stop)+' · '+via(stop):raw.model
}
const vendor=m=>m.split('/')[0];
const vendorName=v=>({openai:'OpenAI',anthropic:'Anthropic',google:'Google',deepseek:'DeepSeek',moonshot:'Moonshot',xai:'xAI',zai:'Z.ai'})[v]||v;
const brandFor=name=>({openai:0,anthropic:1,google:2,openrouter:'openrouter'})[name.trim().toLowerCase()]??-1;
function receive(data,focus){
 cloud=data.cloud;connected=data.cloudOnline;workspace=data.zo;
 spec.splice(6);
 for(const b of cloud.backends||[])spec.push({...b,brand:brandFor(b.name),plan:'Connection · '+tagId(b.key),tone:'var(--sub)'});
 machines=data.machines.map(m=>({...m,fresh:Date.now()/1000-m.checked<300,on:!m.paused&&Date.now()/1000-m.checked<300,device:machineKind(m),type:m.kind==='Managed'?'Managed cloud':m.hardware||'Computer',clients:keys.map((k,i)=>m.providers[k]?.signed?i:-1).filter(i=>i>=0)}));
 for(const item of data.inventory||[]){
  machines.push({...item,inventory:true,device:machineKind(item),type:item.hardware,on:item.connectivity==='online',providers:{},clients:[]})
 }
 profiles=data.routes.map(({id,revision,doc,reasons})=>({id,revision,doc,name:doc.name,color:doc.color,order:doc.stops.map((raw,j)=>{
  let n=raw.source==='subscription'?keys.indexOf(raw.provider):raw.source==='zo'?5:spec.findIndex((v,k)=>k>=6&&(v.id===raw.provider||v.name===raw.provider));
  if(n<0)n=spec.push({name:'Unavailable',brand:-1,plan:raw.provider,missing:true})-1;
  return {id:n,host:raw.machine?machines.findIndex(m=>m.name===raw.machine):0,model:raw.model,why:reasons[j],raw}
 })}));
 active=profiles.findIndex(p=>p.id===focus);
 if(!machines[computer])computer=-1;
 $('addRoute').disabled=false;
 $('warning').textContent=data.zo&&!connected?'Cloud routes offline. Check the Subway service account.':data.pickerUpdated===false?'Route saved. Check the Subway backend connection in Zo to refresh the picker.':'';
 render()
}
// The dashboard is ready underneath, so fading adds no wait.
function clearLoading(loader,box){
 const timing={duration:600,easing:'ease-out',fill:'forwards'};
 loader.style.cssText='position:absolute;'+box;
 loader.removeAttribute('id');loader.removeAttribute('role');
 loader.animate({opacity:0},timing).onfinish=()=>loader.remove();
 for(const id of ['title-subscriptions','stage'])$(id).animate({opacity:[0,1]},{...timing,fill:'none'})
}
// Use the server's cached state. Avoid keeping an unattended machine awake.
let syncing=false, revision=0, lastRead=0, lastActivity=Date.now(), retryAt=0;
function editing(){return busy || anchor || !$('panel').hidden}
async function syncDashboard(){
 if(syncing || document.hidden || editing())return;
 const version=revision,loader=$('loading');
 syncing=true;
 if(loader){loader.hidden=false;$('warning').textContent=''}
 try{
  const data=await rpc('state');
  if(version!==revision || editing())return;
  const machine=machines[computer]?.name,provider=spec[account]?.id;
  const expanded=[...document.querySelectorAll('.accountRow details[open] strong')].map(el=>el.textContent);
  const focused=document.activeElement;
  const action=$('stage').contains(focused)?focused.dataset.do:null;
  // Measure before the dashboard takes over the layout.
  const box=loader&&['Left','Top','Width','Height'].map(k=>k.toLowerCase()+':'+loader['offset'+k]+'px').join(';');
  receive(data,profiles[active]?.id);
  if(machine && machines[computer]?.name!==machine){
   computer=machines.findIndex(m=>m.name===machine);
   refreshGroup('machines',machineList())
  }
  if(provider && spec[account]?.id!==provider){
   account=spec.findIndex(p=>p.id===provider);
   refreshGroup('providers',providerList())
  }
  for(const detail of document.querySelectorAll('.accountRow details')){
   if(expanded.includes(detail.querySelector('strong').textContent))detail.open=true
  }
  if(action)document.querySelector('[data-do="'+CSS.escape(action)+'"]')?.focus({preventScroll:true});
  lastRead=Date.now();retryAt=0;
  if(loader){clearLoading(loader,box);startBoard()}
 }catch(e){
  if(version!==revision)return;
  if(loader)loader.hidden=true;
  $('warning').textContent='Could not update Subway. Retrying automatically.';
  retryAt=Date.now()+15000
 }finally{syncing=false}
}
function checkDashboard(){
 const now=Date.now();
 if(document.hidden || now-lastActivity>180000)return;
 if(retryAt?now>=retryAt:now-lastRead>=120000)syncDashboard()
}
function resumeDashboard(){
 lastActivity=Date.now();
 if(!document.hidden && lastActivity-lastRead>=30000)syncDashboard()
}
function markFor(i){
 const brand=spec[i]?.brand??i;
 return brand==='openrouter'?brand:['openai','claude','gemini','openai','claude','zo'][brand]||'unknown'
}
function logo(i){
 const brand=spec[i]?.brand??i;
 if(brand<0)return ic('layers','logo');
 const mark=markFor(i);
 const label=brand==='openrouter'?'OpenRouter':['OpenAI','Claude','Gemini','OpenAI','Anthropic','Zo'][brand];
 return roundel(mark,label)
}
const gauge=(s,n=s.left)=>'<div class="gauge" style="--tone:'+s.tone+';--amount:'+n+'%"></div>';
const badge=t=>'<span class="badge">'+t+'</span>';
function machineStatus(m){
 if(m.paused)return connectionLabel('Paused','disc-paused');
 return m.on?connectionLabel('Live','disc-live'):connectionLabel('Offline','disc-offline')
}
function colorButton(name,color,index){
 const label=index===undefined?'Route color':'Change color for '+name;
 const id=index===undefined?'draftColor':'rowColor-'+index;
 return '<button type="button" class="colorPicker" id="'+id+'" data-label="'+esc(label)+'" aria-label="'+esc(label+': '+color)+'" title="Change line color" aria-haspopup="listbox" aria-controls="pickMenu" aria-expanded="false">'+lineBadge(name,color)+'</button>'
}
function group(title,content){
 const id=title.toLowerCase();
 return '<section aria-labelledby="title-'+id+'" class="group" id="items-'+id+'"><h2 class="groupTitle" id="title-'+id+'">'+title+'</h2><div>'+content+'</div></section>'
}
const rows=items=>'<div class="list">'+items.join('')+'</div>';
function chain(p){
 const stops=p.order.map(r=>{
  const label=esc([modelTitle(r),providerName(r),stopPlace(r).name].join(' · '));
  return '<span class="stop" title="'+label+'" aria-label="'+label+'" role="img">'+modelLogo(r)+'</span>'
 });
 return '<span class="chain">'+stops.join('')+'</span>'
}
function profileRow(p,i){
 const body='<span class="space"></span><strong>'+esc(p.name)+'</strong><span class="tail">'+p.order.length+(p.order.length===1?' stop':' stops')+'</span>'+chain(p);
 return '<div class="profileRow">'+colorButton(p.name,p.color,i)+button('profile:'+i,body,'stationRow','aria-expanded="'+(i===active)+'"')+'</div>'
}
function machineRow(m,i){
 const type=m.kind==='Managed'?'Zo Cloud':m.type;
 const icons=m.clients.map(id=>{
  const models=m.providers[keys[id]].models.map(model=>modelTitle({id,host:i,model}));
  const label=esc([spec[id].name,...models].join(' · '));
  return '<span class="stop" role="img" aria-label="'+label+'" title="'+label+'">'+logo(id)+'</span>'
 }).join('');
 const body=device(m.device)+'<strong>'+esc(m.name)+'</strong><span class="tail">'+machineStatus(m)+'<span class="machineType">'+esc(type)+'</span></span>';
 return button('computer:'+i,body+(icons?'<span class="chain">'+icons+'</span>':''),'stationRow','aria-expanded="'+(i===computer)+'"')
}
const apiIds=()=>spec.map((s,i)=>i).filter(i=>i>=6&&!spec[i].missing);
const isKey=id=>id>=6;
let account=-1,subscription=-1,active=-1,computer=-1;
function week(r){return r?.windows?.find(w=>w.group==='main'&&w.label==='Weekly')}
function pct(w){return w?Number(w.left.toFixed(1))+'%':'—'}
function machineKind(m){
 if(m.kind==='Managed')return 'cloud';
 if(/mac ?studio/i.test(m.hardware||m.name))return 'studio';
 if(/mac ?mini/i.test(m.hardware||m.name))return 'mini';
 if(/book|laptop/i.test(m.hardware||m.name))return 'laptop';
 return 'desktop'
}
function modelName(id){
 return id.split('/').pop().replace(/^(claude-[a-z]+)-(\d+)-(\d+)$/,'$1-$2.$3')
  .replace(/-/g,' ').replace(/\b[a-z]/g,c=>c.toUpperCase())
  .replace(/^Gpt\b/,'GPT').replace(/\bXhigh\b/,'Extra High')
  .replace(/^Deepseek\b/,'DeepSeek').replace(/^Glm\b/,'GLM')
}
// A stop is a model first, then who provides it and where it runs.
function modelLogo(r){
 const m=r.model||'';
 return logo(/gpt|openai/i.test(m)?0:/claude|opus|sonnet|haiku|fable/i.test(m)?1:/gemini/i.test(m)?2:r.id)
}
// Claude's app takes a name like opus and picks the version itself.
function modelTitle(r){
 if(!r.model)return spec[r.id].name+' default';
 const versions=r.id<3?machines[r.host]?.providers[keys[r.id]]?.versions:null;
 const name=modelName(versions?.[r.model]||r.model);
 return r.id===1&&!/^claude/i.test(name)?'Claude '+name:name
}
function providerName(r){
 const shared=isKey(r.id)&&spec.filter(p=>p.name===spec[r.id].name&&p.key).length>1;
 return routeName(r)+(shared?' · '+tagId(spec[r.id].key):'')
}
function stopPlace(r){
 if(r.id>2)return {name:'Zo Cloud',icon:device('cloud')};
 const m=machines[r.host];
 return {name:r.raw.machine,icon:m?device(m.device):ic('server')}
}
function connection(a){
 if(!connected)return ['Offline','disc-offline'];
 if(a===cloud||a.status==='ok')return ['Live','disc-live'];
 if(!a.status||['unknown','unchecked','pending'].includes(a.status))return ['Unchecked','disc-unchecked'];
 return ['Check key','disc-key']
}
function catalog(){
 const subs=keys.map((k,i)=>{
  // A paused or sleeping machine is still signed in, so its last reading counts.
  const signed=machines.filter(m=>m.providers[k]?.signed),reports=[...signed.filter(m=>m.fresh),...signed.filter(m=>!m.fresh)];
  const m=reports.find(m=>week(m.providers[k]))||reports[0],r=m?.providers[k],w=week(r);
  // Machines signed into one account share its usage, so they share a card.
  const accounts=Map.groupBy(machines.filter(m=>m.providers[k]),m=>m.providers[k].account||m.name);
  const detail=[...accounts.values()].map(shared=>{
   const m=shared.find(m=>m.on)||shared[0],sub=m.providers[k];
   return {name:shared.map(m=>m.name).join(' + '),device:m.device,plan:sub.plan+(m.on?'':m.paused?' · Paused':' · Last report'),
    models:sub.models.map(id=>({id,name:modelTitle({id:i,host:machines.indexOf(m),model:id})})),
    windows:sub.windows.map(x=>({label:x.label+' · '+pct(x)+' left',left:x.left,reset:x.reset?'Resets '+stamp(x.reset):''}))}
  });
  return {name:spec[i].name,open:subscription===i,left:w?.left||0,reading:pct(w),label:w?(m.fresh?'left this week':'at last report'):r?.signed?'Limit unknown':'Not connected',
   caption:w?.reset?'Resets '+stamp(w.reset):r?.plan||'Run subway connect '+k,detail}
 });
 return {subs}
}
const brandTones={openai:'var(--codex)',claude:'var(--orange)',gemini:'var(--blue)',openrouter:'#8b4dff',zo:'var(--ink)'};
function providers(){
 return apiIds().concat(cloud.models?[5]:[]).map(i=>{
  const a=i===5?cloud:spec[i],costs=a.modelUsage||{};
  const models=[...new Set([...(a.models||[]),...Object.keys(costs)])].map(id=>({id,name:modelName(id),cost:costs[id]?.cost}));
  models.sort((a,b)=>(b.cost??-1)-(a.cost??-1));
  const [status,disc]=connection(a);
  return {id:i,name:spec[i].name,tone:brandTones[markFor(i)]||'var(--sub)',open:i===account,status,disc,models,balance:a.balance}
 })
}
function providerRow(p){
 const body=logo(p.id)+'<strong>'+esc(p.name)+'</strong><span class="tail">'+connectionLabel(p.status,p.disc)+(p.balance==null?'':'<span class="machineType">'+esc(currency(p.balance))+' balance</span>')+'</span>';
 return button('account:'+p.id,body,'stationRow','aria-expanded="'+p.open+'"')
}
// Models with spend come first, each with its share of the provider's total.
function providerDetails(p){
 const spent=p.models.filter(m=>m.cost!=null),rest=p.models.filter(m=>m.cost==null),total=spent.reduce((n,m)=>n+m.cost,0);
 const bars=spent.map(m=>'<div class="spend">'+modelLogo({id:p.id,model:m.id})+'<div class="grow"><div class="between"><strong title="'+esc(m.id)+'">'+esc(m.name)+'</strong><b>'+esc(currency(m.cost))+'</b></div>'+gauge({tone:p.tone},total?m.cost/total*100:0)+'</div></div>').join('');
 return '<div class="detail providerInfo"><div class="banner"><span class="grow">'+esc(p.id===5?'Zo workspace credit':spec[p.id].plan)+'</span>'+(spent.length?'<span class="sub">Spent/mo</span>':'')+'</div>'+
  (bars?'<div class="spending">'+bars+'</div>':'')+
  (rest.length?'<small class="fine">'+(bars?'Other models':'Models')+' ('+rest.length+')</small>'+modelGrid(rest):bars?'':'<small class="fine">No models reported</small>')+'</div>'
}
function providerList(){
 const list=providers();
 return list.length?rows(list.map(p=>providerRow(p)+(p.open?providerDetails(p):''))):'<p class="sub hint">'+(workspace?'No API keys are saved in this workspace yet.':'Connect a Zo workspace to add API keys and Zo models as stops.')+'</p>'
}
function modelGrid(models){
 return '<div class="models">'+models.map(x=>'<span class="model" title="'+esc(x.id)+'">'+esc(x.name)+'</span>').join('')+'</div>'
}
function subscriptions(){
 const list=catalog().subs;
 const cards=list.map((s,i)=>button('provider:'+i,'<div class="between"><span class="flex">'+logo(i)+'<strong>'+s.name+'</strong></span></div><div class="reading"><b>'+s.reading+'</b><small>'+s.label+'</small></div>'+gauge(spec[i],s.left)+'<div class="sub">'+esc(s.caption)+'</div>','quota','aria-expanded="'+s.open+'"')).join('');
 const chosen=list[subscription];
 if(!chosen)return '<div class="grid">'+cards+'</div>';
 const data=chosen.detail.map(m=>{
  const meters=m.windows.map(w=>'<div class="between window"><span>'+esc(w.label)+'</span><small>'+w.reset+'</small></div>'+gauge(spec[subscription],w.left)).join('');
  return '<section class="machineCatalog"><div class="flex">'+device(m.device)+'<strong class="grow">'+esc(m.name)+'</strong><small>'+esc(m.plan)+'</small></div>'+meters+(m.models.length?'<small>Models ('+m.models.length+')</small>'+modelGrid(m.models):'')+'</section>'
 }).join('');
 return '<div class="grid">'+cards+'</div><div class="catalogDetail">'+data+'</div>'
}

function profileDetails(p){
 return '<div class="detail"><div class="banner"><span class="grow">'+(workspace?'Zo Agent · Subway / '+esc(p.name):'subway run '+esc(p.id))+'</span>'+button('runForm','Run prompt','btn')+button('edit',ic('edit')+'Edit','btn')+'</div><div id="profileEdit"></div><div id="previewRoutes"><small class="fine">Every message starts at the top. If a stop is offline, at its limit or not responding, the chat continues on the next one.</small>'+routeList(p)+'</div></div>'
}
function machineDetails(m,i){
 if(m.inventory){
  return '<div class="detail machineInfo"><div class="machineFacts"><div><small>Workspace machine</small><strong>'+esc([m.hardware,m.chip].filter(Boolean).join(' · '))+'</strong></div><div><small>Last checked in Zo</small><strong>'+stamp(m.observed)+'</strong></div></div><p class="sub">Saved workspace status. This machine is not set up to run Subway routes.</p></div>'
 }
 const used=profiles.filter(p=>p.order.some(r=>r.id<3&&r.host===i)).map(p=>esc(p.name));
 const accounts=m.clients.map(id=>{
  const sub=m.providers[keys[id]],quota=week(sub);
  const detail=[sub.plan,sub.models.length+' '+(sub.models.length===1?'model':'models')].filter(Boolean).join(' · ');
  const row=logo(id)+'<span class="grow"><strong>'+spec[id].name+'</strong><small>'+esc(detail)+'</small></span><span>'+(quota?pct(quota)+' left this week':'Limit unknown')+'</span>';
  if(!sub.models.length)return '<div class="accountSummary">'+row+'</div>';
  return '<details><summary class="accountSummary">'+row+'</summary>'+modelGrid(sub.models.map(model=>({id:model,name:modelTitle({id,host:i,model})})))+'</details>'
 });
 return '<div class="detail machineInfo"><div class="banner"><span class="grow">'+(m.checked?'Checked '+stamp(m.checked):'Offline')+'</span>'+button('toggle',m.paused?'Resume':'Pause','btn')+'</div><div class="accountRow">'+(accounts.join('')||'No subscriptions connected')+'</div>'+(m.clients.length<3?'<div class="sub">To sign in to another plan, open a terminal '+(m.kind==='Managed'?'on this machine and run <code>subway-login</code>':'on '+esc(m.name)+' and run <code>subway connect</code>')+'.</div>':'')+'<div class="sub">'+(used.length?'Used by '+used.join(', '):'No routes using this machine')+'</div></div>'
}
function render(){
 park();
 $('title-subscriptions').hidden=false;
 $('stage').innerHTML=
 '<div id="catalog"><section aria-labelledby="title-subscriptions" class="group" id="items-subscriptions"><div>'+subscriptions()+'</div></section></div>'+
 group('Providers',providerList())+
 group('Routes',profiles.length?rows(profiles.map((p,i)=>profileRow(p,i)+(active===i?profileDetails(p):''))):'<p class="sub hint">No routes yet. Use the plus button at the top to add one.</p>')+
 group('Machines',machineList());
 syncBoard()
}
function machineList(){return '<div class="machineList">'+machines.map((m,i)=>machineRow(m,i)+(computer===i?machineDetails(m,i):'')).join('')+'</div>'}
function refreshGroup(name,content){
 $('items-'+name).lastElementChild.innerHTML=content;
 syncBoard()
}
let slot;
function park(){
 hideMenu();
 $('panel').hidden=true;
 $('parking').appendChild($('panel'));
 $('body').innerHTML='';
 if($('previewRoutes'))$('previewRoutes').hidden=false;
}
function panel(title,content){
 $('heading').textContent=title;$('body').innerHTML=content;
 $(slot).appendChild($('panel'));$('panel').hidden=false;
 if($('previewRoutes'))$('previewRoutes').hidden=slot==='profileEdit';
}
function start(at){park();slot=at}
const systemPrompt='Help me edit my Subway setup. Check my subscriptions and limits, API providers and balances, Zo models, machines and routes with `subway status`. Summarize what is connected and ask what I want to add or change. Reuse existing connections and guide me through any private sign-in. Use secure input for keys and keep credentials out of chat. Confirm new costs or changes to routes and defaults before making them. Verify the changes and report anything that still needs attention.';
function profilePrompt(){
 const name=$('pname').value.trim();
 const lines=draft.order.map((d,i)=>{
  const source=sources.find(s=>s.value===d.source),p=providerFor(d);
  if(d.held)return (i+1)+'. Keep '+JSON.stringify(d.held);
  return (i+1)+'. '+[source?.name||'Choose source',p?.name||'Choose provider',p?.note,d.model||'Choose model'].filter(Boolean).join(' → ')
 });
 const intro=(idx<0?'Help me create a Subway route':'Help me edit the Subway route '+draft.id)+(name?' named '+JSON.stringify(name):'')+'.';
 const routes=draft.order.length===1&&!draft.order[0].source?'Ask me which source, provider and model to use first, then which backups to add.':'Use these stops in order, with the first as primary and the rest as backups.\n'+lines.join('\n');
 return [intro,'Set the route color to "'+draft.color+'".',routes,'Ask me for any missing choices. Verify availability and show me the routing order before saving. Keep other routes and defaults unchanged.'].join('\n')
}
async function copyFor(type,btn){
 const skill=document.documentElement.dataset.skill;
 const prompt=(skill?'Use the Subway skill (read Knowledge file '+skill+'). ':'')+(type==='route'?profilePrompt():systemPrompt);
 const fallback=$('copyFallback');
 fallback.hidden=true;
 try{await navigator.clipboard.writeText(prompt)}
 catch{
  $('copyText').value=prompt;
  fallback.hidden=false;
  $('copyText').focus({preventScroll:true});$('copyText').select();
  let copied=false;try{copied=document.execCommand('copy')}catch{}
  if(!copied)return;
  fallback.hidden=true;btn.focus({preventScroll:true})
 }
 clearTimeout(btn.resetCopy);
 btn.innerHTML=ic('check')+(type==='system'?'':'Copied prompt');
 btn.classList.add('copied');
 $('notice').textContent='Copied prompt. Paste it into your agent chat.';
 btn.resetCopy=setTimeout(()=>{
  btn.innerHTML=type==='system'?ic('edit'):ic('copy')+'Copy prompt';
  btn.classList.remove('copied')
 },2000)
}
const popup=document.createElement('div');
popup.id='pickMenu';popup.hidden=true;popup.setAttribute('role','listbox');document.body.appendChild(popup);
let anchor,menuItems,onPick;
function pickLabel(item){
 return (item.icon||'')+'<span class="pickText">'+esc(item.name)+(item.note?'<small>'+esc(item.note)+'</small>':'')+'</span>'
}
function picker(id,label,selected,placeholder,disabled=false,content=pickLabel(selected||{name:placeholder})){
 return '<button type="button" class="picker'+(!selected?' empty':'')+'" id="'+id+'" aria-label="'+esc(label+': '+(selected?selected.name+' '+(selected.note||''):placeholder))+'" aria-controls="pickMenu" aria-haspopup="listbox" aria-expanded="false" data-label="'+esc(label)+'" '+(disabled?'disabled':'')+'>'+content+ic('down','chev')+'</button>'
}
function hideMenu(focus=false){
 if(!anchor)return;
 anchor.setAttribute('aria-expanded','false');popup.hidden=true;
 if(focus)anchor.focus({preventScroll:true});
 anchor=null;
}
function placeMenu(){
 if(!anchor)return;
 const box=anchor.getBoundingClientRect();
 const width=Math.min(Math.max(box.width,205),document.documentElement.clientWidth-20);
 const left=Math.min(document.documentElement.clientWidth-width-10,box.left);
 const maxHeight=Math.min(314,Math.max(96,innerHeight-box.height-36));
 popup.style.width=width+'px';
 popup.style.left=Math.max(10,left)+scrollX+'px';
 popup.style.top=box.bottom+scrollY+6+'px';
 popup.style.maxHeight=maxHeight+'px';
 const overflow=box.bottom+popup.offsetHeight+18-innerHeight;
 if(overflow>0)window.scrollBy({top:overflow,behavior:'instant'})
}
function showMenu(el,items,selected,choose){
 if(el===anchor){hideMenu(true);return}
 hideMenu();anchor=el;menuItems=items;onPick=choose;
 el.setAttribute('aria-expanded','true');
 popup.setAttribute('aria-label',el.dataset.label);
 const colors=el.classList.contains('colorPicker');
 popup.classList.toggle('colorsMenu',colors);
 popup.innerHTML=colors?items.map((x,i)=>'<button type="button" role="option" tabindex="-1" data-choice="'+i+'" aria-label="'+x.name+'" title="'+x.name+'" aria-selected="'+(x.value===selected)+'">'+x.icon+'</button>').join(''):items.map((x,i)=>'<button type="button" role="option" tabindex="-1" data-choice="'+i+'" aria-selected="'+(x.value===selected)+'">'+pickLabel(x)+(x.value===selected?ic('check','chosen'):'')+'</button>').join('');
 popup.hidden=false;placeMenu();
 const initial=popup.querySelector('[aria-selected="true"]')||popup.firstElementChild;
 initial?.focus({preventScroll:true});popup.scrollTop=initial?Math.max(0,initial.offsetTop-popup.clientHeight/2):0
}
function openColorPicker(b){
 const row=b.id!=='draftColor';
 const index=row?Number(b.id.split('-')[1]):idx;
 const editing=!row||($('pname')&&index===idx);
 const p=editing?draft:profiles[index];
 const name=editing?$('pname').value:p.name;
 const choices=Object.keys(lineColors).map(value=>({
  value,name:value[0].toUpperCase()+value.slice(1),icon:lineBadge(name,value)
 }));
 showMenu(b,choices,p.color,item=>{
  b.focus({preventScroll:true});
  if(p.color===item.value)return;
  if(editing){
   draft.color=item.value;
   $('draftColor').outerHTML=colorButton(name,item.value);
   $('routes').style.setProperty('--line',lineColors[item.value]);
   $('draftStops')?.querySelector('.chain').style.setProperty('--line',lineColors[item.value]);
   $('draftColor').focus({preventScroll:true});
   return
  }
  // Show the color right away, on the initial and on the line between open stops.
  const previous=p.color,paint=color=>{
   p.color=color;
   $('rowColor-'+index).outerHTML=colorButton(name,color,index);
   if(index===active)$('previewRoutes').querySelector('.route').style.setProperty('--line',lineColors[color])
  };
  paint(item.value);
  perform(async()=>{
   const result=await rpc('color',{id:p.id,revision:p.revision,color:item.value}).catch(e=>{paint(previous);throw e});
   p.revision=result.revision;
   p.doc.color=item.value;
   $('notice').textContent='Color saved for '+name;
   requestAnimationFrame(()=>$('rowColor-'+index)?.focus({preventScroll:true}))
  })
 })
}
function openPicker(b){
 if(b.classList.contains('colorPicker')){openColorPicker(b);return}
 if(b.id==='scenario'){
  showMenu(b,scenarioItems,scenario,item=>{scenario=item.value;$('previewRoutes').innerHTML=routeList(profiles[active]);$('scenario').focus({preventScroll:true})});return
 }
 const [,field,n]=b.id.split('-'),d=draft.order[+n];
 const choices=optionsFor(d,field);
 showMenu(b,choices,d[field],item=>{
  const changed=d[field]!==item.value;
  if(changed)d.held=null;
  d[field]=item.value;
  let next;
  if(field==='source'){if(changed){d.provider=null;d.model=null}next='provider'}
  if(field==='provider'){if(changed)d.model=null;next='model'}
  editor();
  const focus=$('pick-'+(next||field)+'-'+n);focus.focus({preventScroll:true});
  if(next)openPicker(focus)
 })
}
document.addEventListener('pointerdown',e=>{if(anchor&&!popup.contains(e.target)&&!anchor.contains(e.target))hideMenu()});
document.addEventListener('click',e=>{
 const opt=e.target.closest('[data-choice]');
 if(opt){const item=menuItems[+opt.dataset.choice];hideMenu();onPick(item);return}
 const b=e.target.closest('.picker,.colorPicker');if(b)openPicker(b)
});
document.addEventListener('keydown',e=>{
 const b=e.target.closest('.picker,.colorPicker');
 if(b&&['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();openPicker(b);return}
 if(busy)return;if(endDrag){if(e.key==='Escape')endDrag(true);return}
 const grip=e.target.closest('.grip');
 if(grip&&['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();const from=Number(grip.id.split('-')[1]);hideMenu();nudgeStop(from,from+(e.key==='ArrowUp'?-1:1));return}
 if(!anchor){if(e.key==='Escape'){if(!$('copyFallback').hidden)$('copyFallback').hidden=true;else park()}return}
 if(e.key==='Escape'||e.key==='Tab'){if(e.key==='Escape')e.preventDefault();hideMenu(true);return}
 const list=Array.from(popup.children),i=list.indexOf(document.activeElement);
 const grid=anchor.classList.contains('colorPicker');
 const j=(grid?{ArrowRight:(i+1)%list.length,ArrowLeft:(i-1+list.length)%list.length,ArrowDown:(i+4)%list.length,ArrowUp:(i-4+list.length)%list.length,Home:0,End:list.length-1}:{ArrowDown:(i+1)%list.length,ArrowUp:(i-1+list.length)%list.length,Home:0,End:list.length-1})[e.key];
 if(j!==undefined){e.preventDefault();list[j].focus({preventScroll:true});popup.scrollTop=Math.max(0,list[j].offsetTop-popup.clientHeight/2)}
});
addEventListener('resize',placeMenu);

const scenarioItems=Object.entries({normal:'Normal usage',first:'First choice offline',quota:'Subscriptions at limit',zo:'Only Zo available'}).map(([value,name])=>({value,name}));
function reason(r,i){
 if(scenario==='first'&&!i)return 'Offline';
 if(r.why)return r.why; if(r.id<3){if(scenario==='quota'||scenario==='zo')return 'At limit'}
 if(scenario==='zo'&&r.id!==5)return 'At limit';
 return '';
}
function routeList(p){
 const chosen=p.order.findIndex((r,i)=>!reason(r,i)),r=p.order[chosen];
 return '<div class="route" style="--line:'+lineColors[p.color]+'">'+p.order.map((item,i)=>{
 const why=reason(item,i),place=stopPlace(item);
 return button('edit',modelLogo(item)+'<span class="grow txt"><strong title="'+esc(item.model)+'">'+esc(modelTitle(item))+'</strong><span class="stopMeta"><span><span class="flex" aria-hidden="true">'+logo(item.id)+'</span>'+esc(providerName(item))+'</span><span>'+place.icon+esc(place.name)+'</span></span></span>'+stopStatus(why,chosen===i),'flow')}).join('')+'</div><div class="testbox"><div class="between"><strong>Preview routing</strong>'+picker('scenario','Test routing',scenarioItems.find(x=>x.value===scenario))+'</div><p>'+(r?'<b>'+esc(modelTitle(r))+'</b> via '+esc(via(r)):'No source available. Add a backup to continue.')+'</p></div>'
}
function foot(...b){return '<div class="foot">'+b.join("")+'</div>'}
const sources=[
 {value:'sub',name:'Subscription',icon:ic('user')},
 {value:'key',name:'API key',icon:ic('key')},
 {value:'zo',name:'Zo',icon:logo(5)}
];
function providersFor(source){
 if(source==='sub')return machines.flatMap((m,host)=>m.inventory?[]:m.clients.map(id=>({value:id+'@'+host,name:spec[id].name,icon:logo(id),note:m.name+(m.paused?' · Paused':''),host,id,models:m.providers[keys[id]].models})));
 if(source==='key')return apiIds().map(id=>({value:spec[id].id,name:spec[id].name,note:spec[id].plan,icon:logo(id),id,host:0,models:spec[id].models}));
 if(source==='zo')return Array.from(new Set((cloud.models||[]).map(vendor))).map(v=>({value:v,name:vendorName(v),icon:logo(brandFor(v)),id:5,host:0,models:cloud.models.filter(m=>vendor(m)===v)}));
 return []
}
const providerFor=d=>providersFor(d.source).find(x=>x.value===d.provider);
function optionsFor(d,field){
 if(field==='source')return sources.filter(s=>providersFor(s.value).length);
 if(field==='provider')return providersFor(d.source);
 const p=providerFor(d);
 return (p?.models||[]).map(model=>({value:model,name:modelTitle({id:p.id,host:p.host,model})}))
}
const blankRoute=()=>({source:null,provider:null,model:null});
function splitRoute(r){
 const source=r.id<3?'sub':r.id===5?'zo':'key';
 const p=providersFor(source).find(x=>x.id===r.id&&x.host===r.host&&x.models.includes(r.model));
 return {source,provider:p?.value??'saved',model:r.model,held:p?null:r.raw}
}
function assembleRoute(d){
 if(d.held)return d.held;
 const p=providerFor(d);
 if(!p||!p.models.includes(d.model))return null;
 if(d.source==='sub')return {source:'subscription',provider:keys[p.id],machine:machines[p.host].name,model:d.model};
 if(d.source==='key')return {source:'api',provider:spec[p.id].id,model:d.model};
 return {source:'zo',provider:'Zo',model:d.model}
}
function runForm(){
 panel('Run with '+profiles[active].name,'<label>One new turn<textarea id="runText" maxlength="32000" placeholder="What should this route do?"></textarea></label><p>Runs the first stop that answers.</p><div id="result" role="status"></div>'+foot(button("close","Close","btn"),button("sendTurn","Run","primary")))
}
async function perform(action){
 revision++;
 busy=true;document.querySelector('main').inert=true;
 try{await action()}
 catch(e){($('result')||$('error')||$('warning')).textContent=e.message}
 finally{busy=false;document.querySelector('main').inert=false}
}
function edit(fresh){
 draft=fresh?{name:'',color:Object.keys(lineColors).find(c=>!profiles.some(p=>p.color===c))||'blue',order:[blankRoute()]}:{...profiles[active],order:profiles[active].order.map(splitRoute)};
 idx=fresh?-1:active;
 const head='<div class="routeHead">'+colorButton(draft.name,draft.color)+'<input type="text" maxlength="40" autocomplete="off" placeholder="Route name" aria-label="Route name" id="pname" value="'+esc(draft.name)+'"></div>';
 const actions=button('close','Cancel','btn')+button('save',fresh?'Create route':'Save changes','primary');
 const stops='<small class="fine">Every message starts at the top and moves down when a stop is unavailable.</small><div class="route" id="routes" style="--line:'+lineColors[draft.color]+'"></div><div class="warn" role="alert" id="error"></div>';
 panel('',fresh?head+'<div id="draftStops"></div><div class="detail routeCard"><div class="banner"><span class="grow">New route</span>'+button('copy:route',ic('copy')+'Copy prompt','btn')+actions+'</div>'+stops+'</div>':'<div class="banner">'+head+actions+'</div>'+stops);
 $('pname').addEventListener('input',e=>{
  $('draftColor').querySelector('.lineBadge').textContent=initial(e.target.value)
 });
 $('routes').addEventListener('pointerdown',startDrag);
 $('routes').addEventListener('dragstart',e=>e.preventDefault());
 editor();if(fresh)$('pname').focus({preventScroll:true});
 else $('body').insertAdjacentHTML('beforeend',foot(button('delete','Delete route','link')))
}
function draftLogo(d){
 const id=providerFor(d)?.id??-1;
 return d.model?modelLogo({model:d.model,id}):id<0?'<span class="roundel emptyStop"></span>':logo(id)
}
// What a saved stop shows when its provider or model is no longer offered.
function heldChoice(d,field){
 if(field==='model')return {name:d.model?modelName(d.model):'Default'};
 if(field==='source')return {name:sources.find(x=>x.value===d.source)?.name};
 const name=d.source==='sub'?spec[keys.indexOf(d.held.provider)]?.name:d.source==='zo'?vendorName(vendor(d.model)):spec.find(s=>s.id===d.held.provider)?.name;
 return {name:name||d.held.provider,note:[d.held.machine,'Unavailable'].filter(Boolean).join(' · ')}
}
function stopPicker(d,i,field){
 const opts=optionsFor(d,field),selected=opts.find(x=>x.value===d[field])||(d.held?heldChoice(d,field):null);
 let content='<span>'+esc(selected?selected.name:'Choose '+field)+'</span>';
 if(selected&&field!=='model'){
  const p=field==='provider'&&d.source!=='zo'&&providerFor(d),place=p&&d.source==='sub'&&stopPlace({id:p.id,host:p.host,raw:{machine:machines[p.host].name}});
  content=(selected.icon||'')+'<span>'+esc(p?providerName({id:p.id}):selected.name)+'</span>'+(place?place.icon+'<span>'+esc(place.name)+'</span>':d.held&&selected.note?'<span>'+esc(selected.note)+'</span>':'')
 }
 return picker('pick-'+field+'-'+i,field[0].toUpperCase()+field.slice(1)+' for stop '+(i+1),selected,'Choose '+field,!opts.length,content)
}
// Each stop asks for one thing at a time: a source, then a provider, then a model.
function editor(){
 $('error').textContent='';
 const count=draft.order.length;
 if($('draftStops'))$('draftStops').innerHTML=count+(count===1?' stop':' stops')+'<span class="chain" style="--line:'+lineColors[draft.color]+'">'+draft.order.map(draftLogo).join('')+'</span>';
 $('routes').innerHTML=draft.order.map((d,i)=>{
  const fields=['source','provider','model'],at=!d.source?0:!d.provider?1:2;
  const meta=fields.slice(0,at).map(field=>stopPicker(d,i,field)).join('');
  return '<div class="flow step">'+draftLogo(d)+'<div class="grow"><div class="stopTitle">'+stopPicker(d,i,fields[at])+'</div>'+(meta?'<div class="stopMeta">'+meta+'</div>':'')+'</div><div class="tools">'+(count>1?gripButton(i)+iconButton('remove:'+i,'close','Remove'):'')+'</div></div>'
 }).join('')+(draft.order.some(d=>!d.source||!d.provider||!d.model&&!d.held)?'':button('backup','<span class="roundel emptyStop">'+ic('plus')+'</span><strong>Add stop</strong>','flow'))
}
const gripButton=i=>button('move:'+i,ic('grip'),'icon grip','id="grip-'+i+'" aria-label="Move stop '+(i+1)+'" title="Drag to move" data-label="Move stop '+(i+1)+'" aria-haspopup="listbox" aria-expanded="false"');
const still=matchMedia('(prefers-reduced-motion:reduce)');
const stopRows=()=>[...$('routes').querySelectorAll('.step')];
const slide=(row,by,ms)=>{if(by&&!still.matches)row.animate([{transform:'translateY('+by+'px)'},{transform:'none'}],{duration:ms,easing:'ease-out'})};
// Move a stop, and let the others slide out of its way. A row being dragged stays under the pointer.
function moveStop(from,to,dragged){
 const before=new Map(stopRows().map((row,i)=>[draft.order[i],row.offsetTop]));
 draft.order.splice(to,0,...draft.order.splice(from,1));
 if(dragged)stopRows()[to][to>from?'after':'before'](dragged);else editor();
 stopRows().forEach((row,i)=>{if(row!==dragged)slide(row,before.get(draft.order[i])-row.offsetTop,180)})
}
function nudgeStop(from,to){
 if(to<0||to>=draft.order.length)return;
 moveStop(from,to);
 $('grip-'+to).focus({preventScroll:true});
 $('notice').textContent='Moved to stop '+(to+1)+' of '+draft.order.length
}
// A mouse can drag a stop from anywhere on its row. A finger uses the grip, so the page still scrolls.
let endDrag;
function startDrag(e){
 const row=e.target.closest('.step'),list=$('routes');
 if(!row||busy||endDrag||e.button||draft.order.length<2||e.target.closest('[data-do^=remove]')||e.pointerType==='touch'&&!e.target.closest('.grip'))return;
 const first=stopRows().indexOf(row),order=[...draft.order];
 let start=e.pageY,at=first,by=0,moved=false;
 const drag=e=>{
  if(e.pointerId!==id||!moved&&Math.abs(e.pageY-start)<5)return;
  // The list holds the pointer, because a row lets go of it when it moves in the page.
  if(!moved){moved=true;hideMenu();list.setPointerCapture(id);list.classList.add('sorting');row.classList.add('dragged')}
  for(let next;by=e.pageY-start,next=stopRows()[at+Math.sign(by)],next&&next!==row&&Math.abs(by)>next.offsetHeight/2;){
   const top=row.offsetTop,to=at+Math.sign(by);
   moveStop(at,to,row);at=to;start+=row.offsetTop-top
  }
  const rows=stopRows(),end=rows.at(-1);
  by=Math.max(rows[0].offsetTop-row.offsetTop-8,Math.min(by,end.offsetTop+end.offsetHeight-row.offsetTop-row.offsetHeight+8));
  row.style.transform='translateY('+by+'px)'
 };
 // A finger's hold passes from the grip to the list, which is not letting go.
 const drop=e=>{if(e.pointerId===id&&(e.type!=='lostpointercapture'||e.target===list))endDrag(e.type!=='pointerup')};
 const id=e.pointerId,events=[['pointermove',drag],['pointerup',drop],['pointercancel',drop],['lostpointercapture',drop]];
 for(const [type,does] of events)addEventListener(type,does);
 endDrag=undo=>{
  endDrag=null;
  for(const [type,does] of events)removeEventListener(type,does);
  if(!moved)return;
  if(undo){draft.order=order;at=first;by=0}
  list.classList.remove('sorting');editor();slide(stopRows()[at],by,150);
  if(at!==first)$('notice').textContent='Moved to stop '+(at+1)+' of '+order.length;
  // Letting go is not a click on whatever is under the pointer.
  const swallow=e=>{e.stopPropagation();e.preventDefault()};
  addEventListener('click',swallow,true);setTimeout(()=>removeEventListener('click',swallow,true))
 }
}
function doIt(s,btn){
 const [op,arg]=s.split(':'),n=Number(arg);
 switch(op){
 case 'close':park();break;
 case 'account':account=account===n?-1:n;refreshGroup('providers',providerList());break;
 case 'provider':subscription=subscription===n?-1:n;refreshGroup('subscriptions',subscriptions());break;
 case 'profile':active=active===n?-1:n;scenario='normal';render();break;
 case 'computer':computer=computer===n?-1:n;refreshGroup('machines',machineList());break;
 case 'toggle':if($('pname')||$('runText')){$('warning').textContent='Finish or close the open form before changing machines.';break}perform(async()=>receive(await rpc('pause',{name:machines[computer].name,paused:!machines[computer].paused}),profiles[active]?.id));break;
 case 'copy':copyFor(arg,btn);break;
 case 'dismiss':$('copyFallback').hidden=true;break;
 case 'runForm':scenario='normal';$('previewRoutes').innerHTML=routeList(profiles[active]);start('profileEdit');runForm();break;
 case 'sendTurn':{
  const p=profiles[active];
  if(!$('runText').value.trim())return;
  $('result').textContent='Checking stops and running…';
  perform(async()=>{const r=await rpc('run',{id:p.id,revision:p.revision,prompt:$('runText').value});
  $('result').textContent=stopLabel(r.stop)+'\n\n'+r.text});break}
 case 'new':if($('pname')){$('pname').focus();break}if(active>=0){active=-1;render()}start('profileSlot');edit(true);break;
 case 'edit':start('profileEdit');edit(false);break;
 case 'backup':{const i=draft.order.push(blankRoute())-1;editor();const first=$('pick-source-'+i);first.focus({preventScroll:true});first.scrollIntoView({block:'nearest'});openPicker(first);break}
 case 'move':showMenu(btn,[{name:'Move up',value:n-1},{name:'Move down',value:n+1}].filter(x=>draft.order[x.value]),null,item=>nudgeStop(n,item.value));break;
 case 'remove':draft.order.splice(n,1);editor();break;
 case 'delete':
  if(!btn.dataset.sure){btn.dataset.sure=1;btn.textContent='Delete for good?';break}
  perform(async()=>receive(await rpc('delete',{id:draft.id,revision:draft.revision})));break;
 case 'save':draft.name=$('pname').value.trim();
 if(!draft.name||profiles.some((p,i)=>i!==idx&&p.name.toLowerCase()===draft.name.toLowerCase())){$('error').textContent='Choose a unique route name.';return}
 const order=draft.order.map(assembleRoute);
 if(order.includes(null)){$('error').textContent='Choose a source, provider and model for each stop.';return}
 if(new Set(order.map(r=>JSON.stringify(r))).size!==order.length){$('error').textContent='Each stop needs a different provider, machine, key or model.';return}
 const name=draft.name,id=idx<0?'route-'+Math.random().toString(36).slice(2,12):draft.id;
 const doc={version:1,name,color:draft.color,stops:order};
 perform(async()=>{const result=await rpc('save',{id,revision:draft.revision||0,doc});scenario='normal';receive(result,id)});break;
 }
}
// Rune owns the live catalog. Browser controls keep native inputs and menus.
let board,boardObserver;
function useNativeCatalog(){
 board=null;
 boardObserver?.disconnect();
 document.documentElement.classList.remove('rune');
 $('runeHost').inert=true
}
function syncBoard(){
 try{if(board)board.update(JSON.stringify(catalog()))}
 catch{useNativeCatalog()}
}
window.subwayAction=action=>{
 if(busy)return;
 const btn=document.querySelector('#catalog [data-do="'+CSS.escape(action)+'"]');
 if(btn)doIt(action,btn)
};
async function startBoard(){
 if(!('rune' in document.documentElement.dataset) || !navigator.gpu || !$('catalog'))return;
 try{
  const adapter=await navigator.gpu.requestAdapter();
  if(!adapter || adapter.info?.isFallbackAdapter)return;
  const api=await import('./rune/app.js');
  await api.default({module_or_path:'rune/app_bg.wasm'});
  // Rune inserts a diagnostic above the canvas when it loses the GPU.
  boardObserver=new MutationObserver(()=>{
   if($('runeHost').querySelector('pre'))useNativeCatalog()
  });
  boardObserver.observe($('runeHost'),{childList:true});
  $('board').addEventListener('runepresent',()=>{
   if(board)document.documentElement.classList.add('rune')
  },{once:true});
  board=api;
  api.mount(JSON.stringify(catalog()))
 }catch{useNativeCatalog()}
}

$('addRoute').insertAdjacentHTML('afterbegin',ic('plus'));
$('editSystem').insertAdjacentHTML('afterbegin',ic('edit'));

document.querySelector('[data-do="close"]').innerHTML=ic('close');
document.addEventListener('click',e=>{const b=e.target.closest('button[data-do]');if(b)doIt(b.dataset.do,b)});

for(const event of ['pointerdown','keydown','scroll']){
 addEventListener(event,()=>{lastActivity=Date.now()},{passive:true})
}
document.addEventListener('visibilitychange',resumeDashboard);
addEventListener('focus',resumeDashboard);
addEventListener('online',resumeDashboard);
setInterval(checkDashboard,15000);
const loadingMap=document.querySelector('.loading svg');
keepDrawn(loadingMap,()=>drawLoading(loadingMap));
syncDashboard();

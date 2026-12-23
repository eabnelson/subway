// The front page example's routes, and the rules that pick a stop. Nothing here touches
// the page, so tests/test_ride.py can compare every answer with subway/router.py.
//
// It is simpler than the router in four ways:
// - Something is either up or down, and Subway already knows which. No stop fails partway
//   through a message, so there is no "Not responding" or "Busy".
// - What comes back counts at once. After a stop fails, the router may pass over it for
//   2 minutes, or 10 for a limit.
// - Each plan is one account, so its limit counts on every machine and for every model.
// - Nothing is paused, signed out or missing a model, and Zo is always reachable.
const things={
 macbook:{kind:'machine',name:'macbook',icon:'laptop'},
 studio:{kind:'machine',name:'studio',icon:'studio'},
 cloud:{kind:'machine',name:'cloud',icon:'cloud'},
 claude:{kind:'plan',name:'Claude',icon:'claude'},
 codex:{kind:'plan',name:'Codex',icon:'openai'},
 gemini:{kind:'plan',name:'Gemini',icon:'gemini'},
 openai:{kind:'key',name:'OpenAI API',icon:'openai'},
 anthropic:{kind:'key',name:'Anthropic API',icon:'claude'},
 openrouter:{kind:'key',name:'OpenRouter',icon:'openrouter'},
 zo:{kind:'credit',name:'Zo',icon:'zo'}
};
const downReasons={machine:'Offline',plan:'At limit',key:'At limit',credit:'Out of credit'};
// What a stop needs, in the order the router checks it: the machine, then the plan.
const stop=(mark,model,...needs)=>({mark,model,needs});
const routes=[
 {name:'Everyday',color:'blue',stops:[
  stop('claude','Claude Opus 5.6','macbook','claude'),
  stop('openai','GPT 6.3 Astra','macbook','codex'),
  stop('claude','Claude Opus 5.6','cloud','claude'),
  stop('openai','GPT 6.3 Astra','openai')],
  messages:['Add a test for refunds','Open a pull request','Fix the failing checkout test','Tidy up the README','Explain this error','Rename the config file']},
 {name:'Big refactors',color:'red',stops:[
  stop('claude','Claude Fable 5.2','studio','claude'),
  stop('openai','GPT 6.3 Astra','studio','codex'),
  stop('claude','Claude Fable 5.2','anthropic'),
  stop('claude','Claude Opus 5.6','zo')],
  messages:['Split up the billing service','Move the tests to match','Remove the old billing code','Merge the two user tables','Replace the date library','Break up the settings page']},
 {name:'Overnight agents',color:'purple',stops:[
  stop('openai','GPT 6.3 Astra','cloud','codex'),
  stop('claude','Claude Opus 5.6','cloud','claude'),
  stop('openrouter','Kimi K3.1 Pro','openrouter'),
  stop('openai','GPT 6.3 Astra','zo')],
  messages:['Review today’s pull requests','Summarize the error logs','Update the changelog','Look for unused code','Check for slow queries','Sort the new bug reports']},
 {name:'Quick answers',color:'yellow',stops:[
  stop('gemini','Gemini Helium','macbook','gemini'),
  stop('claude','Claude Haiku 5.5','macbook','claude'),
  stop('openai','GPT 6 Luna','openai'),
  stop('gemini','Gemini Helium','zo')],
  messages:['Translate this to Spanish','Suggest a function name','What does this regex do?','Shorten this sentence','Write a commit message','Convert this to JSON']}
];

// Where a message goes. `stops` is the owner's order and `down` is a Set of things.
// `answer` is the stop's place in that order, or -1. `skipped` says why each earlier stop
// was passed over. When nothing is ready, the router asks each machine that looked offline
// once more, and `again` holds the stops it asks.
function ride(stops,down){
 const skipped=[];
 for(const [at,{needs}] of stops.entries()){
  const cause=needs.find(need=>down.has(need));
  if(!cause)return {answer:at,skipped,again:[]};
  skipped.push({at,cause,reason:downReasons[things[cause].kind]})
 }
 const again=skipped.filter((x,i)=>x.reason==='Offline'&&skipped.findIndex(y=>y.cause===x.cause)===i);
 return {answer:-1,skipped,again:again.map(x=>x.at)}
}

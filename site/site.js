// The slow map behind every page, the copy buttons, and the docs' current section.
const map=document.getElementById('map');
let mapWidth=0,resized;
function drawMap(){
 mapWidth=map.clientWidth;map.replaceChildren();
 // A phone shows little of the map around the page, so more lines run, and faster.
 if(innerWidth>620)drawLoading(map,4);else drawLoading(map,2.6,6)
}
new ResizeObserver(()=>{
 // Safari can get here before the stylesheet does, when the map has no size of its own yet.
 // A phone's address bar changes the height while scrolling. Only the width matters.
 if(getComputedStyle(map.parentElement).position!=='fixed'||map.clientWidth===mapWidth)return;
 clearTimeout(resized);
 if(mapWidth)resized=setTimeout(drawMap,200);else drawMap()
}).observe(map);

document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-copy]');
 if(!button)return;
 const label=button.querySelector('[role=status]'),before=button.dataset.label||=label.textContent;
 try{await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).content.textContent.trim()+'\n');label.textContent='Copied'}
 catch{label.textContent='Could not copy'}
 clearTimeout(button.timer);button.timer=setTimeout(()=>label.textContent=before,2000)
});

const contents=[...document.querySelectorAll('.contents a')];
if(contents.length){
 const sections=contents.map(link=>document.querySelector(link.getAttribute('href')));
 const mark=()=>{
  const bottom=innerHeight+scrollY>=document.documentElement.scrollHeight-4;
  let now=bottom?sections.length-1:0;
  if(!bottom)sections.forEach((section,i)=>{if(section.getBoundingClientRect().top<innerHeight/3)now=i});
  contents.forEach((link,i)=>i===now?link.setAttribute('aria-current','true'):link.removeAttribute('aria-current'))
 };
 addEventListener('scroll',mark,{passive:true});addEventListener('resize',mark);mark()
}

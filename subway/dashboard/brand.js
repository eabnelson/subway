// Subway's look, shared by the dashboard, the landing page and the docs.
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const lineColors={
 red:'#d72728',orange:'#ff7622',yellow:'#ffce00',green:'#008047',
 blue:'#0755b8',purple:'#693399',magenta:'#b73288',silver:'#a7a9ac',
 lime:'#86ce3c',sky:'#45b6f5',brown:'#936037',teal:'#007d80'
};
const letters=Intl.Segmenter?new Intl.Segmenter(undefined,{granularity:'grapheme'}):null;
function initial(name){
 const text=name.trim().toUpperCase();
 return (letters?letters.segment(text)[Symbol.iterator]().next().value?.segment:Array.from(text)[0])||''
}
function letterInk(hex){
 const [r,g,b]=hex.slice(1).match(/../g).map(pair=>{
  const v=parseInt(pair,16)/255;
  return v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4
 });
 const luminance=0.2126*r+0.7152*g+0.0722*b;
 return (luminance+0.05)/0.05>=1.05/(luminance+0.05)?'#000':'#fff'
}
function lineBadge(name,color){
 const bg=lineColors[color];
 return '<span class="lineBadge" style="background:'+bg+';color:'+letterInk(bg)+'">'+esc(initial(name))+'</span>'
}
function roundel(mark,label){
 return '<span class="roundel"><svg class="logo '+mark+'" role="img" aria-label="'+label+'"><use href="#mark-'+mark+'"/></svg></span>'
}
const device=kind=>'<img class="device" width="40" height="34" alt="" src="devices/'+kind+'.svg">';
function connectionLabel(label,disc){
 return '<span class="connection"><svg aria-hidden="true"><use href="#mark-'+disc+'"/></svg>'+label+'</span>'
}
const stopDiscs={Paused:'paused','At limit':'unchecked','Not responding':'unchecked',Busy:'unchecked',
 'Sign-in needed':'key','Out of credit':'key','Reconnect Zo':'key'};
function stopStatus(why,chosen){
 if(why)return connectionLabel(why,'disc-'+(stopDiscs[why]||'offline'));
 return connectionLabel(chosen?'Selected':'<span class="standby">Backup</span>','disc-live')
}
// A diagram of the Manhattan subway in the spirit of the 1972 map: only level,
// upright and 45 degree runs, and every line turns somewhere. Each point is a
// place on the page plus a number of lanes, then the lane's distance from the
// inside of the turn there.
function subwayDiagram(w,h,page){
 const lane=Math.max(9,Math.min(17,w/36,h/40)),wide=Math.min(w,h*.95),left=(page-wide)/2;
 const x=(at,k=0)=>left+at*wide+k*lane,y=(at,k=0)=>at*h+k*lane,east=page+lane,off=-lane,top=-lane,south=h+lane;
 const west=.05,eighth=.18,seventh=.36,broadway=.46,village=.5,sixth=.6,union=.7,park=.77,lex=.92;
 // East, then southeast off the page. Lower lanes turn first to stay parallel.
 const slant=(at,row,k)=>{const a=x(at,k-k*Math.SQRT2),b=y(row,k),d=east-a;return [[a,b,1-k],[a+d,b+d]]};
 const purple=.06*h,brown=.07*h,silver=.2*wide;
 return [
  ['red',[[x(west),top],[x(west),y(.26,1),1],[x(seventh),y(.26,1),0],[x(seventh),y(.78),1],[off,y(.78)]],
         [[x(west,1),top],[x(west,1),y(.26),0],[x(seventh,1),y(.26),1],[x(seventh,1),y(.78),0],[east,y(.78)]]],
  ['blue',[[x(eighth),top],[x(eighth),y(.5,1),1],[x(village),y(.5,1),0],[x(village),y(.88),1],[off,y(.88)]],
          [[east,y(.2)],[x(eighth,1),y(.2),1],[x(eighth,1),y(.5),0],[x(village,1),y(.5),1],[x(village,1),y(.88),1],[east,y(.88)]]],
  ['orange',[[off,y(.13)],[x(sixth),y(.13),0],[x(sixth),y(.59,1),1],...slant(.86,.59,1)],
            [[east,y(.2,1)],[x(sixth,1),y(.2,1),0],[x(sixth,1),y(.59),0],...slant(.86,.59,0)]],
  ['yellow',[[east,y(.06)],[x(broadway),y(.06),1],[x(broadway),y(.38,1),1],[x(union),y(.38,1),0],[x(union),south]],
            [[east,y(.06,1)],[x(broadway,1),y(.06,1),0],[x(broadway,1),y(.38),0],[x(union,1),y(.38),1],[x(union,1),y(.71),0],...slant(.86,.71,0)]],
  ['green',[[x(lex),top],[x(lex),y(.53),0],[x(park),y(.53),1],[x(park),south]],
           [[x(lex,1),top],[x(lex,1),y(.53,1),1],[x(park,1),y(.53,1),0],[x(park,1),y(.94),0],[east,y(.94)]]],
  ['purple',[[east,y(.32)-purple],[x(.84),y(.32)-purple,1],[x(.84)-purple,y(.32),1],[off,y(.32)]]],
  ['silver',[[off,y(.45)],[x(.75),y(.45),1],[x(.75)+silver,y(.45)+silver,1],[x(.75)+silver,south]]],
  ['brown',[[east,y(.66)-brown],[x(.96),y(.66)-brown,1],[x(.96)-brown,y(.66),1],[off,y(.66)]]]
 ].map(([color,...lines])=>({color,lane,lines}))
}
// One line of the diagram as a path with rounded turns.
function track(points,lane){
 const n=v=>v.toFixed(1),minus=(a,b)=>[a[0]-b[0],a[1]-b[1]];
 let d='M'+n(points[0][0])+' '+n(points[0][1]);
 for(let i=1;i<points.length-1;i++){
  const [a,b,c]=points.slice(i-1,i+2),p=minus(b,a),q=minus(c,b),u=Math.hypot(...p),v=Math.hypot(...q);
  const cross=p[0]*q[1]-p[1]*q[0],angle=Math.abs(Math.atan2(cross,p[0]*q[0]+p[1]*q[1]));
  const r=(1.6+b[2])*lane,t=r*Math.tan(angle/2);
  d+='L'+n(b[0]-p[0]/u*t)+' '+n(b[1]-p[1]/u*t)+'A'+n(r)+' '+n(r)+' 0 0 '+(cross>0?1:0)+' '+n(b[0]+q[0]/v*t)+' '+n(b[1]+q[1]/v*t)
 }
 return d+'L'+n(points.at(-1)[0])+' '+n(points.at(-1)[1])
}
const trackWidth=lane=>lane-Math.max(1.5,lane*.16);
// A few colors run at a time, on one line or two side by side. When one clears
// the page, another follows. A slower pace starts with the lines already on the page.
function drawLoading(svg,pace=1,most){
 const page=svg.clientWidth,h=svg.clientHeight,w=svg.parentElement.clientWidth,running=new Set(),between=(a,b)=>a+Math.random()*(b-a);
 const trunks=subwayDiagram(w,h,page),speed=(w+h)/3.4;
 svg.setAttribute('viewBox','0 0 '+page+' '+h);
 function depart(wait,first){
  const free=trunks.filter(t=>!running.has(t)),trunk=free[Math.random()*free.length|0],back=Math.random()<.5;
  // Half the time only one of a pair runs.
  const lines=trunk.lines.length>1&&Math.random()<.5?[trunk.lines[Math.random()*2|0]]:trunk.lines;
  let left=lines.length;
  running.add(trunk);
  for(const points of lines){
   const path=document.createElementNS('http://www.w3.org/2000/svg','path');
   path.setAttribute('d',track(points,trunk.lane));path.setAttribute('pathLength',100);
   path.setAttribute('stroke',lineColors[trunk.color]);path.setAttribute('stroke-width',trackWidth(trunk.lane));
   const time=(1.4+path.getTotalLength()/speed*1.5)*pace,start=first&&pace>1?-time*between(.2,.5):wait+between(0,.25);
   path.style.cssText='--time:'+time.toFixed(2)+'s;--wait:'+start.toFixed(2)+'s;--from:'+(back?-101:101)+';--to:'+(back?101:-101);
   path.addEventListener('animationend',()=>{path.remove();if(!--left){running.delete(trunk);depart(between(0,.3))}});
   svg.append(path)
  }
 }
 for(let i=0;i<(most||(w<500?4:5));i++)depart(i*between(.1,.3),true)
}
// Safari can get here before the stylesheet does, when the drawing has no size of its own
// yet, so wait for that. Then draw again whenever the width changes. A phone's address bar
// changes the height while scrolling, so the height does not count.
function keepDrawn(svg,draw){
 let width=0,resized;
 const redraw=()=>{width=svg.clientWidth;svg.replaceChildren();draw()};
 new ResizeObserver(()=>{
  const now=svg.clientWidth;
  if(!now||now===width||!getComputedStyle(svg).getPropertyValue('--drawing'))return;
  clearTimeout(resized);
  if(width)resized=setTimeout(redraw,200);else redraw()
 }).observe(svg)
}

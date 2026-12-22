// The moving map on the landing page, and the current section in the docs.
const map=document.getElementById('map');
if(map){
 drawLoading(map);
 new IntersectionObserver(([band])=>map.parentElement.classList.toggle('resting',!band.isIntersecting)).observe(map)
}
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

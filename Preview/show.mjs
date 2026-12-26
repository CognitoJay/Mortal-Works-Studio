const $=id=>document.getElementById(id);
$('watch').onclick=()=>{$('reel').play().catch(()=>{})};
function button(parent,title,cb,src){
  const b=document.createElement('button');b.title=title;b.setAttribute('aria-label',title);
  if(src){
    const img=new Image();img.loading='lazy';img.alt='';img.src=src;b.append(img);
  }else b.textContent=title;
  b.onclick=cb;$(parent).append(b);return b;
}
function press(list,index){
  Array.from(list.children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
  const item=list.children[index];
  if(item&&list.scrollWidth>list.clientWidth)list.scrollLeft+=item.getBoundingClientRect().left-list.getBoundingClientRect().left-(list.clientWidth-item.clientWidth)/2;
}

const locations=[[["world-nexus","Celestial Nexus"],["world-orrery","Solar Observatory"],["world-citadel","Sky Citadel"],["world-forest","Eternal Forest"]],[["world-moon","Lunar Sanctuary"],["world-abyss","Sunken Kingdom"],["world-forge","Infernal Forge"],["world-neon","Neon Metropolis"],["world-frost","Frozen Cathedral"]]];
function setting(c){
  press($('locations'),c);$('places').replaceChildren();
  locations[c].forEach(([key,title],i)=>{
    const src='Review/R13/'+key+'.png';
    const b=button('places',title,()=>{
      press($('places'),i);$('setArt').src=src;$('setArt').alt=title;
      $('setTitle').textContent=title;$('type').textContent='Nexus art';
    },src);
    const caption=document.createElement('span');caption.textContent=title;b.append(caption);
  });
  $('places').firstElementChild.click();
}
$('locations').onclick=e=>{if(e.target.dataset.cat)setting(+e.target.dataset.cat)};
setting(0);
let started=false;
async function load(){
  if(started)return;started=true;
  try{(await import('./lab.mjs?v=13')).init()}
  catch(err){
    $('loading').hidden=true;$('stats').textContent='3D view unavailable.';
    $('notice').textContent='Enable WebGL 2 in a recent browser and reload. You can still watch the film and explore the lookbook.';
    $('status').textContent='Could not start the 3D view. Check your browser and connection.';
    $('stageInfo').textContent='Live actor preview needs WebGL 2.';
    console.error(err);
  }
}
const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();load()}},{rootMargin:'160px'});
observer.observe($('labFrame'));observer.observe($('stageView'));

function route(){
  if(location.hash==='#lab'||location.hash==='#stage')load();
  if(location.hash.startsWith('#tour/'))location.replace('Lookbook.html');
}
window.addEventListener('hashchange',route);route();

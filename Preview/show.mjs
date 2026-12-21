const shots=[
  ["Face rig", "Place the expression", "Review/Public/01-face-rig.jpg", "I use the geometric overlay to check the eyes and mouth. Dragging a guide changes the expression in the viewport."],
  ["Create", "Start with Elara", "Review/Public/02-create.jpg", "I can go back to the shape of the face after choosing hair, skin tone and makeup."],
  ["Create", "Switch to Cael", "Review/Public/03-create.jpg", "I check the shoulder width, stance and leg length together before fitting the skeleton."],
  ["Wardrobe", "Fit the black singlet", "Review/Public/04-wardrobe.jpg", "I fitted the armholes with the arms out, then checked the trim again with the arms down."],
  ["Wardrobe", "Compare finishes", "Review/Public/05-wardrobe.jpg", "The body, binding and print can take different colors. I can change the surface finish separately."],
  ["Wardrobe", "Preview ink shading", "Review/Public/06-wardrobe.jpg", "This optional screen effect gives both presets stronger outlines and bands of color. GLB retains the regular materials."],
  ["Body rig", "Inspect the skeleton", "Review/Public/07-body-rig.jpg", "I start with an upright GLB and check the fitted shoulders, hips, elbows and knees."],
  ["Body rig", "Check individual fingers", "Review/Public/08-body-rig.jpg", "Small errors at the knuckles show up when the fingers close. The hand guides let me correct the fit."],
  ["Face rig", "Test a smile", "Review/Public/09-face-rig.jpg", "I combine the smile with a raised brow, then check the eyelids and jaw before saving the pose."],
  ["Motion", "Watch the hand close", "Review/Public/10-motion.jpg", "The grip test makes it easy to spot fingers that move together or slide out of place."],
  ["Motion", "Scrub a reach", "Review/Public/11-motion.jpg", "I can stop at the top of a reach to check the shoulder and the bend in the elbow."],
  ["Studio", "Block a scene in Crownfall", "Review/Public/12-studio.jpg", "The imported character carries the selected action onto the terrace. I can change the camera and timing without fitting the rig again."],
  ["Studio", "Move to Beacon Point", "Review/Public/13-studio.jpg", "The same actor and action on a coastal set. A change of light and framing gives the movement a different context."],
  ["Export", "Keep a rigged copy", "Review/Public/14-export.jpg", "I export the fitted character and its clips as GLB. A recorded scene is a separate output."]
];
const $=id=>document.getElementById(id);
const portrait=$('portrait'),viewer=$('viewer'),film=$('film'),large=$('large');
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let paused=reduced.matches, visible=true;
function syncPortrait(){
  $('motion').textContent=(paused?'▶':'Ⅱ')+'   Face rig   /   Elara';
  $('motion').setAttribute('aria-label',(paused?'Play':'Pause')+' face animation');
  if(paused||!visible||viewer.open)portrait.pause();
  else portrait.play().catch(()=>{if(visible&&!viewer.open&&!paused){paused=true;syncPortrait()}});
}
$('motion').onclick=()=>{paused=!paused;syncPortrait()};
new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;syncPortrait()}).observe(portrait);
syncPortrait();
function openViewer(movie){
  film.hidden=!movie;large.hidden=movie;viewer.showModal();syncPortrait();
  if(movie){film.currentTime=0;film.play().catch(()=>{})}
}
$('watch').onclick=()=>openViewer(true);
$('close').onclick=()=>viewer.close();
viewer.onclick=e=>{if(e.target===viewer)viewer.close()};
viewer.onclose=()=>{film.pause();syncPortrait();if(location.hash==='#film')history.replaceState(null,'','#home')};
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
const chapters=[...new Set(shots.map(row=>row[0]))];
let current=0;
function show(i){
  current=(i+shots.length)%shots.length;
  const [kind,title,src,note]=shots[current];
  $('screen').src=src;$('screen').alt=title;
  $('tourCount').textContent=String(current+1).padStart(2,'0')+' / '+shots.length+'   ·   '+kind;
  $('shotTitle').textContent=title;$('shotNote').textContent=note;
  press($('strip'),current);press($('chapters'),chapters.indexOf(kind));
  if(viewer.open&&!large.hidden){large.src=src;large.alt=title}
}
chapters.forEach(c=>button('chapters',c,()=>show(shots.findIndex(r=>r[0]===c))));
shots.forEach(([,title,src],i)=>button('strip',title,()=>show(i),src));
$('prev').onclick=()=>show(current-1);$('next').onclick=()=>show(current+1);
$('zoomShot').onclick=()=>{openViewer(false);show(current)};
function arrows(e){
  if(!['ArrowLeft','ArrowRight'].includes(e.key)||viewer.open&&!film.hidden)return;
  e.preventDefault();show(current+(e.key==='ArrowLeft'?-1:1));
}
document.querySelector('.tour').onkeydown=viewer.onkeydown=arrows;
show(0);
const locations=[
  [['crown','Crownfall'],['court','Moon Court'],['hall','Bell Hall'],['quay','Private Quay'],['fort','Watch Pier'],['span','Red Span'],['vault','Rock Vault'],['headland','Beacon Point'],['booth','Soundstage']],
  [['kingdom','Crownfall Overlook'],['violet','Midnight Line'],['terrace','Sky Terrace'],['blossom','Cloud Terrace'],['tidal','The Glass Deep'],['orrery','The Astrarium'],['tavern','The Copper Net'],['eclipse','Crown of Ash']]
];
function setting(c){
  press($('locations'),c);$('places').replaceChildren();
  locations[c].forEach(([key,title],i)=>{
    const src='Preview/assets/'+key+'.webp';
    const b=button('places',title,()=>{
      press($('places'),i);$('setArt').src=src;$('setArt').alt=title;
      $('setTitle').textContent=title;$('type').textContent=c?'Backdrop':'3D set';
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
  try{(await import('./lab.mjs?v=4')).init()}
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
  const page=location.hash.match(/^#tour\/(\d+)$/);
  if(page){
    show(Math.min(shots.length,Math.max(1,Number(page[1])))-1);
    $('tour').scrollIntoView({block:'start',behavior:'instant'});
  }
  if(location.hash==='#lab'||location.hash==='#stage')load();
  if(location.hash==='#film'&&!viewer.open)openViewer(true);
}
window.addEventListener('hashchange',route);route();

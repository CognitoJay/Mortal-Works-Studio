import * as T from './vendor/three.mjs';
import {stage} from './stage.mjs?v=5';
import {catalog,take} from './motion.mjs';
import {checkGLB,unpack,guides,build,pose,rest,clips,bodyNames,faceNames,H} from './fit.mjs?v=2';

const $=id=>document.getElementById(id);
const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
const channelNames={Smile:'Smile',JawOpen:'Jaw open',BrowRaise:'Raise brows',Blink:'Blink',turn:'Turn head',lift:'Raise arms',bend:'Bend elbows',step:'Lift knee'};
const pair=new Set(['Shoulder','Elbow','Wrist','Knee','Ankle','Eye','Brow','Corner']);
const examples={elara:'Elara',cael:'Cael'};
const paint=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
function select(id,field,key){
  for(const b of $(id).children)b.setAttribute('aria-pressed',String(b.dataset[field]===key));
}
function dispose(fit){
  if(!fit)return;
  fit.objects.forEach(o=>o.geometry.dispose());fit.sk?.rig.dispose();
}
function release(model){
  const used=new Set();
  for(const {mat,geo} of model?.parts??[]){
    geo.dispose();
    for(const tex of Object.values(mat))if(tex?.isTexture&&!used.has(tex)){
      used.add(tex);tex.dispose();tex.image?.close?.();
    }
    mat.dispose();
  }
}

export function init(){
  const box=$('viewport'),canvas=$('guide'),ctx=canvas.getContext('2d');
  const renderer=new T.WebGLRenderer({canvas:$('view'),antialias:true,alpha:true});
  const scene=new T.Scene(),cam=new T.OrthographicCamera(-1,1,1,-1,.01,30);
  const orbit=new T.OrbitControls(cam,$('view'));
  orbit.minZoom=.46;orbit.maxZoom=8;orbit.enabled=false;orbit.enablePan=true;
  scene.add(new T.HemisphereLight(0xeaf4ff,0xf3dedc,1.68));
  function light(color,power,x,y,z){
    const l=new T.DirectionalLight(color,power);l.position.set(x,y,z);scene.add(l);
  }
  light(0xffede1,2.06,-2.6,3.1,3.9);
  light(0xb9dcff,.74,2,1,2);
  light(0x429fff,4.4,2.3,1,-2.2);
  light(0xffccaa,1.3,-1,2,-3);
  const ink={value:0};
  function inkShader(shader){
    shader.uniforms.inkMode=ink;
    shader.fragmentShader='uniform float inkMode;\n'+shader.fragmentShader.replace('#include <opaque_fragment>',[
      'if(inkMode>0.5){',
      '  float y=dot(outgoingLight,vec3(.2126,.7152,.0722));',
      '  float tone=floor(sqrt(max(0.0,y))*7.0+.45)/7.0;',
      '  outgoingLight=mix(vec3(y),outgoingLight,1.23)*tone*tone/max(.008,y);',
      '  outgoingLight*=mix(.12,1.0,smoothstep(.15,.27,abs(dot(normal,normalize(vViewPosition)))));',
      '}','#include <opaque_fragment>'
    ].join('\n'));
  }
  let model,fit,g,actor,mode='both',view='face',framing='face',w=0,h=0,ratio=1;
  let ready=false,busy=false,pending=false,playing=false,begin=0,onScreen=true;
  let values={...rest},handles=[],drag=null;
  let library=[],current=null,cursor=0,loading=false;
  const shelf=$('shelf'),pick=$('performance'),scrub=$('scrub');
  function updateTime(t){
    cursor=t;
    if(!current)return;
    scrub.value=Math.round(t*30);
    $('timecode').textContent=t.toFixed(2)+' / '+current.clip.duration.toFixed(2)+' s';
  }
  async function loadLibrary(){
    if(loading||library.length)return;
    loading=true;
    try{
      const res=await fetch(new URL('./motions.bin',import.meta.url));
      if(!res.ok)throw Error('Missing motion bank');
      library=catalog(await res.arrayBuffer());
      shelf.replaceChildren(new Option('Custom pose',''));
      for(const group of new Set(library.map(e=>e.group))){
        shelf.add(new Option(group+'  ('+library.filter(e=>e.group===group).length+')',group));
      }
      $('bankCount').textContent=library.length+' clips';
    }catch{
      shelf.replaceChildren(new Option('Motions unavailable',''));
      hint('Build the rig again to retry. Pose controls remain available.');
    }finally{loading=false;refresh()}
  }
  function clearMotion(){
    current?.reset();current=null;cursor=0;
    $('allMotions').checked=false;shelf.selectedIndex=0;pick.hidden=true;scrub.hidden=true;
    $('timecode').textContent='';$('sliders').hidden=false;
    if(fit)fit.group.position.set(0,0,0);
    $('play').textContent='Test motion';
  }
  function showTake(t){
    current.sample(t);
    // Keep the actor in frame while leaving the clip's root path untouched.
    const p=fit.sk.bones[0].position,origin=fit.sk.points[0];
    fit.group.position.set(origin.x-p.x,0,origin.z-p.z);
    fit.group.updateMatrixWorld(true);
  }
  function choose(){
    stop();preview.hide();current?.reset();fit.group.position.set(0,0,0);
    values={...rest};pose(fit,values);controls();
    current=take(fit,library.find(e=>e.name===pick.value));
    scrub.max=Math.round(current.clip.duration*30);
    pick.hidden=false;scrub.hidden=false;$('sliders').hidden=true;
    $('displayGuides').checked=false;setView('body');
    hint('Drag to scrub or play the clip. Export keeps this motion.');
    status(shelf.value==='In place'?'Horizontal travel removed.':'The camera follows the hips. Export preserves travel.');
    updateTime(0);showTake(0);$('play').textContent='Play clip';draw();
  }
  shelf.onchange=()=>{
    if(!shelf.value){$('reset').click();return}
    pick.replaceChildren(...library.filter(e=>e.group===shelf.value).map(e=>new Option(e.name.replace(/_InPlace$/,'').replaceAll('_',' '),e.name)));
    choose();
  };
  pick.onchange=choose;
  scrub.oninput=()=>{stop();updateTime(scrub.valueAsNumber/30);showTake(cursor);draw()};
  const preview=stage(renderer,scene,draw,async()=>{
    if(busy||!model)return false;
    if(!ready)await $('solve').onclick();
    if(!ready)return false;
    stop();
    if(!current&&!Object.values(values).some(Boolean)){
      values=demonstration();$('displayGuides').checked=false;controls();refresh();
    }
    return true;
  });
  const status=t=>{$('status').textContent=t};
  const hint=t=>{$('notice').textContent=t};
  const body=()=>mode!=='face',face=()=>mode!=='body';
  const guided=()=>view!=='free'&&$('displayGuides').checked;
  function replace(next){
    if(fit){scene.remove(fit.group);dispose(fit)}
    fit=next;scene.add(fit.group);
  }
  function refresh(){
    for(const b of document.querySelectorAll('#labFrame button,#labFrame input'))b.disabled=busy;
    for(const b of document.querySelectorAll('#sliders input,#play,#reset,#export'))b.disabled=busy||!ready;
    $('repertoire').hidden=!ready||!fit?.sk;
    $('allRow').hidden=!library.length;
    shelf.disabled=busy||!ready||!library.length;pick.disabled=busy||!ready;
    $('solve').disabled=busy||!model;$('resetGuides').disabled=busy||!model;
    for(const b of document.querySelectorAll('#zoom button'))b.disabled=busy||b.dataset.view==='face'&&!face()||b.dataset.view==='body'&&!body();
    $('displayGuides').disabled=busy||view==='free';
    $('resetGuides').hidden=!guided();
    $('guideHint').textContent=view==='free'?'Drag to orbit · Scroll to zoom':guided()?'Drag the landmarks':ready?'Rig fitted':'Front view';
    $('stats').textContent=model?model.count.toLocaleString('en-US')+' vertices':'Choose a character';
    canvas.classList.toggle('edit',guided()&&!busy);
    preview.sync(busy,!!model);
    orbit.enabled=view==='free'&&!busy;
    select('kind','mode',mode);select('zoom','view',view);select('people','actor',actor);
    draw();
  }
  function wait(msg){
    busy=!!msg;$('loading').hidden=!busy;
    $('loading').querySelector('b').textContent=msg||'';
    refresh();
  }
  function frame(reset=true){
    w=box.clientWidth;h=box.clientHeight;if(!w||!h)return;
    ratio=Math.min(devicePixelRatio||1,2);
    renderer.setPixelRatio(ratio);renderer.setSize(w,h,false);
    canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);ctx.setTransform(ratio,0,0,ratio,0,0);
    const aspect=w/h,head=framing==='face';
    const height=head?Math.max(.398,.248/aspect):Math.max(2.21,((model?.width||1)+.22)/aspect);
    cam.top=height/2;cam.bottom=-cam.top;cam.right=cam.top*aspect;cam.left=-cam.right;
    if(reset){
      const cy=head?1.603:H/2;
      orbit.target.set(0,cy,0);cam.position.set(0,cy,4);cam.zoom=1;cam.up.set(0,1,0);
      cam.lookAt(orbit.target);orbit.update();
    }
    cam.updateProjectionMatrix();cam.updateMatrixWorld();draw();
  }
  function setView(next){
    view=next;
    if(next!=='free'){framing=next;frame()}
    refresh();
  }
  new ResizeObserver(()=>frame(false)).observe(box);
  new IntersectionObserver(([e])=>{onScreen=e.isIntersecting;if(onScreen)draw()}).observe(box);
  orbit.addEventListener('change',draw);
  function draw(){
    if(pending||(!onScreen&&!preview.active))return;pending=true;
    requestAnimationFrame(now=>{
      pending=false;
      if(!fit||busy)return;
      const sample=t=>{
        if(current){showTake(t);return}
        const a=.5-.5*Math.cos(Math.PI*clamp(t<1.7?t/.8:(2.6-t)/.9,0,1));
        const v={};for(const k in values)v[k]=values[k]*a;
        pose(fit,v);
      };
      if(preview.active&&ready){
        preview.render(now,sample,current?.clip.duration||2.6);
        if(current)showTake(cursor);else pose(fit,values);
      }
      if(!onScreen)return;
      if(playing){
        const t=Math.max(0,(now-begin)*.001);
        if(current){
          updateTime(Math.min(current.clip.duration,t));sample(cursor);
          if(t>=current.clip.duration){playing=false;$('play').textContent='Replay'}
        }else sample(t%2.6);
        if(playing)draw();
      }
      renderer.render(scene,cam);drawGuides();
    });
  }
  function point(p,side=1){
    const v=new T.Vector3(p[0]*side,p[1],p[2]).project(cam);
    return [(v.x+1)*w/2,(1-v.y)*h/2];
  }
  function drawGuides(){
    ctx.clearRect(0,0,w,h);handles=[];
    if(!guided())return;
    const facial=view==='face';
    ctx.save();ctx.lineWidth=1.25;
    function line(path,stroke='#6ff5ffb3'){
      ctx.beginPath();path.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.strokeStyle=stroke;ctx.stroke();
    }
    for(const k of facial?faceNames:bodyNames)for(const side of pair.has(k)?[1,-1]:[1]){
      const [x,y]=point(g[k],side);handles.push({k,side,x,y});
    }
    if(facial){
      // Half-face contours follow the adjustable eye, brow, mouth and chin.
      const [cx,cy]=point(g.Chin),[ex,ey]=point(g.Eye),[bx,by]=point(g.Brow);
      const [lx,ly]=point(g.Lip),[mx,my]=point(g.Corner),[nx,ny]=point(g.Nose);
      const half=Math.max(20,(ex-cx)*2.05);
      const rows=[[by-half*.56,.83],[by,.99],[ey,1],[ny,.91],[my,.82],[ly+(cy-ly)*.5,.63],[cy,.15]];
      const mesh=rows.map(([y,r],i)=>Array.from({length:9},(_,j)=>{
        const f=j/8;return [cx+f*half*r,y+half*f*f*(i<3?.12:-.23)];
      }));
      for(const row of mesh)line(row,'#52ceff68');
      for(let i=0;i<=8;i++)line(mesh.map(row=>row[i]),'#52ceff68');
      for(const s of [1,-1]){
        const x=cx+s*(ex-cx),dx=(ex-cx)*.59,lip=cx+s*(mx-cx);
        line([[cx+s*(bx-cx)*.47,by+4],[cx+s*(bx-cx),by],[cx+s*(bx-cx)*1.55,by+4]]);
        line([[x-dx,ey],[x,ey-dx*.36],[x+dx,ey],[x,ey+dx*.28],[x-dx,ey]]);
        line([[nx,ny],[lx,ly],[lip,my],[lx,ly+(cy-ly)*.24],[cx,cy]]);
      }
    }else{
      const path=(s,...keys)=>line(keys.map(k=>point(g[k],s)));
      path(1,'Head','Neck','Chest','Spine','Hips');
      for(const s of [1,-1]){path(s,'Neck','Shoulder','Elbow','Wrist');path(s,'Hips','Knee','Ankle')}
    }
    for(const {x,y,k} of handles){
      ctx.beginPath();ctx.arc(x,y,drag?.k===k?6:4.8,0,Math.PI*2);
      ctx.shadowBlur=10;ctx.shadowColor='#069dff';ctx.fillStyle=drag?.k===k?'#fff':'#05bfff';ctx.fill();
      ctx.lineWidth=1.6;ctx.strokeStyle='#d0ffff';ctx.stroke();ctx.shadowBlur=0;
    }
    ctx.restore();
  }

  function stop(){
    playing=false;$('play').textContent='▶ Test motion';
    if(current){$('play').textContent='Play clip';showTake(cursor);draw();return}
    if(ready)pose(fit,values);
    draw();
  }
  function controls(){
    $('sliders').replaceChildren();
    for(const [key,label] of Object.entries(channelNames)){
      const isBody=key[0]===key[0].toLowerCase();
      if(isBody?!body():!face())continue;
      const row=document.createElement('label'),input=document.createElement('input'),amount=document.createElement('output');
      input.type='range';input.min=key==='turn'?-1:0;input.max=1;input.step=.01;input.value=values[key];
      input.setAttribute('aria-label',label);input.disabled=!ready;amount.textContent=values[key].toFixed(2);
      row.append(label,amount,input);$('sliders').append(row);
      input.oninput=()=>{
        values[key]=input.valueAsNumber;amount.textContent=values[key].toFixed(2);stop();
        $('displayGuides').checked=false;
        if(view!=='free'&&key!=='turn'&&view!==(isBody?'body':'face'))setView(isBody?'body':'face');
        else refresh();
        hint('Test this pose or export it as a take.');
      };
    }
  }
  function edit(reset=false){
    stop();preview.hide();clearMotion();values={...rest};ready=false;
    if(!model)return;
    if(reset)g=guides(model,actor);
    if(fit?.sk||fit?.targets.length||reset)replace(build(model,g,{face:false,body:false}));
    $('displayGuides').checked=true;
    hint('Build a rig to unlock the controls.');
    status('Move a blue guide to adjust both sides. Build the rig when the guides line up.');
    controls();refresh();
  }
  function nearest(e){
    const r=canvas.getBoundingClientRect();
    let best=e.pointerType==='mouse'?14:23,found=null;
    for(const q of handles){
      const d=Math.hypot(q.x+r.left-e.clientX,q.y+r.top-e.clientY);
      if(d<best){found=q;best=d}
    }
    return found;
  }
  canvas.onpointerdown=e=>{
    if(busy||!guided()||drag)return;
    const hit=nearest(e);if(!hit)return;
    if(ready)edit();
    drag=hit;canvas.setPointerCapture(e.pointerId);
    $('guideHint').textContent=hit.k;draw();
  };
  canvas.onpointermove=e=>{
    if(!drag){
      const near=nearest(e);
      canvas.style.cursor=near?'grab':'default';
      if(guided())$('guideHint').textContent=near?.k||'Drag the landmarks';return;
    }
    canvas.style.cursor='grabbing';
    const {k}=drag,r=canvas.getBoundingClientRect();
    const v=new T.Vector3((e.clientX-r.left)*2/w-1,1-(e.clientY-r.top)*2/h,0).unproject(cam);
    if(pair.has(k))g[k][0]=clamp(v.x*drag.side,.006,view==='face'?.104:.96);
    g[k][1]=clamp(v.y,view==='face'?1.42:.025,H);
    draw();
  };
  canvas.onlostpointercapture=()=>{drag=null;refresh()};
  $('resetGuides').onclick=()=>edit(true);
  $('displayGuides').onchange=()=>{
    if(guided()&&ready){stop();clearMotion();preview.hide();values={...rest};pose(fit,values);controls();hint('Move a guide to refit, or adjust a control to pose.')}
    refresh();
  };
  $('ink').onchange=()=>{ink.value=Number($('ink').checked);draw()};
  $('zoom').onclick=e=>{if(e.target.dataset.view)setView(e.target.dataset.view)};
  $('kind').onclick=e=>{
    const next=e.target.dataset.mode;if(!next||next===mode)return;
    mode=next;edit();setView(mode==='body'?'body':'face');controls();
  };
  function expand(){
    const full=$('labFrame').classList.toggle('expanded');
    $('fullscreen').title=full?'Exit expanded view':'Expand the rig lab';
    $('fullscreen').setAttribute('aria-label',$('fullscreen').title);
    $('fullscreen').textContent=full?'×':'⛶';
    if(full)$('labFrame').scrollTop=0;
    frame(false);
  }
  $('fullscreen').onclick=expand;
  window.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('labFrame').classList.contains('expanded'))expand()});
  const manager=new T.LoadingManager();
  manager.setURLModifier(url=>{if(!url.startsWith('blob:'))throw Error('Only embedded images are allowed.');return url});
  async function load(id,file){
    if(busy)return;
    stop();wait('Loading '+(examples[id]||'your GLB')+'…');
    try{
      let buf;
      if(file){
        if(file.size>64*1024*1024)throw Error('Choose a GLB smaller than 64 MB.');
        buf=await file.arrayBuffer();
      }else{
        const res=await fetch(new URL('./assets/'+id+'.mwz',import.meta.url));
        if(!res.ok)throw Error('Model unavailable. Retry or choose a local file.');
        buf=await res.arrayBuffer();
        if(new Uint8Array(buf)[0]===31){
          const data=new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'));
          buf=await new Response(data).arrayBuffer();
        }
      }
      checkGLB(buf);
      const gltf=await new T.GLTFLoader(manager).parseAsync(buf,'');
      const next=unpack(gltf.scene,gltf.parser);
      for(const {mat} of next.parts)if(mat.isMeshStandardMaterial)mat.onBeforeCompile=inkShader;
      const previous=model;
      model=next;actor=id;$('modelName').textContent=examples[id]||file.name.replace(/\.glb$/i,'').slice(0,42);
      edit(true);release(previous);
      setView(mode==='body'||(file&&mode==='both')?'body':'face');
    }catch(e){
      status('Could not load the model. '+String(e.message).slice(0,155));
      hint(model?'Your previous character is still here.':'Choose another character or open a supported GLB.');
    }finally{wait('')}
  }
  $('people').onclick=e=>{const id=e.target.closest('button')?.dataset.actor;if(id)load(id)};
  $('choose').onclick=()=>$('upload').click();
  $('upload').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)load('custom',f)};
  function demonstration(){
    return {...rest,...(face()?{Smile:.78,JawOpen:.21,BrowRaise:.29}:{}),...(body()?{turn:.23,lift:.44,bend:.37}:{})};
  }
  function describe(){
    return [fit.sk&&fit.sk.bones.length+' joints',fit.targets.length&&'4 expressions'].filter(Boolean).join(' + ');
  }
  $('solve').onclick=async()=>{
    stop();clearMotion();preview.hide();wait('Fitting '+(mode==='both'?'body and face':mode)+'…');await paint();
    try{
      const next=build(model,g,{body:body(),face:face()});
      replace(next);ready=true;if(fit.sk)loadLibrary();values=demonstration();$('displayGuides').checked=false;
      controls();pose(fit,values);
      hint(describe()+'. Try a slider or play the take.');
      status('Rig ready. Use Orbit to inspect the result from another angle.');
    }catch(e){status(e.message);hint('Check the guide positions and try again.')}
    finally{wait('')}
  };
  $('play').onclick=()=>{
    if(playing){stop();return}
    if(current){
      if(cursor>=current.clip.duration)updateTime(0);
      begin=performance.now()-cursor*1000;playing=true;$('play').textContent='Pause';draw();return;
    }
    if(!Object.values(values).some(Boolean)){values=demonstration();controls()}
    $('displayGuides').checked=false;refresh();
    begin=performance.now();playing=true;$('play').textContent='Ⅱ Stop';draw();
  };
  $('reset').onclick=()=>{stop();preview.hide();clearMotion();values={...rest};pose(fit,values);controls();hint('At rest. Set a pose to include an animation.');draw()};
  $('cancelFile').onclick=()=>$('delivery').close();
  $('delivery').onclose=()=>{
    const url=$('saveFile').href;
    $('saveFile').removeAttribute('href');setTimeout(()=>URL.revokeObjectURL(url),30000);
  };
  $('saveFile').onclick=()=>setTimeout(()=>$('delivery').close(),0);
  $('export').onclick=async()=>{
    stop();wait('Writing GLB…');await paint();
    try{
      const all=!!fit.sk&&library.length===137&&$('allMotions').checked;
      if(current){current.reset();fit.group.position.set(0,0,0);fit.group.updateMatrixWorld(true)}
      if(all)pose(fit,rest);
      const animations=all?library.map(e=>take(fit,e).clip):current?[current.clip]:clips(fit,values);
      const data=await new T.GLTFExporter().parseAsync(fit.group,{binary:true,animations,trs:true,maxTextureSize:2048});
      // Check the serialized file before offering it for download.
      const header=new DataView(data);
      const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,header.getUint32(12,true))));
      const joints=doc.skins?.[0]?.joints.length||0;
      const morphs=Math.max(...doc.meshes.map(m=>m.primitives[0].targets?.length||0));
      if(header.getUint32(8,true)!==data.byteLength||joints!==(body()?21:0)||morphs!==(face()?4:0)||
        (doc.animations?.length||0)!==animations.length)throw Error('Export check failed. Rebuild the rig and try again.');
      const summary=describe()+(all?' / 137 clips':current?' / '+current.clip.name+' / '+current.clip.duration.toFixed(2)+' s':animations.length?' · 2.6 s take':' · neutral pose')+' · '+(data.byteLength/1048576).toFixed(1)+' MB';
      const a=$('saveFile'),name=$('filename');
      a.href=URL.createObjectURL(new Blob([data],{type:'model/gltf-binary'}));
      name.value='Mortal-Works-'+(examples[actor]||'Character')+(all?'-Library':current?'-'+current.clip.name:'');
      name.oninput=()=>{a.download=(name.value.trim().replace(/[<>:"/\\|?*]/g,'-').replace(/\.glb$/i,'')||'Character')+'.glb'};
      name.oninput();
      $('contents').textContent=summary;
      $('delivery').showModal();status('GLB checked · '+summary);
    }catch(e){status('Could not export this rig. '+String(e.message).slice(0,135))}
    finally{if(current)showTake(cursor);else pose(fit,values);wait('')}
  };
  frame();controls();load('elara');
}

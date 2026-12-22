import {OrthographicCamera} from './vendor/three.mjs';

const $=id=>document.getElementById(id);

// Reuse the lab's current skinned mesh. The background stays a still image.
// Keep actor height relative to the frame and pin the lowest rest point to the floor.
export function stage(renderer,scene,draw,prepare){
  const canvas=$('performer'),box=$('stageView'),ctx=canvas.getContext('2d');
  const camera=new OrthographicCamera(-1,1,1,-1,.01,30);
  const button=$('perform'),clear=$('clearStage'),info=$('stageInfo');
  const x=$('locationX'),scale=$('actorSize'),speed=$('speed');
  let visible=false,paused=true,elapsed=0,last=0,dragging=false;
  function sync(busy,loaded){
    button.disabled=busy||!loaded;clear.disabled=busy||canvas.hidden;
    button.textContent=paused?'▶ Play on set':'Ⅱ Pause take';
    info.textContent=busy?'Preparing the actor…':loaded?
      $('modelName').textContent+' · '+(canvas.hidden?'Play the current take or try the starter pose.':'Preview only. GLB export keeps the rig and motion.'):'Choose a supported character in the rig lab.';
  }
  function hide(){
    paused=true;canvas.hidden=true;elapsed=0;last=0;
    sync(false,true);
  }
  clear.onclick=hide;
  button.onclick=async()=>{
    if(!paused){paused=true;last=0;sync(false,true);return}
    if(!await prepare()){
      info.textContent='Check the guides in the rig lab and rebuild your character.';return;
    }
    paused=false;canvas.hidden=false;last=0;sync(false,true);draw();
  };
  function place(e){
    const r=canvas.getBoundingClientRect();
    x.value=Math.round(100*(e.clientX-r.left)/r.width);draw();
  }
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);dragging=true;place(e)};
  canvas.onpointermove=e=>{if(dragging)place(e)};
  canvas.onlostpointercapture=()=>{dragging=false};
  x.oninput=scale.oninput=draw;
  new ResizeObserver(draw).observe(box);
  new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting;last=0;if(visible)draw();
  }).observe(box);
  function render(now,setPose,duration){
    const w=box.clientWidth,h=box.clientHeight;
    if(!w||!h)return;
    const ratio=Math.min(devicePixelRatio||1,2);
    if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
      canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
    }
    ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
    const ground=.88,at=x.valueAsNumber/100,size=scale.valueAsNumber/100;
    const height=1.78/size,width=height*w/h;
    camera.left=-at*width;camera.right=(1-at)*width;
    camera.top=ground*height;camera.bottom=-(1-ground)*height;
    camera.position.set(0,0,4);camera.updateProjectionMatrix();
    if(!paused){
      if(last)elapsed+=(now-last)*.001*Number(speed.value);
      last=now;draw();
    }
    setPose(elapsed%duration);renderer.render(scene,camera);
    ctx.save();ctx.translate(w*at,h*ground);ctx.scale(h*size*.27,h*size*.045);
    const shadow=ctx.createRadialGradient(0,0,0,0,0,1);
    shadow.addColorStop(0,'rgba(3,6,16,.66)');shadow.addColorStop(1,'rgba(3,6,16,0)');
    ctx.fillStyle=shadow;ctx.fillRect(-1,-1,2,2);ctx.restore();
    ctx.drawImage(renderer.domElement,0,0,w,h);
  }
  return {sync,hide,render,get active(){return visible&&!canvas.hidden}};
}

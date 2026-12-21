// Mortal Works Studio | Web fitter. Body coordinates in metres, Y up, +Z faces the viewer.
// The scene is normalised to a height of 1.78 while fitting. Left is the actor's left.
import * as T from './vendor/three.mjs';
const {Vector3:V}=T;
export const H=1.78;
const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v));
const smooth=(a,b,v)=>{const t=clamp((v-a)/(b-a));return t*t*(3-2*t)};
export const names=['Smile','JawOpen','Blink','BrowRaise'];
export const bodyNames=['Hips','Spine','Chest','Neck','Head','Shoulder','Elbow','Wrist','Knee','Ankle'];
export const faceNames=['Brow','Eye','Nose','Lip','Corner','Chin'];

export function checkGLB(buf) {
  if(buf.byteLength<28||buf.byteLength>64*1024*1024)throw Error('Choose a GLB smaller than 64 MB.');
  const view=new DataView(buf),u=i=>view.getUint32(i,true);
  if(u(0)!==0x46546c67||u(4)!==2||u(8)!==buf.byteLength||u(16)!==0x4e4f534a||u(12)>8e6)throw Error('Use a binary glTF 2.0 file.');
  const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,20,u(12))));
  if(!doc.meshes?.length || doc.buffers?.length!==1 || doc.buffers[0].uri!=null || doc.images?.some(i=>i.uri!=null||!['image/jpeg','image/png','image/webp'].includes(i.mimeType)))
    throw Error('Use one self-contained GLB with embedded PNG, JPEG or WebP textures.');
  if(doc.skins?.length||doc.animations?.length||doc.nodes?.some(n=>n.skin!=null))throw Error('This model already has a rig or animation. Use a static, unrigged GLB.');
  if(doc.extensionsRequired?.some(e=>!['KHR_materials_unlit','KHR_materials_specular','KHR_texture_transform','KHR_materials_emissive_strength','KHR_mesh_quantization'].includes(e)))throw Error('Re-export without compression or required extensions.');
  if(doc.nodes?.length>512 ||doc.meshes.length>128||doc.images?.length>40||doc.accessors?.some(a=>a.count>3000000||a.sparse))throw Error('Use a smaller character without sparse accessors.');
  let count=0;
  for(const m of doc.meshes)for(const p of m.primitives){
    if(p.mode!=null&&p.mode!==4||p.attributes.JOINTS_0!=null||p.attributes.WEIGHTS_0!=null||p.targets?.length)
      throw Error('Use a neutral triangle mesh without weights or shape keys.');
    count+=doc.accessors[p.attributes.POSITION].count;
  }
  if(!Number.isSafeInteger(count)||count<20||count>550000)throw Error('Choose a character with 20 to 550,000 vertices.');
  // The browser never follows URLs embedded in a model.
  const walk=v=>{
    if(!v||typeof v!=='object')return;
    for(const [k,val] of Object.entries(v)){
      if(k==='uri'||k==='__proto__'||k==='EXT_mesh_gpu_instancing'||k==='KHR_draco_mesh_compression'||k==='EXT_meshopt_compression')throw Error('Remove linked resources, instancing and compression.');
      walk(val);
    }
  };
  walk(doc);
  return count;
}

export function unpack(scene,parser) {
  scene.updateMatrixWorld(true);
  const parts=[],bounds=new T.Box3();
  let count=0;
  scene.traverse(o=>{
    if(!o.isMesh)return;
    const geo=o.geometry.clone();
    if(Array.isArray(o.material)||o.isSkinnedMesh||!geo.attributes.position)throw Error('Use static meshes with one material per primitive.');
    geo.applyMatrix4(o.matrixWorld);
    if(o.matrixWorld.determinant()<0){
      if(!geo.index)geo.setIndex(Array.from({length:geo.attributes.position.count},(_,i)=>i));
      const a=geo.index.array;for(let i=0;i<a.length;i+=3)[a[i],a[i+2]]=[a[i+2],a[i]];
    }
    if(!geo.attributes.normal)geo.computeVertexNormals();
    geo.computeBoundingBox();bounds.union(geo.boundingBox);
    count+=geo.attributes.position.count;
    const mat=o.material;mat.side=T.DoubleSide;
    const source=parser?.associations?.get(o)?.meshes;
    const meshName=parser?.json?.meshes[source]?.name||'';
    parts.push({geo,mat,label:[meshName,o.name||'Surface'].join(' ')});
  });
  if(!count||count>550000)throw Error('Use a single static character under 550,000 vertices.');
  const center=bounds.getCenter(new V()),size=bounds.getSize(new V());
  if(!Number.isFinite(size.length())||size.y<1e-5 || size.x>size.y*1.85)throw Error('Make sure the model is upright and facing +Z.');
  const scale=H/size.y;
  for(const p of parts){
    p.geo.translate(-center.x,-bounds.min.y,-center.z).scale(scale,scale,scale);
    p.geo.computeBoundingBox();
  }
  return {parts,count,scale,center,depth:size.z*scale,width:size.x*scale};
}

export function guides(model,actor) {
  const male=actor==='cael',sample=male||actor==='elara',t=clamp((model.width-.9)/.81);
  const elbow=(male?.305:.247)+t*.178,wrist=(male?.397:.354)+t*.406;
  // Find the local torso mid-depth without letting hair or shoes move the whole spine.
  let lo=Infinity,hi=-Infinity;
  for(const {geo} of model.parts){
    const a=geo.attributes.position;
    for(let i=0;i<a.count;i+=4){
      if(Math.abs(a.getX(i))>.095||Math.abs(a.getY(i)-1.09)>.07)continue;
      lo=Math.min(lo,a.getZ(i));hi=Math.max(hi,a.getZ(i));
    }
  }
  const z=sample?(male?-.025:-.05):Number.isFinite(lo+hi)?(lo+hi)/2:0;
  const y=male?1.655:1.641,l=male?1.585:1.578;
  const faceZ=z+(male?.125:.115);
  const g={Hips:[0,.916,z],Spine:[0,1.122,z-.006],Chest:[0,1.288,z-.009],Neck:[0,1.445,z],Head:[0,1.534,z+.007],
    Shoulder:[male?.196:.16,1.411,z-.006],Elbow:[elbow,1.18+.223*t,z+(male?.001:-.03)],Wrist:[wrist,.975+.42*t,z+(male?.078:.027)],
    Knee:[male?.132:.11,.512,z+.012],Ankle:[male?.14:.13,.114,z-.024],
    Eye:[.032,y,faceZ],Brow:[.034,y+.024,faceZ],Nose:[0,y-.032,faceZ+.025],Lip:[0,l,faceZ+.009],Corner:[.025,l+.002,faceZ+.002],Chin:[0,l-.038,faceZ-.004]};
  if(!sample){
    const half=model.width/2;
    g.Shoulder[0]=clamp(half*.45,.149,.214);
    g.Wrist[0]=clamp(half-.075,.235,.84);
    g.Elbow[0]=(g.Wrist[0]+g.Shoulder[0])/2;
    // Follow the outer limb cross-sections for A poses.
    for(const k of ['Elbow','Wrist'])if(t<.55){
      let edge=0;
      for(const {geo} of model.parts){
        const a=geo.attributes.position;
        for(let i=0;i<a.count;i+=3)if(Math.abs(a.getY(i)-g[k][1])<.023)edge=Math.max(edge,Math.abs(a.getX(i)));
      }
      if(edge>.215)g[k][0]=edge-.038;
    }
  }
  return g;
}

function skeleton(g){
  const bones=[],points=[],edges=[],index={};
  function add(name,parent,p){
    const i=bones.length,j=index[parent],v=new V(...p),b=new T.Bone();
    b.name=name;index[name]=i;points.push(v);bones.push(b);b.position.copy(v);
    if(j!==undefined){b.position.sub(points[j]);bones[j].add(b);edges.push([j,i]);}
    return i;
  }
  add('Hips',null,g.Hips);add('Spine','Hips',g.Spine);add('Chest','Spine',g.Chest);add('Neck','Chest',g.Neck);add('Head','Neck',g.Head);
  for(const s of [1,-1]){
    const ext=s>0?'L':'R',mirror=([x,y,z])=>[s*x,y,z];
    const sh=g.Shoulder,wr=g.Wrist,el=g.Elbow,ank=g.Ankle;
    add('Clavicle'+ext,'Chest',mirror([sh[0]*.39,sh[1]-.018,sh[2]]));
    add('UpperArm'+ext,'Clavicle'+ext,mirror(sh));add('Forearm'+ext,'UpperArm'+ext,mirror(el));add('Hand'+ext,'Forearm'+ext,mirror(wr));
    add('Thigh'+ext,'Hips',mirror([g.Knee[0]*.79,g.Hips[1],g.Hips[2]]));add('Shin'+ext,'Thigh'+ext,mirror(g.Knee));
    add('Foot'+ext,'Shin'+ext,mirror(ank));add('Toe'+ext,'Foot'+ext,mirror([ank[0],.05,ank[2]+.144]));
  }
  bones[0].updateMatrixWorld(true);
  const rig=new T.Skeleton(bones);
  return {bones,index,points,edges,rig};
}

// Project a point to the nearest arm segment. Keep the armpit seam on the torso.
function weights(geo,g,sk,label){
  const a=geo.attributes.position,ids=new Uint16Array(a.count*4),w=new Float32Array(ids.length);
  const {index}=sk,sh=g.Shoulder,el=g.Elbow,wr=g.Wrist;
  const distance=(x,y,z,a,b)=>{
    const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2];
    const t=clamp(((x-a[0])*dx+(y-a[1])*dy+(z-a[2])*dz)/(dx*dx+dy*dy+dz*dz+1e-10));
    return Math.hypot(x-a[0]-t*dx,y-a[1]-t*dy,z-a[2]-t*dz);
  };
  const trunk=/Atelier_(Tops|Bottoms|Shoes)|Groom|BrowFibres|Lashes/i.test(label);
  const distal=wr.map((coord,i)=>coord+(coord-el[i])*.96);
  const lock=/Groom|BrowFibres|Lashes|^Hair\b/i.test(label);
  for(let i=0;i<a.count;i++){
    const x=Math.abs(a.getX(i)),y=a.getY(i),z=a.getZ(i),ext=a.getX(i)>0?'L':'R';
    const j=i*4;
    let b=0,c=1,t=0,arm=0;
    if(lock){b=4;c=4}
    else if(y>=g.Head[1]-.15){b=3;c=4;t=smooth(g.Head[1]-.09,g.Head[1]+.004,y)}
    else if(y>=g.Neck[1]-.125){b=2;c=3;t=smooth(g.Neck[1]-.09,g.Neck[1]+.025,y)*(1-smooth(.061,.135,x))}
    else if(y>=g.Spine[1]+.014){b=1;c=2;t=smooth(g.Spine[1]+.014,g.Chest[1],y)}
    else if(y>g.Hips[1]){t=smooth(g.Hips[1],g.Spine[1],y)}
    else if(y>g.Knee[1]+.09){b=0;c=index['Thigh'+ext];t=(1-smooth(g.Hips[1]-.154,g.Hips[1]+.003,y))*(1-smooth(g.Hips[1]-.24,g.Hips[1]-.10,y)*(1-smooth(0,.063,x)))}
    else if(y>g.Ankle[1]+.078){b=index['Thigh'+ext];c=b+1;t=1-smooth(g.Knee[1]-.086,g.Knee[1]+.09,y)}
    else if(y>.066){b=index['Shin'+ext];c=b+1;t=1-smooth(g.Ankle[1]-.04,g.Ankle[1]+.078,y)}
    else{b=index['Foot'+ext];c=b+1;t=smooth(g.Ankle[2]+.099,g.Ankle[2]+.161,z)}
    if(!trunk && !lock && x>sh[0]-.08 && y>Math.min(wr[1],el[1])-.36){
      // Continue past the wrist so the fingers never blend back toward the pelvis.
      const d=Math.min(distance(x,y,z,sh,el),distance(x,y,z,el,distal));
      const lateral=smooth(sh[0]-.046,sh[0]+.037,x);
      const lower=smooth(el[1]+.016,el[1]-.15,y);
      const band=smooth(.17,.082,d)*lateral;
      const hand=smooth(Math.max(.211,wr[0]-.146),Math.max(.26,wr[0]-.071),x)*smooth(.321,.182,d);
      const limit=smooth(.174,.222,x);
      arm=Math.max(hand,band*(1-lower*(1-limit)));
      if(arm>0){
        const elbowT=((x-el[0])*(wr[0]-sh[0])+(y-el[1])*(wr[1]-sh[1]))/Math.max(.001,Math.hypot(wr[0]-sh[0],wr[1]-sh[1]));
        const wristT=((x-wr[0])*(wr[0]-el[0])+(y-wr[1])*(wr[1]-el[1]))/Math.max(.001,Math.hypot(wr[0]-el[0],wr[1]-el[1]));
        const fore=wristT>-.054;
        ids[j+2]=index[(fore?'Forearm':'UpperArm')+ext];ids[j+3]=ids[j+2]+1;
        w[j+3]=arm*(fore?smooth(-.054,.035,wristT):smooth(-.085,.081,elbowT));w[j+2]=Math.max(0,arm-w[j+3]);
      }
    }
    ids[j]=b;ids[j+1]=c;w[j]=(1-arm)*(1-t);w[j+1]=(1-arm)*t;
  }
  geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4));
  geo.setAttribute('skinWeight',new T.Float32BufferAttribute(w,4));
}

// Four independently editable expressions. Smooth support fades before the back of the head.
function morphs(geo,g,label){
  if(geo.boundingBox.max.y<g.Chin[1]-.026 || /Groom|Atelier_/i.test(label))return false;
  const a=geo.attributes.position,fields=names.map(()=>new Float32Array(a.count*3));
  const [smile,jaw,blink,brow]=fields;
  const span=clamp(g.Corner[0],.011,.081);
  const scale=clamp(g.Eye[0]/.032,.54,2.25);
  const gauss=(x,y)=>Math.exp(-x*x-y*y);
  let active=0;
  for(let i=0;i<a.count;i++){
    const xx=a.getX(i),x=Math.abs(xx),y=a.getY(i),z=a.getZ(i),side=Math.sign(xx),j=i*3;
    const mask=smooth(g.Eye[2]-.067*scale,g.Eye[2]-.02*scale,z);
    if(mask===0||x>scale*.113||y<g.Chin[1]-.02*scale)continue;
    const corner=mask*gauss((x-span)/(span*.84),(y-g.Corner[1])/(.022*scale));
    smile[j]=side*.006*scale*corner;smile[j+1]=.009*scale*corner;smile[j+2]=-.002*scale*corner;
    const lip=mask*smooth(g.Lip[1]+.003*scale,g.Lip[1]-.015*scale,y)*smooth(g.Chin[1]-.023*scale,g.Chin[1]+.005*scale,y)*Math.exp(-Math.pow(x/(span*1.9),2));
    jaw[j+1]=-.013*scale*lip;jaw[j+2]=-.004*scale*lip;
    const lidY=y-g.Eye[1],eye=mask*gauss((x-g.Eye[0])/(.021*scale),lidY/(.014*scale));
    blink[j+1]=-lidY*eye*1.26;blink[j+2]=.0007*scale*eye;
    brow[j+1]=.0072*scale*mask*gauss((x-g.Brow[0])/(.03*scale),(y-g.Brow[1])/(.013*scale));
    if(eye+corner+lip>.02||brow[j+1]>.0002)active++;
  }
  if(active<2)return false;
  geo.morphTargetsRelative=true;
  geo.morphAttributes.position=fields.map((field,i)=>{const attr=new T.BufferAttribute(field,3);attr.name=names[i];return attr});
  return true;
}

export function build(model,g,{body=true,face=true}={}){
  const group=new T.Group(),sk=body?skeleton(g):null,targets=[],objects=[];
  if(sk)group.add(sk.bones[0]);
  model.parts.forEach(({geo,mat,label},i)=>{
    const copy=geo.clone();
    if(sk)weights(copy,g,sk,label);
    const hasFace=face&&morphs(copy,g,label);
    const o=sk?new T.SkinnedMesh(copy,mat):new T.Mesh(copy,mat);
    o.name='Surface'+i;
    o.frustumCulled=false;
    if(hasFace){o.updateMorphTargets();targets.push(o)}
    if(sk)o.bind(sk.rig,new T.Matrix4());
    objects.push(o);group.add(o);
  });
  if(face&&!targets.length){objects.forEach(o=>o.geometry.dispose());sk?.rig.dispose();throw Error('No face near the guides. Move them over the eyes and lips before fitting.')}
  return {group,sk,targets,objects};
}

export function pose(fit,v){
  if(fit.sk){
    const {bones,index}=fit.sk;
    const b=k=>bones[index[k]];
    b('UpperArmL').rotation.z=v.lift*.91;
    b('UpperArmR').rotation.z=-v.lift*.91;
    b('ForearmL').rotation.x=-v.bend*1.15;
    b('ForearmR').rotation.x=-v.bend*1.15;
    b('Head').rotation.y=v.turn*.6;
    b('ThighL').rotation.x=-v.step*.45;
    b('ShinL').rotation.x=v.step*.76;
  }
  for(const o of fit.targets)names.forEach((k,i)=>o.morphTargetInfluences[i]=v[k]||0);
  fit.group.updateMatrixWorld(true);
}

export const rest={lift:0,bend:0,step:0,turn:0,Smile:0,Blink:0,BrowRaise:0,JawOpen:0};
export function clips(fit,values){
  const tracks=[],times=[0,.8,1.7,2.6];
  pose(fit,values);
  if(fit.sk)for(const b of fit.sk.bones){
    if(Math.abs(b.quaternion.w-1)<1e-6)continue;
    const q=b.quaternion.toArray(),id=[0,0,0,1];
    tracks.push(new T.QuaternionKeyframeTrack(b.name+'.quaternion',times,[...id,...q,...q,...id]));
  }
  for(const o of fit.targets){
    const w=o.morphTargetInfluences;
    if(w.some(x=>x!==0))tracks.push(new T.NumberKeyframeTrack(o.name+'.morphTargetInfluences',times,[...names.map(()=>0),...w,...w,...names.map(()=>0)]));
  }
  pose(fit,rest);
  return tracks.length?[new T.AnimationClip('Studio_take',2.6,tracks)]:[];
}
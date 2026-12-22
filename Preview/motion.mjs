import * as T from './vendor/three.mjs';

const joints=['Hips','Spine','Chest','Neck','Head','ClavicleL','UpperArmL','ForearmL','HandL','ThighL','ShinL','FootL','ToeL','ClavicleR','UpperArmR','ForearmR','HandR','ThighR','ShinR','FootR','ToeR'];
const parents=[-1,0,1,2,3,2,5,6,7,0,9,10,11,2,13,14,15,0,17,18,19];
const Q=T.Quaternion,V=T.Vector3;

export function catalog(buffer){
  const v=new DataView(buffer);
  if(v.getUint32(0)!==0x4d574d31)throw Error('Unknown motion library');
  const n=v.getUint32(4,true);
  const rows=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,8,n)));
  let next=0;
  if(rows.length!==137||new Set(rows.map(e=>e.name)).size!==137)throw Error('Incomplete library');
  for(const e of rows){
    if(!/^[a-zA-Z0-9_]+$/.test(e.name)||!Number.isInteger(e.frames)||e.frames<2||e.frames>180||e.offset!==next)throw Error('Invalid motion entry');
    next+=180*e.frames;
  }
  if(8+n+next!==buffer.byteLength)throw Error('Truncated motion bank');
  return rows.map(e=>({...e,buffer,offset:e.offset+8+n}));
}

// Use bind positions, never the previous displayed pose, to calculate bone axes.
export function take(fit,e){
  const sk=fit.sk;
  if(!sk||!joints.every((name,i)=>sk.bones[i]?.name===name))throw Error('Build a body rig first.');
  const n=e.frames,times=Float32Array.from({length:n},(_,k)=>k/30);
  const a=new Float32Array(e.buffer,e.offset,n*3);
  const q=new Int16Array(e.buffer,e.offset+12*n,84*n);
  const points=sk.points,hip=points[0],delta=j=>points[j+1].clone().sub(points[j]).normalize();
  const corr=joints.map(()=>new Q());
  for(const i of [6,14]){
    for(const j of [i,i+1])corr[j].setFromUnitVectors(delta(j),new V(i===6?1:-1,0,0));
    corr[i+2].copy(corr[i+1]);
    for(const j of [i+3,i+4])corr[j].setFromUnitVectors(delta(j),new V(0,-1,j===i+3?-.019:-.083).normalize());
  }
  const xyz=Float32Array.from(a,(value,i)=>value*hip.y+hip.getComponent(i%3));
  // Parse the vector track with the existing compact Three.js distribution.
  const clip=T.AnimationClip.parse({name:e.name,duration:times[n-1],fps:1,
    tracks:[{type:'vector',name:'Hips.position',times,values:xyz}]});
  const tmp=new Q();
  joints.forEach((name,i)=>{
    const before=i?corr[parents[i]].clone().invert():new Q();
    const rotations=new Float32Array(4*n);
    for(let k=0;k<n;k++){
      tmp.fromArray(q,(k*21+i)*4).normalize().premultiply(before).multiply(corr[i]).normalize().toArray(rotations,k*4);
    }
    clip.tracks.push(new T.QuaternionKeyframeTrack(name+'.quaternion',times,rotations));
  });
  const samplers=clip.tracks.map(t=>t.createInterpolant());
  function sample(t){
    const p=samplers[0].evaluate(t);
    sk.bones[0].position.fromArray(p);
    sk.bones.forEach((b,i)=>b.quaternion.fromArray(samplers[i+1].evaluate(t)));
    fit.group.updateMatrixWorld(true);
  }
  function reset(){
    sk.bones[0].position.copy(hip);
    for(const bone of sk.bones)bone.quaternion.identity();
    fit.group.updateMatrixWorld(true);
  }
  return {clip,sample,reset};
}

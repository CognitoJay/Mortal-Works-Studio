// Run with node --test Preview/fit.test.mjs. No network access or file writes.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import * as T from './vendor/three.mjs';
import {build,checkGLB,clips,guides,pose,rest,unpack} from './fit.mjs';

// GLTFLoader expects browser progress events, even for an in-memory buffer.
globalThis.ProgressEvent ??= class {};

// Keep the original buffers and node hierarchy. Skip texture decoding in Node.
async function load(actor){
  const b=gunzipSync(readFileSync(new URL('./assets/'+actor+'.mwz',import.meta.url)));
  const array=b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
  const count=checkGLB(array);
  const size=b.readUInt32LE(12);
  const doc=JSON.parse(b.toString('utf8',20,20+size));
  for(const k of ['images','textures','materials'])delete doc[k];
  for(const mesh of doc.meshes)for(const p of mesh.primitives)delete p.material;
  const stripped=Buffer.from(JSON.stringify(doc));
  assert.ok(stripped.length<=size);
  stripped.copy(b,20);b.fill(32,20+stripped.length,20+size);
  const gltf=await new T.GLTFLoader().parseAsync(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),'');
  const model=unpack(gltf.scene,gltf.parser);
  assert.equal(model.count,count);
  return model;
}

function inspectReach(fit,g){
  // At full extension the hand should travel with the arm without stretching
  // its triangles. A normalized weight sum alone cannot detect a misplaced bone.
  const a=new T.Vector3(),b=new T.Vector3(),u=new T.Vector3(),v=new T.Vector3();
  const seen=[0,0],moved=[0,0];
  let worst=0;
  for(const mesh of fit.objects){
    const {position,skinWeight}=mesh.geometry.attributes;
    const indices=mesh.geometry.index.array;
    const posed=new Float32Array(position.count*3);
    for(let i=0;i<position.count;i++){
      const sum=skinWeight.getX(i)+skinWeight.getY(i)+skinWeight.getZ(i)+skinWeight.getW(i);
      assert.ok(Math.abs(sum-1)<1e-5);
      mesh.applyBoneTransform(i,a.fromBufferAttribute(position,i)).toArray(posed,i*3);
    }
    for(let i=0;i<indices.length;i+=3)for(let j=0;j<3;j++){
      const left=indices[i+j],right=indices[i+(j+1)%3];
      a.fromBufferAttribute(position,left);
      if(Math.abs(a.x)<g.Wrist[0]-.034||a.y>g.Wrist[1]+.015||a.y<g.Wrist[1]-.3)continue;
      b.fromBufferAttribute(position,right);u.fromArray(posed,left*3);v.fromArray(posed,right*3);
      const side=Number(a.x>0);
      seen[side]++;
      moved[side]=Math.max(moved[side],a.distanceTo(u));
      worst=Math.max(worst,u.distanceTo(v)-a.distanceTo(b));
    }
  }
  assert.ok(seen.every(count=>count>100),'Both hands must be sampled');
  assert.ok(moved.every(distance=>distance>.15),'Both hands must leave the rest position');
  assert.ok(worst<.003,'Excess hand edge length in metres: '+worst);
}

for(const actor of ['elara','cael'])test(actor+' starts neutral and supports all three fit modes',async()=>{
  const model=await load(actor),g=guides(model,actor);
  for(const [body,face] of [[true,false],[false,true],[true,true]]){
    const fit=build(model,g,{body,face});
    assert.equal(fit.sk?.bones.length||0,body?21:0);
    assert.equal(fit.targets.length>0,face);
    const take={...rest,lift:1,bend:.75,Smile:.82,turn:.3};
    pose(fit,take);
    if(body)inspectReach(fit,g);
    if(face){
      assert.ok(fit.targets.some(o=>o.geometry.morphAttributes.position[0].array.some(n=>n>.001)));
      assert.ok(fit.targets.every(o=>o.morphTargetInfluences.length===4&&o.morphTargetInfluences[0]===take.Smile));
    }
    const [clip]=clips(fit,take);
    assert.ok(Math.abs(clip.duration-2.6)<.001);
    assert.equal(clip.tracks.some(t=>t.name.endsWith('.quaternion')),body);
    assert.equal(clip.tracks.some(t=>t.name.endsWith('.morphTargetInfluences')),face);
    assert.ok(fit.targets.every(o=>o.morphTargetInfluences.every(n=>n===0)));
    assert.equal(clips(fit,rest).length,0);
    fit.objects.forEach(o=>o.geometry.dispose());fit.sk?.rig.dispose();
  }
});
import {catalog,take as selectMotion} from './motion.mjs';

const bytes=readFileSync(new URL('./motions.bin',import.meta.url));
const buffer=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
const bank=catalog(buffer);
test('motion integrity and categories',()=>{
  assert.throws(()=>catalog(buffer.slice(0,-3)));
  assert.deepEqual(Object.fromEntries(Object.entries(Object.groupBy(bank,e=>e.group)).map(([k,v])=>[k,v.length])),
    {Locomotion:20,'In place':17,Traversal:12,Fantasy:27,Everyday:27,Acting:19,Cinematic:15});
});

for(const actor of ['elara','cael'])test(actor+' plays and resets all original and in-place motions',async()=>{
  const model=await load(actor),fit=build(model,guides(model,actor));
  for(const e of bank){
    const take=selectMotion(fit,e),{bones,index,points}=fit.sk;
    assert.equal(take.clip.tracks.length,22);
    assert.ok(take.clip.validate());
    let travel=0,move=0;
    const wrist=new T.Vector3(),v=new T.Vector3();
    for(let i=0;i<e.frames;i++){
      take.sample(i/30);
      const p=bones[0].position;
      travel=Math.max(travel,Math.hypot(p.x-points[0].x,p.z-points[0].z));
      for(const b of bones)assert.ok(Math.abs(b.quaternion.length()-1)<1e-5);
      v.setFromMatrixPosition(bones[index.HandR].matrixWorld);
      if(!i)wrist.copy(v);
      move=Math.max(move,v.distanceTo(wrist));
    }
    assert.ok(move>.001,e.name);
    if(e.name.endsWith('_InPlace'))assert.ok(travel<1e-6);
    if(e.name==='Patrol_Walk')assert.ok(travel>5);
    take.reset();
    assert.ok(bones[0].position.equals(points[0]));
    assert.ok(bones.every(b=>b.quaternion.w===1));
  }
});

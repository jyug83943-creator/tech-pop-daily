// Tech Pop adaptation of the user's cartoon-short-kit: toon cards, painted
// textures, Three.js stage and frame-pure motion. Original engine is preserved.
import * as THREE from './lib/three.module.js';
import * as T from './toon.js';
import * as P from './paint.js';
import { M, idle, blinkAt, camFromKeys } from './motion.js';

const spec = await (await fetch('./spec.json')).json();
const design=spec.cartoon||{};
const accent=design.accent||'#ffe259',secondary=design.secondary||'#42d9fa';
const energy=design.energy??1,seed=design.seed??7,full=!!design.fullscreen;
const layout=design.stage_layout||'presenter';
const staging={presenter:{host:1,prop:1.15,y:-650,orbits:3},
 gallery:{host:.86,prop:.95,y:-650,orbits:0},
 comic:{host:1.08,prop:1.2,y:-660,orbits:5}}[layout];
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({canvas,alpha:true,antialias:true,preserveDrawingBuffer:true});
renderer.setSize(1080,1920,false); renderer.setPixelRatio(1);
renderer.setClearColor(0x000000,0); renderer.outputColorSpace=THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera(-540,540,960,-960,1,3000);
camera.position.set(0,0,1000); camera.lookAt(0,0,0);
scene.add(new THREE.HemisphereLight('#ffffff','#7185a8',2.5));
const key = new THREE.DirectionalLight('#fff0cc',3);key.position.set(-300,600,900);scene.add(key);
const stage = new THREE.Group();scene.add(stage);
// Painted table and dark-ink rim anchor the moving host in a small 3D exhibit.
const table = new THREE.Mesh(new THREE.BoxGeometry(880,20,170),new THREE.MeshToonMaterial({map:P.tex(P.planks(22)),color:'#687eab'}));
table.position.set(0,-840,-30);table.rotation.x=.2;stage.add(table);
table.visible=!full;
const rim = new THREE.Mesh(new THREE.BoxGeometry(900,8,176),new THREE.MeshBasicMaterial({color:'#241726'}));
rim.position.set(0,-852,-30);stage.add(rim);
rim.visible=!full;

const card = document.createElement('canvas');card.width=600;card.height=1000;
const ctx = card.getContext('2d');const pen = new T.Pen(ctx);
const texture = new THREE.CanvasTexture(card);texture.colorSpace=THREE.SRGBColorSpace;
const host = new THREE.Mesh(new THREE.PlaneGeometry(full?330:270,full?550:450),new THREE.MeshBasicMaterial({map:texture,transparent:true,depthWrite:false,side:THREE.DoubleSide}));
const hostY=full?staging.y:-625;
host.position.set(-300,hostY,30);stage.add(host);
const outfit={tunic:design.tunic||'#38b6d9',skin:design.skin||'#ffe2c2',hair:'#2b253b',cap:accent,apron:'#e9f3ff'};

// An intentionally schematic device, not a reconstruction of historical hardware.
function makeDevice(kind){
const device = new THREE.Group();device.position.set(260,-660,30);stage.add(device);
if(kind==='coffee')return makeCoffee(device);
const geometry=kind==='mouse'?new THREE.SphereGeometry(95,24,16):kind==='network'?new THREE.IcosahedronGeometry(100,1):new THREE.BoxGeometry(kind==='screen'?255:200,150,55);
const body = new THREE.Mesh(geometry,new THREE.MeshToonMaterial({color:kind==='mouse'?secondary:'#1d394e',wireframe:kind==='network'}));device.add(body);
if(kind==='mouse')body.scale.set(.8,1.12,.48);
const edges = new THREE.LineSegments(new THREE.EdgesGeometry(body.geometry),new THREE.LineBasicMaterial({color:accent}));body.add(edges);
const pins=[];
if(kind==='chip')for(let i=0;i<6;i++)for(const side of [-1,1]){
 const p=new THREE.Mesh(new THREE.BoxGeometry(14,30,15),new THREE.MeshToonMaterial({color:'#c7def2'}));
 p.position.set(-75+i*30,side*87,0);device.add(p);pins.push(p);
}
const cells=[];
if(kind==='chip'||kind==='screen')for(let i=0;i<9;i++){
 const c=new THREE.Mesh(new THREE.BoxGeometry(25,23,4),new THREE.MeshBasicMaterial({color:i%2?accent:secondary}));
 c.position.set(-48+(i%3)*48,44-Math.floor(i/3)*44,30);device.add(c);cells.push(c);
}
if(kind==='mouse'){
 const seam=new THREE.Mesh(new THREE.BoxGeometry(3,94,4),new THREE.MeshBasicMaterial({color:'#241726'}));seam.position.set(0,40,46);device.add(seam);
 const wheel=new THREE.Mesh(new THREE.BoxGeometry(14,30,10),new THREE.MeshBasicMaterial({color:accent}));wheel.position.set(0,32,51);device.add(wheel);
 const curve=new THREE.CatmullRomCurve3([new THREE.Vector3(0,95,0),new THREE.Vector3(30,145,0),new THREE.Vector3(95,170,0),new THREE.Vector3(110,210,0)]);
 device.add(new THREE.Mesh(new THREE.TubeGeometry(curve,24,4,8,false),new THREE.MeshBasicMaterial({color:accent})));
}
if(kind==='screen'){
 const stem=new THREE.Mesh(new THREE.BoxGeometry(20,65,25),new THREE.MeshToonMaterial({color:secondary}));stem.position.y=-105;device.add(stem);
 const base=new THREE.Mesh(new THREE.BoxGeometry(130,12,50),new THREE.MeshToonMaterial({color:secondary}));base.position.y=-137;device.add(base);
}
return {device,cells};
}
// "Brewster": a cartoon glass coffee carafe with eyes and steam. A character, not the historical pot.
function makeCoffee(device){
const outline=new THREE.LineBasicMaterial({color:'#241726'});
const profile=[[0,-95],[78,-95],[96,-60],[100,-10],[88,30],[62,62],[52,82],[56,96],[0,96]].map(([x,y])=>new THREE.Vector2(x,y));
const glass=new THREE.Mesh(new THREE.LatheGeometry(profile,32),new THREE.MeshToonMaterial({color:'#cfe9ff',transparent:true,opacity:.42,depthWrite:false}));
device.add(glass);
const fillProfile=[[0,-90],[74,-90],[91,-58],[95,-15],[0,-15]].map(([x,y])=>new THREE.Vector2(x,y));
const coffee=new THREE.Mesh(new THREE.LatheGeometry(fillProfile,32),new THREE.MeshToonMaterial({color:'#5a3220'}));device.add(coffee);
const surface=new THREE.Mesh(new THREE.CircleGeometry(95,32),new THREE.MeshToonMaterial({color:'#8a5232'}));
surface.rotation.x=-Math.PI/2;surface.position.y=-15;device.add(surface);
const lid=new THREE.Mesh(new THREE.CylinderGeometry(60,58,26,32),new THREE.MeshToonMaterial({color:'#241726'}));lid.position.y=104;device.add(lid);
const knob=new THREE.Mesh(new THREE.SphereGeometry(16,16,10),new THREE.MeshToonMaterial({color:accent}));knob.position.y=124;device.add(knob);
const band=new THREE.Mesh(new THREE.TorusGeometry(62,7,8,32),new THREE.MeshToonMaterial({color:'#241726'}));band.rotation.x=Math.PI/2;band.position.y=66;device.add(band);
const handle=new THREE.Mesh(new THREE.TorusGeometry(55,13,10,24,Math.PI),new THREE.MeshToonMaterial({color:'#241726'}));
handle.rotation.z=-Math.PI/2;handle.position.set(98,10,0);device.add(handle);
const spout=new THREE.Mesh(new THREE.ConeGeometry(16,34,12),new THREE.MeshToonMaterial({color:'#cfe9ff',transparent:true,opacity:.6}));
spout.rotation.z=Math.PI/2.6;spout.position.set(-62,86,0);device.add(spout);
glass.add(new THREE.LineSegments(new THREE.EdgesGeometry(glass.geometry,40),outline));
const eyes=[];
for(const x of [-30,30]){
 const white=new THREE.Mesh(new THREE.SphereGeometry(21,16,12),new THREE.MeshToonMaterial({color:'#ffffff'}));
 white.scale.z=.5;white.position.set(x,28,92);device.add(white);
 const pupil=new THREE.Mesh(new THREE.SphereGeometry(9,12,8),new THREE.MeshBasicMaterial({color:'#241726'}));
 pupil.position.set(x,26,104);device.add(pupil);eyes.push({white,pupil,x});
}
const steam=[];
for(let i=0;i<4;i++){
 const puff=new THREE.Mesh(new THREE.SphereGeometry(18,12,8),new THREE.MeshBasicMaterial({color:'#ffffff',transparent:true,opacity:.6,depthWrite:false}));
 device.add(puff);steam.push(puff);
}
return {device,cells:[],coffee:{eyes,steam}};
}
function animateCoffee(parts,f,blink){
 parts.eyes.forEach((e,i)=>{
  e.white.scale.y=blink?.12:1;e.pupil.visible=!blink;
  e.pupil.position.x=e.x+Math.sin(f*.04+i*.3)*6;e.pupil.position.y=26+Math.cos(f*.03)*3;
 });
 parts.steam.forEach((p,i)=>{
  const t=((f*.012)+i/parts.steam.length)%1;
  p.position.set(Math.sin(t*6+i)*16,140+t*150,0);p.scale.setScalar(.6+t*1.1);p.material.opacity=.65*(1-t);
 });
}
const devices=Object.fromEntries(['chip','mouse','network','screen','coffee'].map(kind=>[kind,makeDevice(kind)]));
const orbit=[];
for(let i=0;i<7;i++){
 const p=new THREE.Mesh(new THREE.SphereGeometry(6,8,6),new THREE.MeshBasicMaterial({color:accent,transparent:true,opacity:.7}));stage.add(p);orbit.push(p);
}
const labelCanvas=document.createElement('canvas');labelCanvas.width=500;labelCanvas.height=90;
const lg=labelCanvas.getContext('2d');lg.fillStyle='#e4edfa';lg.font='600 48px Arial';lg.textAlign='center';
lg.fillText('ILLUSTRATION',250,58);
const label=new THREE.Mesh(new THREE.PlaneGeometry(300,54),new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(labelCanvas),transparent:true,depthWrite:false,opacity:.8}));
label.position.set(260,-890,50);stage.add(label);

let lastKey='';
window.renderFrame=(f)=>{
 const shot=Math.max(0,spec.shots.findIndex(s=>f>=s.a&&f<s.b));
 const s=spec.shots[shot]||spec.shots[spec.shots.length-1];
 const local=f-s.a, length=s.b-s.a;
 const life=idle(f*energy,seed),blink=blinkAt(f,seed);
 const enter=M.back(Math.min(1,Math.max(0,local/12)));
 const expressions=design.expressions||['shock','neutral','smile','shock','smile','grin'];
 // Update gestures shortly before the corresponding phrase starts.
 const poses=design.poses||['up','point','thumb'];
 const pose=s.pose||poses[shot%poses.length];
 const expression=s.expression||expressions[shot%expressions.length];
 const side=s.side==='right'?-1:s.side==='left'?1:(shot%2===0?1:-1);
 const kind=s.prop||design.prop||'chip';
 Object.entries(devices).forEach(([name,item])=>{item.device.visible=name===kind;});
 const {device,cells,coffee}=devices[kind]||devices.chip;
 if(coffee)animateCoffee(coffee,f,blink);
 const shape=[shot,blink,Math.round(life.bob*500),Math.round(life.headTilt*2),Math.round(life.tilt*2)].join('|');
 if(shape!==lastKey){
  ctx.clearRect(0,0,600,1000);
  T.romanFront(pen,outfit,{seed,expr:expression,blink,L:'hip',R:pose,bob:life.bob,headTilt:life.headTilt,tilt:life.tilt});
  texture.needsUpdate=true;lastKey=shape;
 }
 const cam=camFromKeys([{f:s.a,pos:[0,0,1000],look:[0,0,0],fov:40},{f:s.b,pos:[8,4,1000],look:[8,4,0],fov:39}],f,{creep:0});
 camera.position.set(...cam.pos);camera.lookAt(...cam.look);
 host.rotation.z=life.tilt*Math.PI/180;
 host.position.set(-300*side+side*20*(1-enter),hostY+Math.sin(f*.11*energy)*3,30);
 host.scale.setScalar((full?staging.host:1)*(design.host_scale??1)*(.97+.03*M.smooth(Math.min(1,local/18))));
 device.scale.setScalar((full?staging.prop:1)*(.90+.1*enter));
 device.rotation.set(.12+Math.sin(f*.025*energy)*.10,Math.sin(f*.019*energy)*.28,Math.sin(f*.013*energy)*.05);
 device.position.set(260*side,-660+Math.sin(f*.055)*10,30);
 cells.forEach((c,i)=>{c.material.color.set((Math.floor(f/9)+i)%3?secondary:accent);});
 label.position.x=260*side;
 orbit.forEach((p,i)=>{p.visible=i<staging.orbits;const a=f*.025+i*Math.PI*2/7;p.position.set(260*side+Math.cos(a)*165,-660+Math.sin(a)*110,40+Math.sin(a)*20);});
 renderer.render(scene,camera);
 return true;
};
window.renderFrame(0);window.ready=true;

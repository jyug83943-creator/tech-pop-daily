// Tech Pop adaptation of the user's cartoon-short-kit: toon cards, painted
// textures, Three.js stage and frame-pure motion. Original engine is preserved.
import * as THREE from './lib/three.module.js';
import * as T from './toon.js';
import * as P from './paint.js';
import { M, idle, blinkAt, camFromKeys } from './motion.js';

const spec = await (await fetch('./spec.json')).json();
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
const rim = new THREE.Mesh(new THREE.BoxGeometry(900,8,176),new THREE.MeshBasicMaterial({color:'#241726'}));
rim.position.set(0,-852,-30);stage.add(rim);

const card = document.createElement('canvas');card.width=600;card.height=1000;
const ctx = card.getContext('2d');const pen = new T.Pen(ctx);
const texture = new THREE.CanvasTexture(card);texture.colorSpace=THREE.SRGBColorSpace;
const host = new THREE.Mesh(new THREE.PlaneGeometry(270,450),new THREE.MeshBasicMaterial({map:texture,transparent:true,depthWrite:false,side:THREE.DoubleSide}));
host.position.set(-300,-625,30);stage.add(host);
const outfit={tunic:'#38b6d9',skin:'#ffe2c2',hair:'#2b253b',cap:'#ffe259',apron:'#e9f3ff'};

// An intentionally schematic device, not a reconstruction of historical hardware.
const device = new THREE.Group();device.position.set(260,-660,30);stage.add(device);
const body = new THREE.Mesh(new THREE.BoxGeometry(200,150,55),new THREE.MeshToonMaterial({color:'#1d394e'}));device.add(body);
const edges = new THREE.LineSegments(new THREE.EdgesGeometry(body.geometry),new THREE.LineBasicMaterial({color:'#ffe259'}));body.add(edges);
const pins=[];
for(let i=0;i<6;i++)for(const side of [-1,1]){
 const p=new THREE.Mesh(new THREE.BoxGeometry(14,30,15),new THREE.MeshToonMaterial({color:'#c7def2'}));
 p.position.set(-75+i*30,side*87,0);device.add(p);pins.push(p);
}
const cells=[];
for(let i=0;i<9;i++){
 const c=new THREE.Mesh(new THREE.BoxGeometry(25,23,4),new THREE.MeshBasicMaterial({color:i%2?'#ffe259':'#42d9fa'}));
 c.position.set(-48+(i%3)*48,44-Math.floor(i/3)*44,30);device.add(c);cells.push(c);
}
const orbit=[];
for(let i=0;i<7;i++){
 const p=new THREE.Mesh(new THREE.SphereGeometry(5,8,6),new THREE.MeshBasicMaterial({color:'#ffe259',transparent:true,opacity:.7}));stage.add(p);orbit.push(p);
}
const labelCanvas=document.createElement('canvas');labelCanvas.width=1000;labelCanvas.height=90;
const lg=labelCanvas.getContext('2d');lg.fillStyle='#d7e8ff';lg.font='600 28px Arial';lg.textAlign='center';
lg.fillText('ANIMATED EXPLAINER  •  ARCHIVAL FOOTAGE ABOVE',500,55);
const label=new THREE.Mesh(new THREE.PlaneGeometry(760,68),new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(labelCanvas),transparent:true,depthWrite:false}));
label.position.set(0,-885,50);stage.add(label);

let lastKey='';
window.renderFrame=(f)=>{
 const shot=Math.max(0,spec.shots.findIndex(s=>f>=s.a&&f<s.b));
 const s=spec.shots[shot]||spec.shots[spec.shots.length-1];
 const local=f-s.a, length=s.b-s.a;
 const life=idle(f,7),blink=blinkAt(f,7);
 const enter=M.back(Math.min(1,Math.max(0,local/12)));
 const expressions=['shock','neutral','smile','shock','smile','grin'];
 // Update gestures shortly before the corresponding phrase starts.
 const pose=shot%3===0?'up':shot%3===1?'point':'thumb';
 const shape=[shot,blink,Math.round(life.bob*500),Math.round(life.headTilt*2),Math.round(life.tilt*2)].join('|');
 if(shape!==lastKey){
  ctx.clearRect(0,0,600,1000);
  T.romanFront(pen,outfit,{seed:7,expr:expressions[shot%6],blink,L:'hip',R:pose,bob:life.bob,headTilt:life.headTilt,tilt:life.tilt});
  texture.needsUpdate=true;lastKey=shape;
 }
 const cam=camFromKeys([{f:s.a,pos:[0,0,1000],look:[0,0,0],fov:40},{f:s.b,pos:[8,4,1000],look:[8,4,0],fov:39}],f,{creep:0});
 camera.position.set(...cam.pos);camera.lookAt(...cam.look);
 host.rotation.z=life.tilt*Math.PI/180;host.position.y=-625+Math.sin(f*.11)*3;
 host.scale.setScalar(.97+.03*M.smooth(Math.min(1,local/18)));
 device.scale.setScalar(.90+.1*enter);
 device.rotation.set(.12+Math.sin(f*.025)*.10,Math.sin(f*.019)*.28,Math.sin(f*.013)*.05);
 device.position.y=-660+Math.sin(f*.055)*10;
 cells.forEach((c,i)=>{c.material.color.set((Math.floor(f/9)+i)%3?'#42d9fa':'#ffe259');});
 orbit.forEach((p,i)=>{const a=f*.025+i*Math.PI*2/7;p.position.set(260+Math.cos(a)*165,-660+Math.sin(a)*110,40+Math.sin(a)*20);});
 renderer.render(scene,camera);
 return true;
};
window.renderFrame(0);window.ready=true;

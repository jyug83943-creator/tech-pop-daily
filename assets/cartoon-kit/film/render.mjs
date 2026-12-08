// Adapted from the supplied render.mjs: bounded loopback server, opaque JPEG frames,
// explicit errors, frame-pure seeking, and cleanup on failure.
import http from 'node:http';import fs from 'node:fs';import path from 'node:path';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const [,,rootArg,outArg,spec]=process.argv;
const root=path.resolve(rootArg),out=path.resolve(outArg);fs.mkdirSync(out,{recursive:true});
const frames=[];
for(const part of spec.split(',')){
 const match=part.match(/^(\d+)-(\d+)$/);
 if(match){for(let f=+match[1];f<=+match[2];f++)frames.push(f);}
 else if(/^\d+$/.test(part))frames.push(+part);else throw new Error('Invalid frame range');
}
if(!frames.length)throw new Error('No frames requested');
const mime={'.js':'text/javascript','.json':'application/json','.html':'text/html','.png':'image/png','.jpg':'image/jpeg','.ttf':'font/ttf'};
const server=http.createServer((req,res)=>{
 let target;
 try{target=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://localhost').pathname));}catch{res.writeHead(400);res.end();return;}
 if(!target.startsWith(root+path.sep)||!fs.existsSync(target)||!fs.statSync(target).isFile()){res.writeHead(404);res.end();return;}
 res.writeHead(200,{'Content-Type':mime[path.extname(target)]||'application/octet-stream'});fs.createReadStream(target).pipe(res);
});
let browser;
try{
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 browser=await chromium.launch({headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const page=await browser.newPage({viewport:{width:1080,height:1920}});
 page.on('pageerror',e=>console.error('PAGE ERROR:',e.message));
 await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
 await page.waitForFunction(()=>window.ready||window.err,null,{timeout:240000});
 const error=await page.evaluate(()=>window.err);if(error)throw new Error(error);
 const size=await page.evaluate(()=>{const c=document.getElementById('c');return {width:c.width,height:c.height};});await page.setViewportSize(size);
 let done=0;
 for(const f of frames){
  const data=await page.evaluate(f=>{window.renderFrame(f);return document.getElementById('c').toDataURL('image/jpeg',0.98);},f);
  fs.writeFileSync(path.join(out,`f${String(f).padStart(4,'0')}.jpg`),Buffer.from(data.split(',')[1],'base64'));
  if(++done%60===0)console.log(`Film: ${done}/${frames.length} frames`);
 }
 console.log(`Film: complete (${frames.length} frames)`);
}finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}

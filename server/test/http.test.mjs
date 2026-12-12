import {test} from 'node:test';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
const moduleURL=new URL('../src/http.mjs',import.meta.url);
test('HTTP transport exists',()=>assert.ok(existsSync(moduleURL),'Missing HTTP transport'));
if(existsSync(moduleURL)){
 const {createHTTPServer}=await import(moduleURL);
 test('real HTTP adapter limits JSON bodies and supplies no-store responses',async t=>{
  const seen=[];const server=createHTTPServer({dispatch:async r=>{seen.push(r);return {status:200,body:{ok:true}};}});
  await new Promise(r=>server.listen(0,'127.0.0.1',r));t.after(()=>new Promise(r=>server.close(r)));
  const url='http://127.0.0.1:'+server.address().port;
  const good=await fetch(url+'/v1/status');assert.equal(good.status,200);assert.equal(good.headers.get('cache-control'),'no-store');assert.equal(good.headers.get('access-control-allow-origin'),null);
  assert.equal((await fetch(url+'/v1/heater/commands',{method:'POST',body:'{}'})).status,415);
  assert.equal((await fetch(url+'/v1/heater/commands',{method:'POST',headers:{'Content-Type':'application/json'},body:'x'.repeat(3000)})).status,413);
  assert.equal((await fetch(url+'/v1/heater/commands',{method:'POST',headers:{'Content-Type':'application/json'},body:'{'})).status,400);
  assert.equal(seen.length,1);
 });
 // Review of 12 December 2026, point 13: every reply used to carry "Connection: close" (one request per socket),
 // so the board needed a new TCP and TLS handshake for each 25 s poll.
 test('the board\'s routes keep one connection for poll after poll; app routes still close',async t=>{
  const http=await import('node:http');
  const server=createHTTPServer({dispatch:async r=>({status:r.path==='/v1/device/refused'?401:200,body:{command:null}})});
  await new Promise(r=>server.listen(0,'127.0.0.1',r));t.after(()=>new Promise(r=>{server.close(r);server.closeAllConnections();}));
  const agent=new http.Agent({keepAlive:true,maxSockets:1});t.after(()=>agent.destroy());
  const call=(path,method='POST')=>new Promise((resolve,reject)=>{
   const body=method==='POST'?'{"schemaVersion":1}':'';
   const req=http.request({host:'127.0.0.1',port:server.address().port,path,method,agent,headers:method==='POST'?{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}:{}},res=>{
    res.resume();res.on('end',()=>resolve({status:res.statusCode,connection:res.headers.connection,port:req.socket.localPort}));});
   req.on('error',reject);req.end(body);
  });
  const first=await call('/v1/device/poll'),second=await call('/v1/device/commands/x/result'),third=await call('/v1/device/poll');
  assert.equal(first.status,200);assert.notEqual(first.connection,'close');
  assert.equal(second.port,first.port,'the result goes out on the poll\'s connection');assert.equal(third.port,first.port,'and so does the next poll');
  const app=await call('/v1/status','GET');
  assert.equal(app.connection,'close','app routes are unchanged');
  const afterApp=await call('/v1/device/poll');assert.notEqual(afterApp.port,first.port,'the app reply closed that connection');
  const refused=await call('/v1/device/refused');assert.equal(refused.status,401);assert.equal(refused.connection,'close','a refused device request does not keep its connection');
 });
}

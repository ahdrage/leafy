import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {createApp} from '../src/app.mjs';
import {createRelay} from '../src/relay.mjs';

const token='relay-test-app-token-long-enough-xx';
const deviceKey='relay-test-device-key-32-chars-xx';
const status={schemaVersion:1,uptimeMs:1,canWriteEnabled:true,protectedSupplyMv:13700,requestBusy:false,heatRequested:false,lastCommandError:0,socTenths:925,socAgeMs:1000,telemetryEnabled:true};

function fixture(t,timers={}){
 const dir=mkdtempSync(join(tmpdir(),'leafy-relay-'));t.after(()=>rmSync(dir,{recursive:true,force:true}));
 let now=Date.now();
 const relay=createRelay({now:()=>now,pollHoldMs:300,deliverMs:150,resultMs:150,staleMs:45000,...timers});
 const app=createApp({token,deviceKey,statePath:join(dir,'commands.json'),relay,now:()=>now});
 const asApp=(method,path,body,headers={})=>app.dispatch({method,path,body,headers:{authorization:'Bearer '+token,...headers}});
 // Every report a real board builds has a new uptime. resend() is the board sending the same bytes once more.
 let uptimeMs=1000;const fresh=s=>s?.schemaVersion===1?{...s,uptimeMs:++uptimeMs}:s;
 const resend=(method,path,body)=>app.dispatch({method,path,body,headers:{authorization:'Bearer '+deviceKey}});
 const asBoard=(method,path,body)=>resend(method,path,body?.device?{...body,device:fresh(body.device)}:fresh(body));
 const command=(action='on',id=randomUUID())=>asApp('POST','/v1/heater/commands',{action,issuedAt:new Date(now).toISOString()},{'idempotency-key':id});
 return {app,asApp,asBoard,resend,command,advance:ms=>now+=ms,now:()=>now};
}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));

test('without a board connection, status is unreachable and a command is withdrawn, never sent later',async t=>{
 const f=fixture(t);
 assert.equal((await f.asApp('GET','/v1/status')).status,503);
 const r=await f.command('on');
 assert.equal(r.status,503);assert.equal(r.body.outcome,'rejected');assert.equal(r.body.reason,'device_not_connected');
 const poll=await f.asBoard('POST','/v1/device/poll',status);
 assert.equal(poll.body.command,null,'a withdrawn command must not be delivered to a board that connects afterwards');
});

test('status comes from the board report, with battery age counted from the report',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 f.advance(4000);
 const r=await f.asApp('GET','/v1/status');
 assert.equal(r.status,200);assert.equal(r.body.tractionBattery.socPercent,92.5);
 assert.equal(r.body.tractionBattery.ageSeconds,5);assert.equal(r.body.protectedSupplyVolts,13.7);
 await poll;
});

test('a waiting board receives the command once and its answer becomes the result',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 const id=randomUUID();const sent=f.command('on',id);
 const got=await poll;
 const {heldMs,ttlMs,...rest}=got.body.command;
 assert.deepEqual(rest,{id,action:'on'});
 assert.ok(Number.isInteger(heldMs)&&heldMs>=0,'how long the poll was held travels with the command');
 assert.ok(ttlMs>0&&ttlMs<=10000,'On carries the time it has left');
 const ack=await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'Request submitted',device:{...status,heatRequested:true}});
 assert.equal(ack.status,200);
 const r=await sent;
 assert.equal(r.status,202);assert.equal(r.body.outcome,'accepted');
 assert.equal((await f.asApp('GET','/v1/status')).body.heater.requested,true,'the result carries fresh board status');
 assert.equal((await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'again'})).status,404);
 const next=await f.asBoard('POST','/v1/device/poll',status);
 assert.equal(next.body.command,null,'never handed out twice');
});

test('a board rejection stays rejected',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 const id=randomUUID();const sent=f.command('on',id);await poll;
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:409,message:'Low voltage'});
 const r=await sent;assert.equal(r.status,409);assert.equal(r.body.outcome,'rejected');
});

test('a command collected but never answered is unknown and not retried',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 const id=randomUUID();const sent=f.command('on',id);await poll;
 const r=await sent;
 assert.equal(r.status,502);assert.equal(r.body.outcome,'unknown');
 assert.equal((await f.asBoard('POST','/v1/device/poll',status)).body.command,null);
 assert.equal((await f.asApp('GET','/v1/commands/'+id)).body.outcome,'unknown');
});

test('a board that stops reporting becomes unreachable',async t=>{
 const f=fixture(t);
 await f.asBoard('POST','/v1/device/poll',status);
 f.advance(46000);
 assert.equal((await f.asApp('GET','/v1/status')).status,503);
});

test('app token and device key cannot stand in for each other',async t=>{
 const f=fixture(t);
 assert.equal((await f.asApp('POST','/v1/device/poll',status)).status,401);
 assert.equal((await f.asBoard('GET','/v1/status')).status,401);
 assert.equal((await f.app.dispatch({method:'POST',path:'/v1/device/poll',headers:{},body:status})).status,401);
});

test('malformed board reports are refused',async t=>{
 const f=fixture(t);
 assert.equal((await f.asBoard('POST','/v1/device/poll',{hello:'world'})).status,400);
});

test('relay mode refuses a short device key',t=>{
 const dir=mkdtempSync(join(tmpdir(),'leafy-relay-'));t.after(()=>rmSync(dir,{recursive:true,force:true}));
 assert.throws(()=>createApp({token,deviceKey:'only-sixteen-chr',statePath:join(dir,'c.json'),relay:createRelay()}));
});

test('a board that drops its long-poll does not swallow the next command',async t=>{
 const f=fixture(t);
 const closed=new AbortController();
 const poll=f.app.dispatch({method:'POST',path:'/v1/device/poll',body:status,headers:{authorization:'Bearer '+deviceKey},signal:closed.signal});
 closed.abort();
 assert.equal((await poll).status,499);
 const r=await f.command('on');
 assert.equal(r.body.outcome,'rejected');assert.equal(r.body.reason,'device_not_connected','nothing was sent, so this is not "unknown"');
});

// ---- Review of 12 December 2026, point 10: one expiry for On, from the phone's tap to the board.

test('an On accepted at 9.8 s is not handed to a board that polls 3.5 s later (reproduced at 13.3 s before the fix)',async t=>{
 const f=fixture(t,{deliverMs:4000});
 const id=randomUUID();
 const sent=f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()-9800).toISOString()},{'idempotency-key':id});
 await pause(20);f.advance(3500);
 const poll=await f.asBoard('POST','/v1/device/poll',status);
 assert.equal(poll.body.command,null,'an On older than 10 s must not be handed out');
 const r=await sent;
 assert.equal(r.status,409);assert.equal(r.body.outcome,'rejected');assert.equal(r.body.reason,'expired');
 assert.equal((await f.asBoard('POST','/v1/device/poll',status)).body.command,null,'and it is never delivered later');
 assert.equal((await f.asApp('GET','/v1/commands/'+id)).body.reason,'expired');
});

test('an On whose deadline passes while it waits is withdrawn as expired, not as "not connected"',async t=>{
 const f=fixture(t,{deliverMs:4000});
 const r=await f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()-9950).toISOString()},{'idempotency-key':randomUUID()});
 assert.equal(r.status,409);assert.equal(r.body.outcome,'rejected');assert.equal(r.body.reason,'expired');
});

test('the time left counts from the tap, and a phone clock that runs ahead cannot lengthen it',async t=>{
 const f=fixture(t);
 let poll=f.asBoard('POST','/v1/device/poll',status);
 let id=randomUUID();
 let sent=f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()-6000).toISOString()},{'idempotency-key':id});
 assert.equal((await poll).body.command.ttlMs,4000,'6 s of the 10 s were already used when the server got it');
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok'});await sent;
 f.advance(5000);
 poll=f.asBoard('POST','/v1/device/poll',status);id=randomUUID();
 sent=f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()+4000).toISOString()},{'idempotency-key':id});
 assert.equal((await poll).body.command.ttlMs,10000,'a clock 4 s ahead still gets 10 s, not 14 s');
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok'});await sent;
});

test('Off has no deadline: an Off sent 9.9 s after the tap and collected 3 s later still goes out',async t=>{
 const f=fixture(t,{deliverMs:4000});
 const id=randomUUID();
 const sent=f.asApp('POST','/v1/heater/commands',{action:'off',issuedAt:new Date(f.now()-9900).toISOString()},{'idempotency-key':id});
 await pause(20);f.advance(3000);
 const poll=await f.asBoard('POST','/v1/device/poll',status);
 assert.equal(poll.body.command.action,'off');assert.equal(poll.body.command.ttlMs,undefined);
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok'});
 assert.equal((await sent).body.outcome,'accepted');
});

test('the command says how long the poll was held, so the board can bound its age',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 await pause(10);f.advance(700);
 const id=randomUUID();const sent=f.command('on',id);
 const command=(await poll).body.command;
 assert.equal(command.heldMs,700);assert.equal(command.ttlMs,10000);
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok'});await sent;
});

test('a board that refuses an On as too old is reported as rejected with the reason; unknown reasons are dropped',async t=>{
 const f=fixture(t);
 for(const [reason,expected] of [['expired','expired'],['no_expiry','no_expiry'],['made-up',undefined]]){
  const poll=f.asBoard('POST','/v1/device/poll',status);
  const id=randomUUID();const sent=f.command('on',id);await poll;
  await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:409,message:'Too old',reason});
  const r=await sent;
  assert.equal(r.status,409);assert.equal(r.body.outcome,'rejected');assert.equal(r.body.reason,expected);
  f.advance(4000);
 }
});

// ---- Point 12: a second On must not restart the timer unless it is deliberate.

test('On while heat is already requested is refused without contacting the board; extend and Off still go out',async t=>{
 const f=fixture(t);
 const heating={...status,heatRequested:true,autoOffSeconds:600};
 let poll=f.asBoard('POST','/v1/device/poll',heating);
 const refused=await f.command('on');
 assert.equal(refused.status,409);assert.equal(refused.body.outcome,'rejected');assert.equal(refused.body.reason,'already_requested');
 let id=randomUUID();
 let sent=f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()).toISOString(),extend:true},{'idempotency-key':id});
 const extended=(await poll).body.command;
 assert.equal(extended.id,id,'the refused On was never queued');assert.equal(extended.extend,true);
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok',device:heating});
 assert.equal((await sent).body.outcome,'accepted');
 poll=f.asBoard('POST','/v1/device/poll',heating);id=randomUUID();sent=f.command('off',id);
 assert.equal((await poll).body.command.action,'off');
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok',device:status});await sent;
 assert.equal((await f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()).toISOString(),extend:'yes'},{'idempotency-key':randomUUID()})).status,400);
});

test('status says how old the report is, when it goes stale, and when Leafy will ask for Off',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',{...status,heatRequested:true,autoOffSeconds:600,lastCommandError:259});
 f.advance(24000);
 const r=(await f.asApp('GET','/v1/status')).body;
 assert.equal(r.observedAgeSeconds,24);assert.equal(r.staleAfterSeconds,45);
 assert.equal(r.heater.autoOffSeconds,576,'the countdown keeps running between reports');
 assert.equal(r.heater.requested,true);assert.equal(r.heater.actualState,'unknown');assert.equal(r.lastCommandError,259);
 await poll;
 const old=f.asBoard('POST','/v1/device/poll',{...status,heatRequested:true});
 assert.equal((await f.asApp('GET','/v1/status')).body.heater.autoOffSeconds,null,'older firmware sends no countdown');
 await old;
});

// ---- Point 11: completion and failure must not wait for a full 25 s poll.

test('a poll that reports a running sequence is held only briefly; an idle poll is held in full',async t=>{
 const f=fixture(t,{pollHoldMs:400,busyHoldMs:40,busyPollLimit:2});
 const timed=async body=>{const started=Date.now();const r=await f.asBoard('POST','/v1/device/poll',body);assert.equal(r.body.command,null);return Date.now()-started;};
 assert.ok(await timed({...status,requestBusy:true})<300,'busy: short hold');
 assert.ok(await timed({...status,requestBusy:true})<300,'still busy: short hold');
 assert.ok(await timed({...status,requestBusy:true})>=380,'a board that stays busy too long gets the normal hold');
 assert.ok(await timed(status)>=380,'idle: full hold');
 assert.ok(await timed({...status,requestBusy:true})<300,'the count starts again after an idle report');
});

test('a poll that reports a heat request is held for the shorter heat hold',async t=>{
 const f=fixture(t,{pollHoldMs:400,heatHoldMs:40});
 const timed=async body=>{const started=Date.now();await f.asBoard('POST','/v1/device/poll',body);return Date.now()-started;};
 assert.ok(await timed({...status,heatRequested:true})<300,'heat requested: the Off attempt is reported soon');
 assert.ok(await timed(status)>=380,'parked and idle: full hold');
});

test('the relayed countdown never reaches 0 by itself; only the board can say the timer has run out',async t=>{
 const f=fixture(t,{pollHoldMs:300});
 let poll=f.asBoard('POST','/v1/device/poll',{...status,heatRequested:true,autoOffSeconds:3});
 f.advance(20000);
 assert.equal((await f.asApp('GET','/v1/status')).body.heater.autoOffSeconds,1);
 await poll;
 poll=f.asBoard('POST','/v1/device/poll',{...status,heatRequested:true,autoOffSeconds:0,lastCommandError:268});
 const r=(await f.asApp('GET','/v1/status')).body;
 assert.equal(r.heater.autoOffSeconds,0);assert.equal(r.lastCommandError,268);
 await poll;
});

test('a board that could not send the first frames is reported as unknown, with the reason, never as rejected',async t=>{
 const f=fixture(t);
 const poll=f.asBoard('POST','/v1/device/poll',status);
 const id=randomUUID();const sent=f.command('on',id);await poll;
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:500,message:'Leafy could not send the request on the CAN bus. Check the car.',reason:'send_failed',device:{...status,heatRequested:true,autoOffSeconds:900,lastCommandError:259}});
 const r=await sent;
 assert.equal(r.status,502);assert.equal(r.body.outcome,'unknown');assert.equal(r.body.reason,'send_failed');
 const seen=(await f.asApp('GET','/v1/status')).body;
 assert.equal(seen.heater.requested,true);assert.equal(seen.lastCommandError,259);assert.equal(seen.heater.autoOffSeconds,900);
});

test('a command still reaches a board on a short busy poll',async t=>{
 const f=fixture(t,{pollHoldMs:400,busyHoldMs:200});
 const poll=f.asBoard('POST','/v1/device/poll',{...status,requestBusy:true,heatRequested:true});
 const id=randomUUID();const sent=f.command('off',id);
 assert.equal((await poll).body.command.id,id,'Off is delivered while the On sequence runs');
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,{status:202,message:'ok'});await sent;
});

// ---- H.6 review 2, finding 03: Off withdraws an On that the board has not collected.

test('Off withdraws an On still waiting for the board: the board gets only the Off',async t=>{
 const f=fixture(t,{deliverMs:4000,resultMs:1000});
 const onId=randomUUID(),offId=randomUUID();
 const on=f.command('on',onId);await pause(10);
 const off=f.command('off',offId);
 const stopped=await on;
 assert.equal(stopped.status,409);assert.equal(stopped.body.outcome,'rejected');assert.equal(stopped.body.reason,'cancelled');
 const poll=await f.asBoard('POST','/v1/device/poll',status);
 assert.equal(poll.body.command?.action,'off');assert.equal(poll.body.command.id,offId);
 await f.asBoard('POST',`/v1/device/commands/${offId}/result`,{status:202,message:'ok'});
 assert.equal((await off).body.outcome,'accepted');
 assert.equal((await f.asBoard('POST','/v1/device/poll',status)).body.command,null,'the On is never delivered later');
 assert.equal((await f.asApp('GET','/v1/commands/'+onId)).body.reason,'cancelled');
});

test('an On the board already has is not withdrawn: Off is refused as busy, and goes out afterwards',async t=>{
 const f=fixture(t,{resultMs:1000});
 const poll=f.asBoard('POST','/v1/device/poll',status);
 const onId=randomUUID();const on=f.command('on',onId);await poll;
 const busy=await f.command('off');
 assert.equal(busy.status,409);assert.equal(busy.body.error,'delivery_busy');
 await f.asBoard('POST',`/v1/device/commands/${onId}/result`,{status:202,message:'ok'});assert.equal((await on).body.outcome,'accepted');
 const next=f.asBoard('POST','/v1/device/poll',status);const offId=randomUUID();const off=f.command('off',offId);
 assert.equal((await next).body.command.action,'off');
 await f.asBoard('POST',`/v1/device/commands/${offId}/result`,{status:202,message:'ok'});await off;
});

test('only a valid Off withdraws, and never another Off; two Offs at once deliver one',async t=>{
 const f=fixture(t,{deliverMs:4000,resultMs:1000});
 const onId=randomUUID();const on=f.command('on',onId);await pause(10);
 const old=await f.asApp('POST','/v1/heater/commands',{action:'off',issuedAt:new Date(f.now()-60000).toISOString()},{'idempotency-key':randomUUID()});
 assert.equal(old.status,400);
 assert.equal((await f.command('on')).body.error,'delivery_busy','a second On does not withdraw the first');
 const first=randomUUID();const off=f.command('off',first);const second=await f.command('off');
 assert.equal(second.body.error,'delivery_busy');
 assert.equal((await on).body.reason,'cancelled');
 assert.equal((await f.asBoard('POST','/v1/device/poll',status)).body.command.id,first);
 await f.asBoard('POST',`/v1/device/commands/${first}/result`,{status:202,message:'ok'});
 assert.equal((await off).body.outcome,'accepted');
});

// ---- Finding 09: the same report sent twice is one observation.

test('a report sent again keeps its age and countdown, and is answered soon so that a new one follows',async t=>{
 const f=fixture(t,{pollHoldMs:400,busyHoldMs:40});
 const report={...status,uptimeMs:77,heatRequested:true,autoOffSeconds:600};
 const first=f.resend('POST','/v1/device/poll',report);f.advance(40000);
 const started=Date.now();const again=f.resend('POST','/v1/device/poll',report);
 const seen=(await f.asApp('GET','/v1/status')).body;
 assert.equal(seen.observedAgeSeconds,40);assert.equal(seen.heater.autoOffSeconds,560);assert.equal(seen.tractionBattery.ageSeconds,41);
 await first;await again;assert.ok(Date.now()-started<300,'no full hold on an old report');
 await f.resend('POST','/v1/device/poll',{...report,uptimeMs:40077,autoOffSeconds:560});
 assert.equal((await f.asApp('GET','/v1/status')).body.observedAgeSeconds,0);
});

// ---- The documented shapes: openapi.json forbids fields it does not list, so the replies must stay inside it.
test('status, command results and handed-out commands carry only what openapi.json documents',async t=>{
 const {readFileSync}=await import('node:fs');
 const spec=JSON.parse(readFileSync(new URL('../openapi.json',import.meta.url),'utf8')).components.schemas;
 const within=(value,schema,name)=>{for(const key of Object.keys(value))assert.ok(key in schema.properties,`${name}.${key} is not documented`);
  for(const key of schema.required??[])assert.ok(key in value,`${name}.${key} is required`);};
 const f=fixture(t);
 let poll=f.asBoard('POST','/v1/device/poll',{...status,heatRequested:true,autoOffSeconds:600});
 const seen=(await f.asApp('GET','/v1/status')).body;
 within(seen,spec.Status,'Status');within(seen.heater,spec.Status.properties.heater,'Status.heater');within(seen.tractionBattery,spec.Status.properties.tractionBattery,'Status.tractionBattery');
 within(seen.supply,spec.Status.properties.supply,'Status.supply');
 for(const reason of ['usb_power','supply_unknown','bench_mode'])for(const name of ['CommandResult','DeviceResult'])assert.ok(spec[name].properties.reason.enum.includes(reason),`${name} documents ${reason}`);
 const refused=(await f.command('on')).body;
 within(refused,spec.CommandResult,'CommandResult');assert.ok(spec.CommandResult.properties.reason.enum.includes(refused.reason));
 const id=randomUUID();
 const sent=f.asApp('POST','/v1/heater/commands',{action:'on',issuedAt:new Date(f.now()).toISOString(),extend:true},{'idempotency-key':id});
 const command=(await poll).body.command;
 within(command,spec.DeviceCommand,'DeviceCommand');
 const result={status:500,message:'x',reason:'send_failed',device:status};
 within(result,spec.DeviceResult,'DeviceResult');assert.ok(spec.DeviceResult.properties.reason.enum.includes('send_failed'));
 await f.asBoard('POST',`/v1/device/commands/${id}/result`,result);
 const unknown=(await sent).body;
 within(unknown,spec.CommandResult,'CommandResult');assert.ok(spec.CommandResult.properties.reason.enum.includes(unknown.reason));
 for(const key of Object.keys({action:1,issuedAt:1,extend:1}))assert.ok(key in spec.Command.properties);
});

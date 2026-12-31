import {timingSafeEqual} from 'node:crypto';
import {existsSync, readFileSync, mkdirSync, openSync, writeFileSync, fsyncSync, closeSync, renameSync} from 'node:fs';
import {dirname} from 'node:path';

const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
// One expiry for On, counted from the phone's tap: intake, relay hand-out and the board all use it.
const ON_MAX_AGE_MS=10000;
// The local bridge reads the board on every status request, so only the app's own fetch can go stale.
const LOCAL_STALE_AFTER_SECONDS=15;
// Why a command was not started. Passed on from the board or set here; anything else is dropped.
const REASONS=['expired','no_expiry','already_requested','not_started','usb_power','supply_unknown','bench_mode'];
// Where the board's power comes from (Rev H.4 firmware). Older firmware and Rev G do not say.
const SOURCES=['car','usb','unknown','bench','not_indicated'];
// The board tried and the first frames failed: what the car saw is not known, so this is never "rejected".
const SEND_FAILED='send_failed';
const reply=(status,body)=>({status,body});
const error=(status,code,message)=>reply(status,{error:code,message});
function equal(a,b){const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
function save(path,data){
 mkdirSync(dirname(path),{recursive:true,mode:0o700});
 const temp=path+'.tmp';const fd=openSync(temp,'w',0o600);
 try{writeFileSync(fd,JSON.stringify(data));fsyncSync(fd);}finally{closeSync(fd);}
 renameSync(temp,path);
 const directory=openSync(dirname(path),'r');try{fsyncSync(directory);}finally{closeSync(directory);}
}
function normalizeStatus(data,at,nowMs=Date.parse(at),staleAfterSeconds=LOCAL_STALE_AFTER_SECONDS){
 if(data.schemaVersion!==1||typeof data.canWriteEnabled!=='boolean'||typeof data.requestBusy!=='boolean'||typeof data.heatRequested!=='boolean'||!Number.isInteger(data.lastCommandError)||!Number.isFinite(data.protectedSupplyMv)||data.protectedSupplyMv<0||data.protectedSupplyMv>100000)throw Error('Invalid board status');
 const value=data.socTenths,age=data.socAgeMs;
 const available=Number.isInteger(value)&&value>=0&&value<=1000&&Number.isFinite(age)&&age>=0;
 if(value!==null&&value!==undefined&&!available)throw Error('Invalid battery status');
 // Seconds until Leafy's own timer asks the car for Off (0 = the timer has run out). Older firmware does not send it.
 const autoOff=data.autoOffSeconds;
 const autoOffSeconds=data.heatRequested&&Number.isFinite(autoOff)&&autoOff>=0&&autoOff<=86400?Math.round(autoOff):null;
 // How old this observation is on the server's own clock, so a client need not trust its own clock for it.
 const observedAgeSeconds=Math.max(0,Math.round((nowMs-Date.parse(at))/100)/10);
 // Rev H.4 firmware: the supply source, whether the 12 V reading is a real battery reading, a restart during heating
 // and the modem state. All optional: older firmware leaves them out and the fields are then null or false.
 const supply={source:SOURCES.includes(data.supplySource)?data.supplySource:null,batteryValid:typeof data.batteryValid==='boolean'?data.batteryValid:null};
 const lte=typeof data.lte==='string'&&/^[a-z_]{1,24}$/.test(data.lte)?data.lte:null;
 return {apiVersion:1,deviceReachable:true,observedAt:at,observedAgeSeconds,staleAfterSeconds,protectedSupplyVolts:data.protectedSupplyMv>0?data.protectedSupplyMv/1000:null,
  supply,uncertainAfterRestart:data.uncertainAfterRestart===true,lte,
  canWriteEnabled:data.canWriteEnabled,requestBusy:data.requestBusy,lastCommandError:data.lastCommandError,
  heater:{requested:data.heatRequested,actualState:'unknown',autoOffSeconds},
  tractionBattery:{socPercent:available?value/10:null,ageSeconds:available?Math.floor(age/1000):null,
   availability:available?(age<=120000?'fresh':'stale'):(data.telemetryEnabled?'unavailable':'unsupported'),
   source:available?'ev_can_0x55b_bms':null}};
}
function legacyStatus(text,at,nowMs,staleAfterSeconds){
 const mv=/^Protected supply: ([0-9]+\.[0-9]+) V \(after input diode\)$/m.exec(text);
 const errorCode=/^Last command error: (-?\d+)$/m.exec(text);
 if(!mv||!errorCode||!/^CAN controls: (enabled|locked for commissioning)$/m.test(text)||!/^Request sequence: (idle|running)$/m.test(text)||!/^Local heat request \/ timer: (none|active or outcome uncertain)$/m.test(text))throw Error('Invalid legacy status');
 return normalizeStatus({schemaVersion:1,canWriteEnabled:text.includes('CAN controls: enabled'),protectedSupplyMv:Number(mv[1])*1000,
  requestBusy:text.includes('Request sequence: running'),heatRequested:text.includes('Local heat request / timer: active'),lastCommandError:Number(errorCode[1]),socTenths:null,socAgeMs:null,telemetryEnabled:false},at,nowMs,staleAfterSeconds);
}
export function createApp({token,deviceKey,deviceURL,statePath,fetchImpl=fetch,now=Date.now,relay=null}){
 if(typeof token!=='string'||token.length<32||typeof deviceKey!=='string'||deviceKey.length<12||token===deviceKey||!statePath)throw Error('Set distinct app token (32+ characters), device key (12+) and state path');
 // Relay mode is reachable from the internet: require a long device key.
 if(relay&&deviceKey.length<32)throw Error('Relay mode needs a device key of 32+ characters');
 const url=relay?null:new URL(deviceURL);
 if(url&&(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash||url.pathname!=='/'))throw Error('Device URL must be a fixed HTTP(S) origin');
 let records=existsSync(statePath)?JSON.parse(readFileSync(statePath,'utf8')):{};
 if(!records||Array.isArray(records)||typeof records!=='object')throw Error('Invalid command ledger');
 // A process crash can occur after delivery but before the reply was saved.
 // Preserve every reserved ID and never replay it after restart.
 for(const [id,r] of Object.entries(records)){
  if(!uuid.test(id)||!r?.body||!Number.isInteger(r.status))throw Error('Invalid command ledger');
  if(r.body.outcome==='pending'){r.status=502;r.body.outcome='unknown';r.body.message='Server restarted during delivery. Check the car; this command will not be resent.';}
 }
 if(Object.keys(records).length)save(statePath,records);
 let lastOn=-Infinity;
 let delivery=null; // {done}: the one command on its way to the board. done resolves when its result is recorded.
 async function board(path,method='GET',extra={},timeoutMs=3500){
  const signal=AbortSignal.timeout(Math.max(1,Math.min(3500,timeoutMs)));
  const response=await fetchImpl(url.origin+path,{method,headers:{'X-Leaf-Key':deviceKey,...extra},redirect:'error',signal});
  let text='';const reader=response.body?.getReader();
  if(reader){try{while(true){const {done,value}=await reader.read();if(done)break;text+=Buffer.from(value).toString('utf8');if(text.length>8192)throw Error('Oversized response');}}finally{await reader.cancel().catch(()=>{});}}
  return {status:response.status,text,reason:response.headers?.get?.('x-leaf-reason')??undefined};
 }
 async function status(){
  let response;try{
   if(relay)response=await relay.status();
   else{response=await board('/api/v1/status');if(response.status===404)response={...await board('/api/status'),legacy:true};}
  }
  catch{return reply(503,{error:'device_unreachable',deviceReachable:false,message:'Cannot read Leafy. No command was sent.'});}
  if(response.status!==200)return error(502,'device_status_failed','Board rejected status access. Check the server device key and firmware.');
  const at=response.observedAt??new Date(now()).toISOString(),stale=response.staleAfterSeconds??LOCAL_STALE_AFTER_SECONDS;
  try{return reply(200,response.legacy?legacyStatus(response.text,at,now(),stale):normalizeStatus(JSON.parse(response.text),at,now(),stale));}
  catch{return error(502,'invalid_device_status','Board returned an unrecognized status response.');}
 }
 async function command(headers,body){
  const rawID=headers['idempotency-key'];
  const id=typeof rawID==='string'?rawID.toLowerCase():null;
  if(!uuid.test(id??'')||!body||Array.isArray(body)||!['on','off'].includes(body.action)||Object.keys(body).some(k=>!['action','issuedAt','extend'].includes(k))||(body.extend!==undefined&&typeof body.extend!=='boolean'))return error(400,'invalid_command','Use a UUID Idempotency-Key and JSON action (on/off), issuedAt, optional extend (true/false).');
  if(records[id])return records[id].body.action===body.action?records[id]:error(409,'idempotency_conflict','That ID belongs to a different action.');
  // Off does not wait behind an On that the board has not collected yet: that On is withdrawn instead.
  const overtakes=body.action==='off'&&relay?.onWaiting()===true;
  if(delivery&&!overtakes)return error(409,'delivery_busy','Another request is still being delivered. No command sent. Wait for its result, then explicitly request Off if needed.');
  const issued=typeof body.issuedAt==='string'?Date.parse(body.issuedAt):NaN;
  if(!Number.isFinite(issued)||now()-issued>ON_MAX_AGE_MS||issued-now()>5000)return error(400,'expired_command','Command must be issued now. Check your phone clock; offline commands are not queued.');
  // First of all, before anything below can fail: from here on this On is not delivered.
  if(overtakes)relay.withdrawOn();
  // On keeps this one deadline all the way to the board. A phone clock that runs ahead cannot lengthen it. Off never expires on the way.
  const on=body.action==='on',extend=on&&body.extend===true;
  const deadline=on?Math.min(issued,now())+ON_MAX_AGE_MS:undefined;
  if(body.action==='on'&&now()-lastOn<3000)return error(429,'on_rate_limited','Wait before sending another new On request. Off remains available.');
  if(Object.keys(records).length>=10000)return error(503,'ledger_full','Command history is full; maintenance is required. No command sent.');
  records[id]=reply(202,{commandId:id,action:body.action,outcome:'pending',actualHeaterState:'unknown',createdAt:new Date(now()).toISOString(),message:'Delivery in progress; do not create a new command to retry.'});
  // Persist before touching the vehicle; failure to persist means fail closed.
  try{save(statePath,records);}catch{delete records[id];return error(503,'storage_failed','Cannot record command safely. No command sent.');}
  const before=delivery;let finished;const mine=delivery={done:new Promise(resolve=>finished=resolve)};
  let response;
  if(before)await before.done; // The withdrawn On: its own result is recorded first.
  // A second On while heat is already requested would restart Leafy's 15-minute timer. That needs a deliberate
  // `extend`, not a client acting on an old screen. Relay: judged from the board's last report. Local: the board decides.
  if(on&&!extend&&relay?.lastReport()?.heatRequested===true)response={notDelivered:true,alreadyRequested:true};
  else{
   if(on)lastOn=now();
   // Local bridge: the request to the board is given up when the On's 10 s run out, never later.
   try{response=relay?await relay.send(body.action,id,{deadline,extend}):await board('/api/'+body.action,'POST',on&&!extend?{'X-Leaf-Only-If-Idle':'1'}:{},on?deadline-now():3500);}
   catch{response=null;}
  }
  let outcome='unknown',code=502,message='Delivery outcome unknown. Check the car. This command will not be resent.';
  let reason;
  if(response?.notDelivered){
   outcome='rejected';
   if(response.cancelled){code=409;reason='cancelled';message='Off was requested before Leafy collected this On. The On was withdrawn and nothing was sent to the car.';}
   else if(response.expired){code=409;reason='expired';message='The request was too old before Leafy collected it. Nothing was sent.';}
   else if(response.alreadyRequested){code=409;reason='already_requested';message='Heat is already requested. Nothing was sent, and the timer was not restarted.';}
   else{code=503;reason='device_not_connected';message='Leafy is not connected to the server right now. Nothing was sent.';}
  }
  else if(response?.status===202){outcome='accepted';code=202;message='Leafy accepted the request. This does not confirm the heater state.';}
  else if(response&&[400,401,403,409,429].includes(response.status)){
   outcome='rejected';code=response.status===401?502:response.status;
   if(REASONS.includes(response.reason))reason=response.reason;
   message=reason==='expired'||reason==='no_expiry'?'Leafy refused the request because it was too old, or its age could not be checked, when it arrived. Nothing was sent to the car.':
    reason==='already_requested'?'Heat is already requested. Nothing was sent, and the timer was not restarted.':
    reason==='not_started'?'Leafy could not start the request: low/unknown protected voltage or a command is busy.':
    reason==='usb_power'?'Leafy is running on USB power. Heat on is locked until the car supply is present. Nothing was sent.':
    reason==='supply_unknown'?'Leafy cannot tell where its power comes from. Heat on is locked. Nothing was sent.':
    reason==='bench_mode'?'Leafy is in bench mode: CAN is locked. Nothing was sent.':
    response.status===409?'Leafy rejected the request: low/unknown protected voltage or a command is busy.':'Leafy rejected the command. Check device configuration.';
  }
  else if(response?.reason===SEND_FAILED){reason=SEND_FAILED;message='Leafy could not send the request on the CAN bus. Outcome unknown: check the car. This command will not be resent.';}
  records[id]=reply(code,{...records[id].body,outcome,message,...(reason?{reason}:{})});
  try{save(statePath,records);}catch{
   records[id]=reply(502,{...records[id].body,outcome:'unknown',message:'Could not persist the result. Check the car; do not resend with a new ID.'});
  }
  if(delivery===mine)delivery=null;
  finished();
  return records[id];
 }
 // Routes the board itself calls in relay mode, authenticated with the device key.
 function device(method,path,headers,body,signal){
  if(typeof headers.authorization!=='string'||!equal(headers.authorization,'Bearer '+deviceKey))return error(401,'unauthorized','A valid device key is required.');
  if(method==='POST'&&path==='/v1/device/poll')return relay.poll(body,signal);
  const match=/^\/v1\/device\/commands\/([^/]+)\/result$/.exec(path);
  if(method==='POST'&&match&&uuid.test(match[1]))return relay.result(match[1].toLowerCase(),body);
  return error(404,'not_found','Unknown device route.');
 }
 return {async dispatch({method,path,headers={},body,signal}){
  if(relay&&path.startsWith('/v1/device/'))return device(method,path,headers,body,signal);
  if(typeof headers.authorization!=='string'||!equal(headers.authorization,'Bearer '+token))return error(401,'unauthorized','A valid app token is required.');
  if(method==='GET'&&path==='/v1/status')return status();
  if(method==='POST'&&path==='/v1/heater/commands')return command(headers,body);
  const match=/^\/v1\/commands\/([^/]+)$/.exec(path);
  if(method==='GET'&&match&&uuid.test(match[1]))return records[match[1].toLowerCase()]?reply(200,records[match[1].toLowerCase()].body):error(404,'command_not_found','No command with that ID is recorded.');
  return error(404,'not_found','Unknown API route.');
 }};
}

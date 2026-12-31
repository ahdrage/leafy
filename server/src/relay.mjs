// Relay transport: Leafy connects OUT to this server and holds a long-poll.
// The server never opens a connection to the car, so it can run in the cloud
// while the board sits behind a home router (or, later, a mobile network).
//
// Safety rules carried over from the local bridge:
// - A command is handed to the board at most once.
// - A command the board has not collected within `deliverMs` is withdrawn and
//   reported as not sent; it is never delivered later (no offline queue).
// - An Off withdraws an On the board has not collected. An On it has collected is never withdrawn.
// - A command the board collected but never answered is "unknown", not retried.
// - An On carries one deadline from the phone's tap. It is checked again when
//   the board collects it, and the time left (`ttlMs`) travels with it together
//   with how long this poll was held (`heldMs`), so the board can check once
//   more after the reply has crossed the network. Off has no deadline.
// - While the board reports a running sequence its poll is held only briefly
//   (`busyHoldMs`), and while it reports a heat request for `heatHoldMs`, so
//   completion, failure and the Off attempt reach the server promptly instead
//   of after a full `pollHoldMs`. A parked, idle board keeps the long hold.
export function createRelay({now=Date.now,pollHoldMs=25000,busyHoldMs=1000,busyPollLimit=12,heatHoldMs=5000,deliverMs=4000,resultMs=6000,staleMs=45000}={}){
 let latest=null;      // {data, at}: the board's last status report
 let waiting=null;     // the board's open long-poll, if any
 let queued=null;      // the one command waiting for, or with, the board
 let repeated=false;   // the last report was one we already had
 let busyPolls=0;      // consecutive polls that reported a running sequence
 const reply=(status,body)=>({status,body});

 function remember(data){
  if(!data||typeof data!=='object'||Array.isArray(data)||data.schemaVersion!==1)return false;
  // Every report the board builds has a new uptime. The same uptime means the same report sent again after a
  // lost reply (firmware from before 28 December 2026 does that): it keeps the time it first arrived.
  repeated=latest!==null&&Number.isFinite(data.uptimeMs)&&data.uptimeMs===latest.data.uptimeMs;
  latest={data,at:repeated?latest.at:now()};return true;
 }
 // Hands the queued command to the board, or withdraws it when an On has outlived its deadline.
 function take(heldMs){
  const command=queued;clearTimeout(command.deliverTimer);
  if(command.deadline!==undefined&&now()>=command.deadline){
   queued=null;command.resolve({status:409,notDelivered:true,expired:true,text:'Expired before Leafy collected it'});
   return null;
  }
  command.taken=true;
  command.resultTimer=setTimeout(()=>{if(queued===command){queued=null;command.reject(Error('no result'));}},resultMs);
  const out={id:command.id,action:command.action,heldMs:Math.max(0,Math.round(heldMs))};
  if(command.deadline!==undefined)out.ttlMs=command.deadline-now();
  if(command.extend)out.extend=true;
  return out;
 }
 return {
  // POST /v1/device/poll — body is the board's /api/v1/status JSON.
  // `signal` aborts when the board's connection closes, so a dropped poll never receives a command.
  async poll(body,signal){
   if(!remember(body))return reply(400,{error:'invalid_status'});
   const arrived=now(),old=repeated;
   if(waiting){waiting(false);waiting=null;} // A newer poll replaces the older one, which gets no command.
   if(queued&&!queued.taken)return reply(200,{command:take(0)});
   // A board that keeps saying "busy" far longer than a sequence lasts gets the normal hold again.
   busyPolls=body.requestBusy===true?busyPolls+1:0;
   // A report we already had is answered soon, so that the board sends a new one.
   const hold=Math.min(pollHoldMs,old||busyPolls>0&&busyPolls<=busyPollLimit?busyHoldMs:body.heatRequested===true?heatHoldMs:pollHoldMs);
   return new Promise(resolve=>{
    const respond=deliver=>{clearTimeout(timer);resolve(reply(200,{command:deliver&&queued&&!queued.taken?take(now()-arrived):null}));};
    const timer=setTimeout(()=>{if(waiting===respond)waiting=null;resolve(reply(200,{command:null}));},hold);
    waiting=respond;
    signal?.addEventListener('abort',()=>{if(waiting===respond){waiting=null;clearTimeout(timer);resolve(reply(499,{error:'closed'}));}},{once:true});
   });
  },
  // POST /v1/device/commands/{id}/result — {status, message, reason?, device?}.
  result(id,body){
   if(!queued||queued.id!==id||!queued.taken)return reply(404,{error:'command_not_waiting'});
   if(!body||!Number.isInteger(body.status)||typeof body.message!=='string')return reply(400,{error:'invalid_result'});
   if(body.device)remember(body.device);
   const command=queued;queued=null;clearTimeout(command.resultTimer);
   command.resolve({status:body.status,text:body.message.slice(0,200),...(typeof body.reason==='string'?{reason:body.reason.slice(0,40)}:{})});
   return reply(200,{ok:true});
  },
  // Same shape as the local transport used by app.mjs. Ages count from the board's report, not from this read.
  async status(){
   if(!latest||now()-latest.at>staleMs)throw Error('board not connected');
   const elapsed=now()-latest.at,data={...latest.data};
   if(Number.isFinite(data.socAgeMs))data.socAgeMs+=elapsed;
   // The countdown keeps running between reports, but only the board itself may say that it has run out (0).
   if(Number.isFinite(data.autoOffSeconds)&&data.autoOffSeconds>0)data.autoOffSeconds=Math.max(1,Math.ceil(data.autoOffSeconds-elapsed/1000));
   return {status:200,text:JSON.stringify(data),observedAt:new Date(latest.at).toISOString(),staleAfterSeconds:staleMs/1000};
  },
  // The board's last report while it still counts as connected, else null. Read-only: never contacts the board.
  lastReport(){return latest&&now()-latest.at<=staleMs?latest.data:null;},
  // `deadline` (ms on this server's clock) only for On; `extend` marks a deliberate On while heat is already requested.
  send(action,id,{deadline,extend=false}={}){
   if(queued)return Promise.reject(Error('busy'));
   return new Promise((resolve,reject)=>{
    const command={id,action,taken:false,resolve,reject,deadline,extend};queued=command;
    const expires=deadline===undefined?Infinity:deadline-now();
    command.deliverTimer=setTimeout(()=>{
     if(queued===command&&!command.taken){
      queued=null;
      resolve(expires<=deliverMs?{status:409,notDelivered:true,expired:true,text:'Expired before Leafy collected it'}:{status:503,notDelivered:true,text:'Leafy is not connected'});
     }
    },Math.max(0,Math.min(deliverMs,expires)));
    if(waiting){const respond=waiting;waiting=null;respond(true);}
   });
  },
  onWaiting(){return !!queued&&!queued.taken&&queued.action==='on';},
  // Off was requested: takes back an On that the board has not collected. False when there is none to take back.
  withdrawOn(){
   if(!this.onWaiting())return false;
   const command=queued;queued=null;clearTimeout(command.deliverTimer);
   command.resolve({status:409,notDelivered:true,cancelled:true,text:'Withdrawn: Off was requested'});
   return true;
  },
  connected(){return !!latest&&now()-latest.at<=staleMs;}
 };
}

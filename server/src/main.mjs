import {resolve} from 'node:path';
import {openSync,closeSync,unlinkSync,mkdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {createApp} from './app.mjs';
import {createHTTPServer} from './http.mjs';
import {createRelay} from './relay.mjs';
const statePath=resolve(process.env.LEAFY_STATE_PATH??'server/data/commands.json');
// Relay: the board connects out to this server (cloud hosting). Local: this server calls the board's LAN address.
const relayMode=process.env.LEAFY_MODE==='relay';
// Behind a platform HTTPS proxy (Railway): listen on all interfaces, port from the platform.
const proxied=process.env.LEAFY_BEHIND_HTTPS_PROXY==='true';
const host=process.env.LEAFY_BIND??(proxied?'0.0.0.0':'127.0.0.1');
const port=Number(process.env.LEAFY_PORT??process.env.PORT??8787);
let lock;
try{
 if(!Number.isInteger(port)||port<1||port>65535)throw Error('invalid port');
 if(proxied&&!relayMode)throw Error('Public hosting is only supported in relay mode');
 if(!['127.0.0.1','::1'].includes(host)&&!proxied&&process.env.LEAFY_ALLOW_LAN_HTTP!=='true')throw Error('Set LEAFY_ALLOW_LAN_HTTP=true only for a trusted home network or private VPN');
 mkdirSync(dirname(statePath),{recursive:true,mode:0o700});
 // One process per ledger. Never silently take over a crashed process's lock,
 // unless the platform guarantees a single instance (Railway: one replica, volume attached).
 lock=openSync(statePath+'.lock',process.env.LEAFY_SINGLE_INSTANCE_PLATFORM==='true'?'w':'wx',0o600);
 const relay=relayMode?createRelay():null;
 const app=createApp({token:process.env.LEAFY_API_TOKEN,deviceKey:process.env.LEAFY_DEVICE_KEY,deviceURL:process.env.LEAFY_DEVICE_URL,statePath,relay});
 const server=createHTTPServer(app);
 const cleanup=()=>{if(lock!==undefined){closeSync(lock);unlinkSync(statePath+'.lock');lock=undefined;}};
 process.on('exit',cleanup);
 for(const signal of ['SIGTERM','SIGINT'])process.on(signal,()=>{server.close(()=>process.exit(0));server.closeAllConnections();});
 server.on('error',()=>{console.error('Server could not listen. Check the bind address and port.');process.exit(1);});
 server.listen(port,host,()=>console.log(`Leafy API listening on ${host}:${port} (${relayMode?'relay: waiting for the board to connect':'local: calling the board on the LAN'}). No commands queued on startup.`));
}catch{
 if(lock!==undefined){closeSync(lock);unlinkSync(statePath+'.lock');}
 console.error('Leafy API startup refused. Check configuration, state permissions, or an existing/stale .lock file. Do not delete a lock while another instance is running.');process.exit(1);
}

import http from 'node:http';
// The board's own routes (relay mode). Only these keep their connection open between requests:
// the board polls again at once, so one TLS session can carry every poll and result instead of a
// new handshake about every 25 s. App routes still close after each reply.
const deviceRoute=url=>typeof url==='string'&&url.startsWith('/v1/device/');
export function createHTTPServer(app){
 const server=http.createServer({maxHeaderSize:8192},async(req,res)=>{
  const persistent=deviceRoute(req.url);
  function send(status,body){
   // A refused or failed device request still closes, so a confused peer starts from a clean connection.
   const keep=persistent&&status===200;
   res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...(keep?{}:{'Connection':'close'})});res.end(JSON.stringify(body));
  }
  try{
   // Browser requests are not part of the native-app API. No CORS or cookies.
   if(req.headers.origin)return send(403,{error:'browser_origin_not_allowed'});
   let body;
   if(req.method==='POST'){
    if(req.headers['content-type']?.split(';')[0].trim()!=='application/json')return send(415,{error:'json_required'});
    if(Number(req.headers['content-length'])>2048)return send(413,{error:'body_too_large'});
    let text='';for await(const chunk of req){text+=chunk.toString('utf8');if(Buffer.byteLength(text)>2048)return send(413,{error:'body_too_large'});}
    try{body=JSON.parse(text);}catch{return send(400,{error:'invalid_json'});}
   }
   // The board's long-poll is held open for up to 25 s; give it room before the socket idles out.
   if(persistent)req.socket.setTimeout(45000);
   // Tell the app when the client goes away before the reply, e.g. a board dropping its long-poll.
   const closed=new AbortController();res.on('close',()=>{if(!res.writableEnded)closed.abort();});
   const result=await app.dispatch({method:req.method,path:req.url,headers:req.headers,body,signal:closed.signal});
   if(res.destroyed)return;send(result.status,result.body);
  }catch{if(!res.headersSent)send(500,{error:'internal_error',message:'Unexpected server error. Do not automatically repeat a command.'});else res.destroy();}
 });
 // Requests per connection are not limited: app replies carry "Connection: close", device replies do not.
 // An idle kept-alive device connection is closed after 10 s; the board normally polls again within a second.
 server.requestTimeout=10000;server.headersTimeout=10000;server.keepAliveTimeout=10000;server.maxConnections=32;server.setTimeout(10000,s=>s.destroy());
 return server;
}

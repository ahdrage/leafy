#include "ota_service.hpp"
#include <atomic>
#include <cinttypes>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "esp_app_desc.h"
#include "esp_app_format.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "sdkconfig.h"
#if CONFIG_SECURE_SIGNED_ON_UPDATE
#include "esp_secure_boot.h"
#endif
// A new version must be confirmed by the PC within this time, or the previous one is started again.
#ifndef LEAF_OTA_CONFIRM_SECONDS
#define LEAF_OTA_CONFIRM_SECONDS 300
#endif
#ifndef LEAF_BOARD_REV_H
#define LEAF_BOARD_REV_H 0
#endif
namespace {
const char* TAG="ota";
RTC_NOINIT_ATTR leaf::LogRing<4096> ring;
SemaphoreHandle_t ring_lock;
vprintf_like_t console;
std::atomic<bool> pending{false},receiving{false}; // receiving stays set when an accepted update restarts the board
bool signed_app=false;
int64_t deadline_us=0;
bool(*authorized)(httpd_req_t*);
leaf::OtaConditions(*conditions)();
void(*quiet)();

int log_copy(const char* format,va_list args){
 va_list copy;va_copy(copy,args);
 const int written=console(format,args);
 static char line[256]; // guarded by ring_lock: the callers' stacks can be small
 if(!xPortInIsrContext()&&xSemaphoreTake(ring_lock,1)==pdTRUE){
  int length=vsnprintf(line,sizeof(line),format,copy);
  if(length>=static_cast<int>(sizeof(line)))length=sizeof(line)-1;
  if(length>0)ring.append(line,length);
  xSemaphoreGive(ring_lock);
 }
 va_end(copy);return written;
}
bool is_signed(){
#if CONFIG_SECURE_SIGNED_ON_UPDATE
 esp_image_sig_public_key_digests_t digests{};
 return esp_secure_boot_get_signature_blocks_for_running_app(false,&digests)==ESP_OK&&digests.num_digests>0;
#else
 return false; // Without signature checking, updates over Wi-Fi stay off.
#endif
}
void restart_task(void*){vTaskDelay(pdMS_TO_TICKS(1000));if(quiet)quiet();esp_restart();}
void rollback_task(void*){
 ESP_LOGE(TAG,"Update was not confirmed in time: going back to the previous version");
 vTaskDelay(pdMS_TO_TICKS(200));if(quiet)quiet();
 const auto err=esp_ota_mark_app_invalid_rollback_and_reboot(); // only returns on failure
 ESP_LOGE(TAG,"Rollback failed: %s",esp_err_to_name(err));vTaskDelete(nullptr);
}
void confirm_timeout(void*){if(pending)xTaskCreate(rollback_task,"ota_rollback",4096,nullptr,5,nullptr);}
esp_err_t reply(httpd_req_t* r,const char* code,const char* text){
 httpd_resp_set_hdr(r,"Cache-Control","no-store");httpd_resp_set_status(r,code);return httpd_resp_sendstr(r,text);
}
esp_err_t no_key(httpd_req_t* r){return reply(r,"401 Unauthorized","Control key missing or incorrect.");}
leaf::OtaConditions now(){
 auto c=conditions();c.pending_confirm=pending;c.signed_app=signed_app;return c;
}
// Reads exactly `length` bytes. False if the sender disappears.
bool receive(httpd_req_t* r,char* buffer,size_t length){
 int quiet_periods=0;
 for(size_t got=0;got<length;){
  const int n=httpd_req_recv(r,buffer+got,length-got);
  if(n==HTTPD_SOCK_ERR_TIMEOUT&&++quiet_periods<4)continue;
  if(n<=0)return false;
  got+=n;quiet_periods=0;
 }
 return true;
}
bool same_project(const char* first){
 esp_app_desc_t incoming;
 memcpy(&incoming,first+sizeof(esp_image_header_t)+sizeof(esp_image_segment_header_t),sizeof(incoming));
 return incoming.magic_word==ESP_APP_DESC_MAGIC_WORD&&
  strncmp(incoming.project_name,esp_app_get_description()->project_name,sizeof(incoming.project_name))==0;
}
esp_err_t upload(httpd_req_t* r){
 if(!authorized(r))return no_key(r);
 const auto* slot=esp_ota_get_next_update_partition(nullptr);
 if(!slot)return reply(r,"409 Conflict","No free program slot. Flash over USB first.");
 const char* reason=leaf::ota_block(now());
 if(!reason)reason=leaf::ota_size_block(r->content_len,slot->size);
 if(reason){ESP_LOGW(TAG,"Update refused: %s",reason);return reply(r,"409 Conflict",reason);}
 constexpr size_t BLOCK=4096;
 char* buffer=static_cast<char*>(malloc(BLOCK));
 if(!buffer)return reply(r,"500 Internal Server Error","Out of memory.");
 ESP_LOGI(TAG,"Receiving %u bytes into %s",static_cast<unsigned>(r->content_len),slot->label);
 receiving=true;
 wifi_ps_type_t sleep=WIFI_PS_MIN_MODEM;esp_wifi_get_ps(&sleep);esp_wifi_set_ps(WIFI_PS_NONE);
 esp_ota_handle_t handle=0;bool open=false;
 const char* code="500 Internal Server Error";const char* problem=nullptr;
 size_t left=r->content_len;bool first=true;
 while(left&&!problem){
  const size_t length=left<BLOCK?left:BLOCK;
  if(!receive(r,buffer,length)){code="400 Bad Request";problem="Transfer was interrupted.";break;}
  if(first){
   first=false;
   if(!same_project(buffer)){code="422 Unprocessable Entity";problem="This is not Leafy firmware.";break;}
   if(esp_ota_begin(slot,OTA_WITH_SEQUENTIAL_WRITES,&handle)!=ESP_OK){problem="Could not open the program slot.";break;}
   open=true;
   // Only the written part is erased otherwise. A signature left there by an earlier file must not
   // count for this one: every file has to bring its own.
   const size_t end=(r->content_len+BLOCK-1)/BLOCK*BLOCK;
   if(end<slot->size&&esp_partition_erase_range(slot,end,BLOCK)!=ESP_OK){problem="Erasing flash failed.";break;}
  }
  if(esp_ota_write(handle,buffer,length)!=ESP_OK){problem="Writing to flash failed.";break;}
  left-=length;
 }
 free(buffer);
 if(problem){if(open)esp_ota_abort(handle);}
 // Checks the image hash and that it is signed with the same key as the running version.
 else if(esp_ota_end(handle)!=ESP_OK){code="422 Unprocessable Entity";problem="Firmware is damaged or not signed with the right key.";}
 // The relay can have delivered an On while the file was arriving.
 else if((reason=leaf::ota_block(now()))){code="409 Conflict";problem=reason;}
 else if(esp_ota_set_boot_partition(slot)!=ESP_OK)problem="Could not select the new version.";
 if(problem){
  receiving=false;esp_wifi_set_ps(sleep);ESP_LOGE(TAG,"Update rejected: %s",problem);return reply(r,code,problem);
 }
 ESP_LOGI(TAG,"Update accepted, restarting into %s",slot->label);
 const auto sent=reply(r,"200 OK","Update accepted. Restarting; confirm the new version.");
 xTaskCreate(restart_task,"ota_restart",4096,nullptr,5,nullptr);
 return sent;
}
esp_err_t confirm(httpd_req_t* r){
 if(!authorized(r))return no_key(r);
 if(!pending)return reply(r,"200 OK","Nothing to confirm.");
 if(esp_ota_mark_app_valid_cancel_rollback()!=ESP_OK)return reply(r,"500 Internal Server Error","Could not confirm.");
 pending=false;ESP_LOGI(TAG,"Update confirmed");return reply(r,"200 OK","Update confirmed.");
}
esp_err_t info(httpd_req_t* r){
 if(!authorized(r))return no_key(r);
 const auto* app=esp_app_get_description();const auto* running=esp_ota_get_running_partition();
 const auto* invalid=esp_ota_get_last_invalid_partition();const auto* slot=esp_ota_get_next_update_partition(nullptr);
 const char* reason=leaf::ota_block(now());
 char sha[65]{};for(int i=0;i<32;i++)snprintf(sha+i*2,3,"%02x",app->app_elf_sha256[i]);
 const int64_t left=pending?(deadline_us-esp_timer_get_time())/1000000:0;
 char out[640];
 snprintf(out,sizeof(out),"{\"schemaVersion\":1,\"sha\":\"%s\",\"version\":\"%.32s\",\"built\":\"%.16s %.16s\",\"board\":\"%s\",\"slot\":\"%s\",\"slotSize\":%" PRIu32 ",\"signed\":%s,\"pending\":%s,\"confirmSeconds\":%d,\"lastInvalidSlot\":\"%s\",\"resetReason\":%d,\"uptimeMs\":%llu,\"blocked\":\"%s\"}",
  sha,app->version,app->date,app->time,LEAF_BOARD_REV_H?"leaf_rev_h":"leaf_rev_g",running->label,slot?slot->size:0,signed_app?"true":"false",pending?"true":"false",static_cast<int>(left),
  invalid?invalid->label:"",static_cast<int>(esp_reset_reason()),static_cast<unsigned long long>(esp_timer_get_time()/1000),reason?reason:"");
 httpd_resp_set_type(r,"application/json");return reply(r,"200 OK",out);
}
// GET /api/log?from=N returns text after position N; the next position is in X-Log-Next.
esp_err_t log_text(httpd_req_t* r){
 if(!authorized(r))return no_key(r);
 uint32_t position=0;char query[40],value[16];
 if(httpd_req_get_url_query_str(r,query,sizeof(query))==ESP_OK&&httpd_query_key_value(query,"from",value,sizeof(value))==ESP_OK)
  position=strtoul(value,nullptr,10);
 char* text=static_cast<char*>(malloc(sizeof(ring.data)));
 if(!text)return reply(r,"500 Internal Server Error","Out of memory.");
 size_t length=0;
 if(xSemaphoreTake(ring_lock,pdMS_TO_TICKS(500))==pdTRUE){length=ring.read(&position,text,sizeof(ring.data));xSemaphoreGive(ring_lock);}
 char next[16];snprintf(next,sizeof(next),"%" PRIu32,position);
 httpd_resp_set_hdr(r,"Cache-Control","no-store");httpd_resp_set_hdr(r,"X-Log-Next",next);
 httpd_resp_set_type(r,"text/plain; charset=utf-8");
 const auto sent=httpd_resp_send(r,text,length);free(text);return sent;
}
const char LOG_PAGE[]=R"HTML(<!doctype html><html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Leafy log</title><style>body{font:16px system-ui;margin:1em}input{font:inherit;padding:.5em}pre{font:13px ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Leafy log</h1><label>Control key <input id="key" type="password" autocomplete="off"></label><p id="state" role="status"></p><pre id="log"></pre><script>
const key=document.getElementById('key'),state=document.getElementById('state'),log=document.getElementById('log');let next=0;
try{key.value=sessionStorage.getItem('leafy.controlKey')||''}catch(e){}
async function poll(){
 if(!key.value){state.textContent='Enter the control key.';return}
 try{const r=await fetch('/api/log?from='+next,{cache:'no-store',headers:{'X-Leaf-Key':key.value}});
  if(!r.ok){state.textContent=await r.text();return}
  next=Number(r.headers.get('X-Log-Next'));const text=await r.text();
  if(text){const end=innerHeight+scrollY>=document.body.scrollHeight-40;log.textContent=(log.textContent+text).slice(-200000);if(end)scrollTo(0,document.body.scrollHeight)}
  state.textContent='Live';
 }catch(e){state.textContent='Not reachable, retrying...'}
}
(async()=>{for(;;){await poll();await new Promise(r=>setTimeout(r,1500))}})();
</script></html>)HTML";
esp_err_t log_page(httpd_req_t* r){httpd_resp_set_type(r,"text/html");httpd_resp_set_hdr(r,"Cache-Control","no-store");return httpd_resp_send(r,LOG_PAGE,HTTPD_RESP_USE_STRLEN);}
}
namespace leaf_ota {
bool in_use(){return receiving||pending;}
void begin(){
 if(!ring.valid())ring.reset();
 ring_lock=xSemaphoreCreateMutex();assert(ring_lock);
 console=esp_log_set_vprintf(log_copy);
 const auto* running=esp_ota_get_running_partition();
 esp_ota_img_states_t state=ESP_OTA_IMG_UNDEFINED;
 pending=esp_ota_get_state_partition(running,&state)==ESP_OK&&state==ESP_OTA_IMG_PENDING_VERIFY;
 signed_app=is_signed();
 ESP_LOGI(TAG,"=== Start: slot %s, built %s %s, reset reason %d, signed %d%s",running->label,esp_app_get_description()->date,
  esp_app_get_description()->time,static_cast<int>(esp_reset_reason()),signed_app,pending?", UNCONFIRMED update":"");
 if(pending){
  deadline_us=esp_timer_get_time()+LEAF_OTA_CONFIRM_SECONDS*1000000LL;
  esp_timer_create_args_t args{};args.callback=confirm_timeout;args.name="ota_confirm";esp_timer_handle_t timer;
  ESP_ERROR_CHECK(esp_timer_create(&args,&timer));ESP_ERROR_CHECK(esp_timer_start_once(timer,LEAF_OTA_CONFIRM_SECONDS*1000000ULL));
 }
#ifdef LEAF_OTA_TEST_CRASH // Bench test of the rollback only.
 ESP_LOGE(TAG,"Test build: crashing on purpose");abort();
#endif
}
void attach(httpd_handle_t server,bool(*auth)(httpd_req_t*),leaf::OtaConditions(*state)(),void(*standby)()){
 authorized=auth;conditions=state;quiet=standby;
 const httpd_uri_t routes[ROUTES]={{"/api/ota",HTTP_GET,info,nullptr},{"/api/ota",HTTP_POST,upload,nullptr},
  {"/api/ota/confirm",HTTP_POST,confirm,nullptr},{"/api/log",HTTP_GET,log_text,nullptr},{"/log",HTTP_GET,log_page,nullptr}};
 for(const auto& route:routes)ESP_ERROR_CHECK(httpd_register_uri_handler(server,&route));
}
}

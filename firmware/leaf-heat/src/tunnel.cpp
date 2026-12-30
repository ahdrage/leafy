#include "tunnel_service.hpp"
#include <atomic>
#include <cstdio>
#include <cstring>
#include <ctime>
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "esp_event.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_wireguard.h"
#include "nvs.h"
#include "lwip/netif.h"
#include "lwip/opt.h"
#if !LWIP_ESP_NETIF_DATA
#error "Delete the old sdkconfig.leaf_rev_* files: the tunnel needs CONFIG_LWIP_PPP_SUPPORT=y"
#endif
namespace {
using leaf::Tunnel;
const char* TAG="tunnel";
constexpr EventBits_t GOT_IP=1,LOST=2,RELOAD=4;
constexpr time_t CLOCK_IS_SET=1767225600; // 1 January 2026: earlier means the clock was never set
constexpr int64_t GIVE_UP_US=180*1000000LL;
EventGroupHandle_t events;
std::atomic<const char*> state{"off"};
std::atomic<uint32_t> address{0},handshake{0}; // both 0 when the tunnel is down
Tunnel config;              // only the tunnel task gets here
wireguard_config_t settings=ESP_WIREGUARD_CONFIG_DEFAULT();
wireguard_ctx_t context=ESP_WIREGUARD_CONTEXT_DEFAULT();
bool prepared=false,clock_started=false;

// The heater matters more than the tunnel. If the board has crashed three times in a row with the
// tunnel on, the tunnel stays off until the power is cycled or new settings arrive.
constexpr uint32_t MARK=0x4c454100;constexpr unsigned CRASHES=3;
constexpr int64_t STABLE_US=120*1000000LL;
RTC_NOINIT_ATTR uint32_t attempts; // survives a crash, not a power cycle
unsigned crashes(){return (attempts&~0xffu)==MARK?attempts&0xff:0;}
void set_crashes(unsigned n){attempts=MARK|n;}

// The library calls lwIP directly, so everything it does must run in lwIP's own task.
esp_err_t do_connect(void*){
 if(!prepared){
  const auto err=esp_wireguard_init(&settings,&context); // once: it also sets up the random generator
  if(err!=ESP_OK)return err;
  prepared=true;
 }
 auto err=esp_wireguard_connect(&context);
 for(unsigned i=0;err==ESP_OK&&i<config.allowed_count;i++)
  err=esp_wireguard_add_allowed_ip(&context,config.allowed[i].ip,config.allowed[i].mask);
 return err;
}
esp_err_t do_disconnect(void*){return context.netif?esp_wireguard_disconnect(&context):ESP_OK;}
struct Check{bool up;time_t handshake;unsigned stack;};
esp_err_t do_check(void* arg){
 auto* out=static_cast<Check*>(arg);
 out->up=esp_wireguard_peer_is_up(&context)==ESP_OK;
 if(esp_wireguard_latest_handshake(&context,&out->handshake)!=ESP_OK)out->handshake=0;
 out->stack=uxTaskGetStackHighWaterMark(nullptr);
 return ESP_OK;
}
void down(){address=0;handshake=0;esp_netif_tcpip_exec(do_disconnect,nullptr);}
void load(){
 down();
 const auto err=leaf_tunnel::read_stored(config);
 if(err!=ESP_OK)ESP_LOGE(TAG,"Stored tunnel is unusable: %s",esp_err_to_name(err));
 settings.private_key=config.private_key;settings.public_key=config.public_key;
 settings.preshared_key=config.preshared_key[0]?config.preshared_key:nullptr;
 settings.address=config.address.ip;settings.netmask=config.address.mask;
 settings.endpoint=config.endpoint;settings.port=config.port;settings.persistent_keepalive=config.keepalive;
}
// The server refuses a handshake that is older than the previous one, so after a restart the clock
// must be right before the first one.
bool clock_ready(){
 if(!clock_started){
  esp_sntp_config_t cfg=ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
  const auto err=esp_netif_sntp_init(&cfg);
  if(err!=ESP_OK){ESP_LOGE(TAG,"No clock: %s",esp_err_to_name(err));return false;}
  clock_started=true;
 }
 return time(nullptr)>CLOCK_IS_SET;
}
void task(void*){
 const auto why=esp_reset_reason();
 if(why!=ESP_RST_PANIC&&why!=ESP_RST_INT_WDT&&why!=ESP_RST_TASK_WDT&&why!=ESP_RST_WDT)set_crashes(0);
 bool online=false,built=false,was_up=false;int64_t down_since=0;
 load();
 int64_t started=0;
 for(;;){
  if(started&&esp_timer_get_time()-started>STABLE_US){started=0;set_crashes(0);}
  TickType_t wait=portMAX_DELAY;
  if(!config.configured())state="off";
  else if(crashes()>=CRASHES)state="off after repeated crashes; store the settings again to retry";
  else if(!online)state="waiting for Wi-Fi";
  else if(!clock_ready()){state="waiting for the time from pool.ntp.org";wait=pdMS_TO_TICKS(2000);}
  else if(!built){
   if(!started){started=esp_timer_get_time();set_crashes(crashes()+1);} // taken back when it has run for a while
   const auto err=esp_netif_tcpip_exec(do_connect,nullptr);
   if(err==ESP_OK){built=true;was_up=false;down_since=esp_timer_get_time();state="no answer from the server yet";wait=pdMS_TO_TICKS(1000);}
   else if(err==ESP_ERR_RETRY){state="looking up the server's address";wait=pdMS_TO_TICKS(2000);}
   else{ESP_LOGE(TAG,"Could not start: %s",esp_err_to_name(err));state="could not start, see the log";down();wait=pdMS_TO_TICKS(60000);}
  }else{
   Check now{};esp_netif_tcpip_exec(do_check,&now);
   if(now.up){
    if(!was_up)ESP_LOGI(TAG,"Up. Open http://%s through the tunnel. Spare stack in lwIP: %u",config.address.ip,now.stack);
    address=esp_ip4addr_aton(config.address.ip);handshake=static_cast<uint32_t>(now.handshake);
    state="connected";down_since=0;
   }else{
    if(was_up)ESP_LOGW(TAG,"Down: no answer from the server");
    address=0;state="no answer from the server";
    if(!down_since)down_since=esp_timer_get_time();
    // Start again now and then: the server's name may point to a new address.
    if(esp_timer_get_time()-down_since>GIVE_UP_US){down();built=false;}
   }
   was_up=now.up;wait=pdMS_TO_TICKS(now.up?10000:1000);
  }
  const auto bits=xEventGroupWaitBits(events,GOT_IP|LOST|RELOAD,pdTRUE,pdFALSE,wait);
  // Wi-Fi may already be back, on another network, when this runs; the tunnel is built again either way.
  if(bits&(GOT_IP|LOST)){down();built=false;esp_netif_ip_info_t ip{};
   auto* station=esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
   online=station&&esp_netif_is_netif_up(station)&&esp_netif_get_ip_info(station,&ip)==ESP_OK&&ip.ip.addr;}
  if(bits&RELOAD){load();built=false;started=0;set_crashes(0);}
 }
}
void on_event(void*,esp_event_base_t base,int32_t,void*){xEventGroupSetBits(events,base==IP_EVENT?GOT_IP:LOST);}
}
namespace leaf_tunnel {
const char* parse(const cJSON* from,Tunnel& out){
 out=Tunnel{};
 if(!from||cJSON_IsNull(from))return nullptr;
 if(!cJSON_IsObject(from))return "wireguard must be an object";
 const auto text=[from](const char* name){return cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(from,name));};
 const char* problem=out.set_keys(text("private_key"),text("public_key"),text("preshared_key"));
 if(!problem)problem=out.set_address(text("address"));
 if(!problem)problem=out.set_endpoint(text("endpoint"));
 const cJSON* keepalive=cJSON_GetObjectItemCaseSensitive(from,"persistent_keepalive");
 if(!problem)problem=out.set_keepalive(keepalive?cJSON_GetNumberValue(keepalive):25);
 const cJSON* allowed=cJSON_GetObjectItemCaseSensitive(from,"allowed_ips");const cJSON* item=nullptr;
 if(!problem&&(!cJSON_IsArray(allowed)||!cJSON_GetArraySize(allowed)))problem="allowed_ips must be a list with at least one range";
 if(!problem)cJSON_ArrayForEach(item,allowed)if((problem=out.add_allowed(cJSON_GetStringValue(item))))break;
 return problem;
}
esp_err_t read_stored(Tunnel& out){
 out=Tunnel{};nvs_handle_t h;
 auto err=nvs_open("leaf_wifi",NVS_READONLY,&h);
 if(err==ESP_ERR_NVS_NOT_FOUND)return ESP_OK;
 if(err!=ESP_OK)return err;
 size_t size=sizeof(out);err=nvs_get_blob(h,"tunnel",&out,&size);nvs_close(h);
 if(err==ESP_ERR_NVS_NOT_FOUND){out=Tunnel{};return ESP_OK;}
 if(err==ESP_OK&&(size!=sizeof(out)||!out.valid()))err=ESP_ERR_INVALID_STATE;
 if(err!=ESP_OK)out=Tunnel{};
 return err;
}
esp_err_t store(const Tunnel& in){
 nvs_handle_t h;auto err=nvs_open("leaf_wifi",NVS_READWRITE,&h);
 if(err!=ESP_OK)return err;
 err=nvs_set_blob(h,"tunnel",&in,sizeof(in));
 if(err==ESP_OK)err=nvs_commit(h);
 nvs_close(h);
 if(err==ESP_OK)xEventGroupSetBits(events,RELOAD);
 return err;
}
bool connected(){return address!=0;}
bool interface_name(char* out,size_t size){
 struct Request{char* out;size_t size;} request{out,size};
 return esp_netif_tcpip_exec([](void* arg)->esp_err_t{
  auto* r=static_cast<Request*>(arg);
  if(!context.netif)return ESP_FAIL;
  snprintf(r->out,r->size,"%c%c%u",context.netif->name[0],context.netif->name[1],static_cast<unsigned>(context.netif->num));
  return ESP_OK;
 },&request)==ESP_OK;
}
void describe(char* out,size_t size){
 const uint32_t ip=address,last=handshake;
 if(!ip){snprintf(out,size,"%s",state.load());return;}
 const esp_ip4_addr_t shown{ip};
 snprintf(out,size,"connected, address " IPSTR ", last handshake %lld s ago",IP2STR(&shown),static_cast<long long>(time(nullptr)-last));
}
void start(){
 events=xEventGroupCreate();assert(events);
 ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,on_event,nullptr));
 ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,WIFI_EVENT_STA_DISCONNECTED,on_event,nullptr));
 xTaskCreate(task,"leaf_tunnel",4096,nullptr,3,nullptr);
}
}

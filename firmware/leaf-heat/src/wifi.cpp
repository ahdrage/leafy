#include "wifi_service.hpp"
#include "can_log_service.hpp"
#include "control.hpp"
#include "tunnel_service.hpp"
#include "wifi_list.hpp"
#if __has_include("settings.hpp")
#include "settings.hpp"
#else
#include "settings.example.hpp"
#endif
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "cJSON.h"
#include "esp_check.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "mdns.h"
#include "nvs.h"
#include "sdkconfig.h"
#if CONFIG_USJ_ENABLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#endif
#ifndef LEAF_MDNS_NAME
#define LEAF_MDNS_NAME "leafy"
#endif
// How often to look for a preferred network while connected to another one.
#ifndef LEAF_WIFI_LOOK_SECONDS
#define LEAF_WIFI_LOOK_SECONDS 300
#endif
static_assert(sizeof(LEAF_WIFI_SSID)<=33,"SSID too long");
static_assert(sizeof(LEAF_WIFI_PASSWORD)<=65,"Wi-Fi password too long");
namespace {
using leaf::WifiList;using leaf::WifiPicker;
const char* TAG="networks";
constexpr EventBits_t STARTED=1,GOT_IP=2,LOST=4,RELOAD=8;
EventGroupHandle_t events;
SemaphoreHandle_t lock; // guards list and current
WifiList list;          // stored networks, then the one in settings.hpp
int current=-1;         // index in list while connected
std::atomic<bool>* online;
bool(*may_move)();
esp_netif_t* station;
uint64_t now_ms(){return esp_timer_get_time()/1000;}

esp_err_t read_stored(WifiList& out){
 out=WifiList{};nvs_handle_t h;
 auto err=nvs_open("leaf_wifi",NVS_READONLY,&h);
 if(err==ESP_ERR_NVS_NOT_FOUND)return ESP_OK; // never written
 if(err!=ESP_OK)return err;
 size_t size=sizeof(out);err=nvs_get_blob(h,"list",&out,&size);nvs_close(h);
 if(err==ESP_ERR_NVS_NOT_FOUND){out=WifiList{};return ESP_OK;}
 if(err==ESP_OK&&(size!=sizeof(out)||!out.valid()))err=ESP_ERR_INVALID_STATE;
 if(err!=ESP_OK)out=WifiList{};
 return err;
}
#if CONFIG_USJ_ENABLE_USB_SERIAL_JTAG
esp_err_t store(const WifiList& in){
 nvs_handle_t h;auto err=nvs_open("leaf_wifi",NVS_READWRITE,&h);
 if(err!=ESP_OK)return err;
 err=nvs_set_blob(h,"list",&in,sizeof(in));
 if(err==ESP_OK)err=nvs_commit(h);
 nvs_close(h);return err;
}
#endif
void load(){
 static WifiList fresh; // only the Wi-Fi task gets here
 const auto err=read_stored(fresh);
 if(err!=ESP_OK)ESP_LOGE(TAG,"Stored list is unusable: %s",esp_err_to_name(err));
 // The network built into the firmware is always the last way in.
 fresh.add_built_in(LEAF_WIFI_SSID,LEAF_WIFI_PASSWORD);
 xSemaphoreTake(lock,portMAX_DELAY);
 // Stay connected if the network in use is still known with the same password.
 int kept=-1;
 if(current>=0){
  for(int i=0;i<fresh.count&&kept<0;i++)
   if(!strcmp(fresh.items[i].ssid,list.items[current].ssid)&&!strcmp(fresh.items[i].password,list.items[current].password))kept=i;
 }
 list=fresh;current=kept;
 xSemaphoreGive(lock);
 ESP_LOGI(TAG,"%u known networks",list.count);
}
void set_current(int index){xSemaphoreTake(lock,portMAX_DELAY);current=index;xSemaphoreGive(lock);}

// Fills in the strongest signal of each known network. False if the scan did not run.
bool look(int8_t* rssi){
 std::fill(rssi,rssi+WifiList::CAPACITY,WifiPicker::NOT_SEEN);
 wifi_scan_config_t scan{};
 const auto err=esp_wifi_scan_start(&scan,true);
 if(err!=ESP_OK){ESP_LOGW(TAG,"Scan failed: %s",esp_err_to_name(err));return false;}
 wifi_ap_record_t ap;
 while(esp_wifi_scan_get_ap_record(&ap)==ESP_OK){
  if(ap.authmode==WIFI_AUTH_OPEN||ap.authmode==WIFI_AUTH_WEP)continue;
  for(int i=0;i<list.count;i++)
   if(!strcmp(list.items[i].ssid,reinterpret_cast<const char*>(ap.ssid)))rssi[i]=std::max(rssi[i],ap.rssi);
 }
 esp_wifi_clear_ap_list();
 return true;
}
void leave(){
 xEventGroupClearBits(events,LOST);
 if(esp_wifi_disconnect()==ESP_OK)xEventGroupWaitBits(events,LOST,pdFALSE,pdFALSE,pdMS_TO_TICKS(3000));
 *online=false;set_current(-1);
}
bool join(int index){
 const auto& network=list.items[index];
 wifi_config_t cfg{};
 // Both fields may be filled completely, without a terminating zero.
 memcpy(cfg.sta.ssid,network.ssid,strnlen(network.ssid,sizeof(cfg.sta.ssid)));
 memcpy(cfg.sta.password,network.password,strnlen(network.password,sizeof(cfg.sta.password)));
 cfg.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
 cfg.sta.sae_pwe_h2e=WPA3_SAE_PWE_BOTH;
 cfg.sta.scan_method=WIFI_ALL_CHANNEL_SCAN;cfg.sta.sort_method=WIFI_CONNECT_AP_BY_SIGNAL;
 ESP_LOGI(TAG,"Joining %d: %s",index+1,network.ssid);
 xEventGroupClearBits(events,GOT_IP|LOST);
 auto err=esp_wifi_set_config(WIFI_IF_STA,&cfg);
 if(err==ESP_OK)err=esp_wifi_connect();
 if(err!=ESP_OK){ESP_LOGW(TAG,"Could not start joining: %s",esp_err_to_name(err));return false;}
 const auto bits=xEventGroupWaitBits(events,GOT_IP|LOST,pdFALSE,pdFALSE,pdMS_TO_TICKS(25000));
 if((bits&GOT_IP)&&!(bits&LOST)){set_current(index);return true;}
 if(!(bits&LOST)){ESP_LOGW(TAG,"No address from %s",network.ssid);leave();}
 return false;
}
void task(void*){
 WifiPicker picker;leaf::Retry retry;
 int8_t rssi[WifiList::CAPACITY];
 uint64_t joined_at=0;
 bool radio=false;
 int next=-1; // set when moving to a preferred network
 load();
 for(;;){
  if(!list.count){
   ESP_LOGW(TAG,"No Wi-Fi network known. Add one with leafy.py network, or in settings.hpp");
   if(radio){esp_wifi_stop();radio=false;} // no use for it, and the 4G board may run without Wi-Fi
   xEventGroupWaitBits(events,RELOAD,pdFALSE,pdFALSE,portMAX_DELAY);
  }else if(!radio){
   xEventGroupClearBits(events,STARTED);
   ESP_ERROR_CHECK(esp_wifi_start());
   xEventGroupWaitBits(events,STARTED,pdFALSE,pdFALSE,portMAX_DELAY);radio=true;
  }else if(current<0){
   int target=next;next=-1;
   if(target<0){look(rssi);target=picker.pick(list,rssi,now_ms());}
   if(join(target)){picker.worked(target);retry.connected();joined_at=now_ms();continue;}
   picker.failed(target,now_ms());
   const auto delay=retry.next_ms();
   ESP_LOGW(TAG,"Could not join %s, next try in %lu s",list.items[target].ssid,static_cast<unsigned long>(delay/1000));
   xEventGroupWaitBits(events,RELOAD,pdFALSE,pdFALSE,pdMS_TO_TICKS(delay));
  }else{
   const auto bits=xEventGroupWaitBits(events,LOST|RELOAD,pdFALSE,pdFALSE,pdMS_TO_TICKS(LEAF_WIFI_LOOK_SECONDS*1000));
   if(bits&LOST){
    ESP_LOGW(TAG,"Lost %s",list.items[current].ssid);
    if(now_ms()-joined_at<30000)picker.failed(current,now_ms()); // let in and thrown out again
    *online=false;set_current(-1);
   }else if(!(bits&RELOAD)&&current>0&&may_move()&&look(rssi)){
    const int better=picker.better(list,rssi,current,now_ms());
    if(better>=0&&may_move()){ESP_LOGI(TAG,"%s is in range and preferred",list.items[better].ssid);leave();next=better;}
   }
  }
  if(xEventGroupClearBits(events,RELOAD)&RELOAD){
   const bool was_connected=current>=0;
   load();picker.reset();retry.connected();next=-1;
   if(was_connected&&current<0)leave();
  }
 }
}
void on_event(void*,esp_event_base_t base,int32_t id,void* data){
 if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_START)xEventGroupSetBits(events,STARTED);
 else if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_DISCONNECTED){
  *online=false;
  ESP_LOGI(TAG,"Disconnected, reason %d",static_cast<wifi_event_sta_disconnected_t*>(data)->reason);
  xEventGroupSetBits(events,LOST);
 }else if(base==IP_EVENT&&id==IP_EVENT_STA_GOT_IP){
  *online=true;xEventGroupSetBits(events,GOT_IP);
  const auto* e=static_cast<ip_event_got_ip_t*>(data);
  ESP_LOGI(TAG,"Open http://" LEAF_MDNS_NAME ".local or http://" IPSTR,IP2STR(&e->ip_info.ip));
 }
}
#if CONFIG_USJ_ENABLE_USB_SERIAL_JTAG
// One line in, one line out. Whoever has the USB port can already read and replace the whole flash,
// so there is no key here; passwords and private keys are still never sent back.
//   LEAFY network list
//   LEAFY network set {"wifi":[{"ssid":"...","password":"..."}],"wireguard":{...},"can_log":"..."}      see network.example.json
void answer(const char* problem){
 cJSON* root=cJSON_CreateObject();
 cJSON_AddBoolToObject(root,"ok",!problem);
 if(problem)cJSON_AddStringToObject(root,"error",problem);
 static WifiList stored; // only the USB task gets here
 static leaf::Tunnel tunnel;
 const bool readable=(read_stored(stored)==ESP_OK)&(leaf_tunnel::read_stored(tunnel)==ESP_OK);
 cJSON_AddBoolToObject(root,"readable",readable);
 if(tunnel.configured()){
  char tunnel_state[96];leaf_tunnel::describe(tunnel_state,sizeof(tunnel_state));
  cJSON* wireguard=cJSON_AddObjectToObject(root,"wireguard");
  cJSON_AddStringToObject(wireguard,"address",tunnel.address.ip);
  cJSON_AddStringToObject(wireguard,"endpoint",tunnel.endpoint);
  cJSON_AddStringToObject(wireguard,"state",tunnel_state);
 }
 cJSON* names=cJSON_AddArrayToObject(root,"networks");
 for(unsigned i=0;i<stored.count;i++)cJSON_AddItemToArray(names,cJSON_CreateString(stored.items[i].ssid));
 cJSON_AddStringToObject(root,"builtIn",LEAF_WIFI_SSID);
 char log[96];leaf_can_log::describe(log,sizeof(log));cJSON_AddStringToObject(root,"canLog",log);
 char name[33]="",address[16]="";
 xSemaphoreTake(lock,portMAX_DELAY);
 if(current>=0)strcpy(name,list.items[current].ssid);
 xSemaphoreGive(lock);
 esp_netif_ip_info_t ip{};
 if(name[0]&&esp_netif_get_ip_info(station,&ip)==ESP_OK)esp_ip4addr_ntoa(&ip.ip,address,sizeof(address));
 cJSON_AddStringToObject(root,"connected",name);cJSON_AddStringToObject(root,"address",address);
 char* text=cJSON_PrintUnformatted(root);cJSON_Delete(root);
 if(!text)return;
 const char* parts[]={"\nLEAFY ",text,"\n"};
 for(const char* part:parts)usb_serial_jtag_write_bytes(part,strlen(part),pdMS_TO_TICKS(500));
 cJSON_free(text);
}
const char* set_from(const char* text){
 cJSON* root=cJSON_Parse(text);
 const cJSON* networks=cJSON_GetObjectItemCaseSensitive(root,"wifi");
 static WifiList fresh;fresh=WifiList{};
 const char* problem=cJSON_IsArray(networks)?nullptr:"not a valid list";
 const cJSON* item=nullptr;
 if(!problem)cJSON_ArrayForEach(item,networks){
  problem=fresh.add(cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(item,"ssid")),
                    cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(item,"password")));
  if(problem)break;
 }
 static leaf::Tunnel tunnel,before;
 if(!problem)problem=leaf_tunnel::parse(cJSON_GetObjectItemCaseSensitive(root,"wireguard"),tunnel);
 const cJSON* log_item=cJSON_GetObjectItemCaseSensitive(root,"can_log");
 const char* log_server=!log_item||cJSON_IsNull(log_item)?"":cJSON_GetStringValue(log_item);
 if(!problem)problem=leaf_can_log::check(log_server);
 if(!problem&&log_server[0]&&!tunnel.configured())problem="can_log needs wireguard: the frames only go through the tunnel";
 char log_to[24]="";if(!problem)strcpy(log_to,log_server);
 cJSON_Delete(root);
 if(problem)return problem; // nothing is stored unless all of it is usable
 if(store(fresh)!=ESP_OK)return "could not write to flash";
 // An unchanged tunnel that works stays up.
 if((!leaf_tunnel::connected()||leaf_tunnel::read_stored(before)!=ESP_OK||memcmp(&before,&tunnel,sizeof(tunnel)))&&leaf_tunnel::store(tunnel)!=ESP_OK)
  return "could not write the tunnel to flash";
 if(leaf_can_log::store(log_to)!=ESP_OK)return "could not write can_log to flash";
 xEventGroupSetBits(events,RELOAD);
 return nullptr;
}
void usb_task(void*){
 usb_serial_jtag_driver_config_t cfg=USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
 cfg.rx_buffer_size=1024;cfg.tx_buffer_size=1024;
 if(usb_serial_jtag_driver_install(&cfg)!=ESP_OK){ESP_LOGE(TAG,"USB commands unavailable");vTaskDelete(nullptr);return;}
 static char line[3072];size_t used=0;bool too_long=false;
 for(;;){
  char c;
  if(usb_serial_jtag_read_bytes(&c,1,portMAX_DELAY)!=1)continue;
  if(c!='\n'){if(used<sizeof(line)-1)line[used++]=c;else too_long=true;continue;}
  if(used&&line[used-1]=='\r')--used;
  line[used]=0;
  constexpr char SET[]="LEAFY network set ";
  if(too_long)answer("line too long");
  else if(!strncmp(line,SET,sizeof(SET)-1))answer(set_from(line+sizeof(SET)-1));
  else if(!strcmp(line,"LEAFY network list"))answer(nullptr);
  memset(line,0,sizeof(line));used=0;too_long=false;
 }
}
#endif
void announce(){
 auto err=mdns_init();
 if(err==ESP_OK)err=mdns_hostname_set(LEAF_MDNS_NAME);
 if(err==ESP_OK)err=mdns_instance_name_set("Leafy");
 if(err==ESP_OK)err=mdns_service_add(nullptr,"_http","_tcp",80,nullptr,0);
 if(err!=ESP_OK)ESP_LOGE(TAG,"No " LEAF_MDNS_NAME ".local: %s",esp_err_to_name(err)); // the address still works
}
}
namespace leaf_wifi {
void describe(char* out,size_t size){
 char name[33]="";int place=0,known=0;
 xSemaphoreTake(lock,portMAX_DELAY);
 if(current>=0){strcpy(name,list.items[current].ssid);place=current+1;}
 known=list.count;
 xSemaphoreGive(lock);
 if(!place){snprintf(out,size,"not connected, %d known",known);return;}
 int rssi=0;esp_netif_ip_info_t ip{};
 esp_wifi_sta_get_rssi(&rssi);esp_netif_get_ip_info(station,&ip);
 snprintf(out,size,"%s (no. %d of %d), signal %d dBm (%s), address " IPSTR,name,place,known,rssi,
  rssi>=-67?"good":rssi>=-75?"fair":"weak",IP2STR(&ip.ip));
}
void start(std::atomic<bool>& online_flag,bool(*allowed)()){
 online=&online_flag;may_move=allowed;
 events=xEventGroupCreate();lock=xSemaphoreCreateMutex();assert(events&&lock);
 station=esp_netif_create_default_wifi_sta();
 ESP_ERROR_CHECK(esp_netif_set_hostname(station,"leaf-heat")); // the name many routers show and resolve
 ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,on_event,nullptr));
 ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,on_event,nullptr));
 wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();ESP_ERROR_CHECK(esp_wifi_init(&init));
 ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
 ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_MIN_MODEM));
 announce();
 leaf_tunnel::start();leaf_can_log::start();
 xTaskCreate(task,"leaf_wifi",4096,nullptr,4,nullptr);
#if CONFIG_USJ_ENABLE_USB_SERIAL_JTAG
 xTaskCreate(usb_task,"leaf_usb",4608,nullptr,3,nullptr);
#endif
}
}

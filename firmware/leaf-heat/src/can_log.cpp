#include "can_log_service.hpp"
#include "can_log.hpp"
#include "tunnel_config.hpp"
#include "tunnel_service.hpp"
#include <atomic>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <new>
#include <sys/time.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "lwip/sockets.h"
#include "nvs.h"
namespace {
using leaf::CanPacket;
const char* TAG="canlog";
constexpr int PACKETS=24; // about 1600 frames: a second of full traffic while the radio is slow
constexpr size_t TEXT=24;
QueueHandle_t empty,full;
SemaphoreHandle_t lock;   // guards server
char server[TEXT]="";     // "" when there is no log
std::atomic<bool> on{false};
std::atomic<uint32_t> sent{0},lost{0};
CanPacket* filling=nullptr; // only the CAN task gets here

bool allocate(){
 static bool done=false;
 if(done)return true;
 for(int i=0;i<PACKETS;i++){
  auto* p=new(std::nothrow) CanPacket;
  if(!p){if(!i)return false;break;}
  xQueueSend(empty,&p,0);
 }
 return done=true;
}
void read_stored(char(&out)[TEXT]){
 out[0]=0;nvs_handle_t h;size_t size=sizeof(out);
 if(nvs_open("leaf_wifi",NVS_READONLY,&h)!=ESP_OK)return;
 if(nvs_get_str(h,"canlog",out,&size)!=ESP_OK||leaf_can_log::check(out))out[0]=0;
 nvs_close(h);
}
void use(const char* text){
 xSemaphoreTake(lock,portMAX_DELAY);strlcpy(server,text,sizeof(server));xSemaphoreGive(lock);
 const bool wanted=text[0]&&allocate();
 if(text[0]&&!wanted)ESP_LOGE(TAG,"Not enough memory");
 on=wanted;
}
// Bound to the tunnel itself, so that nothing leaves over plain Wi-Fi when the tunnel is down.
int open_socket(){
 ifreq tunnel{};
 if(!leaf_tunnel::interface_name(tunnel.ifr_name,sizeof(tunnel.ifr_name)))return -1;
 const int s=socket(AF_INET,SOCK_DGRAM,0);
 if(s>=0&&setsockopt(s,SOL_SOCKET,SO_BINDTODEVICE,&tunnel,sizeof(tunnel))<0){close(s);return -1;}
 return s;
}
int64_t unix_at_start(){
 timeval now{};gettimeofday(&now,nullptr);
 return now.tv_sec>1767225600?now.tv_sec*1000000LL+now.tv_usec-esp_timer_get_time():0;
}
void task(void*){
 const uint32_t boot=esp_random();uint32_t number=0;int s=-1;
 for(;;){
  CanPacket* p;xQueueReceive(full,&p,portMAX_DELAY);
  while(on&&!leaf_tunnel::connected()){if(s>=0){close(s);s=-1;}vTaskDelay(pdMS_TO_TICKS(200));}
  char text[TEXT];xSemaphoreTake(lock,portMAX_DELAY);strcpy(text,server);xSemaphoreGive(lock);
  leaf::Tunnel to;bool ok=false;
  if(on&&!to.set_endpoint(text)){
   sockaddr_in address{};address.sin_family=AF_INET;address.sin_port=htons(to.port);address.sin_addr.s_addr=inet_addr(to.endpoint);
   p->finish(boot,number,lost,unix_at_start());
   for(int attempt=0;attempt<20&&!ok&&on;attempt++){
    if(s<0)s=open_socket();
    ok=s>=0&&sendto(s,p->bytes(),p->size(),0,reinterpret_cast<sockaddr*>(&address),sizeof(address))==static_cast<int>(p->size());
    if(!ok){
     if(errno!=ENOMEM&&s>=0){close(s);s=-1;} // out of buffers passes by itself
     vTaskDelay(pdMS_TO_TICKS(20));
    }
   }
  }
  if(ok){++number;sent+=p->frames();}else lost+=p->frames();
  p->clear();xQueueSend(empty,&p,0);
 }
}
}
namespace leaf_can_log {
const char* check(const char* text){
 if(!text)return "can_log must be text like 10.0.0.1:5577";
 if(!text[0])return nullptr;
 leaf::Tunnel to;leaf::Tunnel::Range ip;
 return strlen(text)<TEXT&&!to.set_endpoint(text)&&leaf::Tunnel::range(to.endpoint,ip)?nullptr:"can_log must look like 10.0.0.1:5577";
}
esp_err_t store(const char* text){
 nvs_handle_t h;auto err=nvs_open("leaf_wifi",NVS_READWRITE,&h);
 if(err!=ESP_OK)return err;
 err=nvs_set_str(h,"canlog",text);
 if(err==ESP_OK)err=nvs_commit(h);
 nvs_close(h);
 if(err==ESP_OK)use(text);
 return err;
}
void record(unsigned bus,uint32_t id,bool extended,bool remote,unsigned length,const uint8_t* data){
 if(!on)return;
 const auto now=static_cast<uint64_t>(esp_timer_get_time());
 for(int attempt=0;attempt<2;attempt++){
  if(!filling&&xQueueReceive(empty,&filling,0)!=pdTRUE){filling=nullptr;break;}
  if(filling->add(bus,now,id,extended,remote,length,data))return;
  xQueueSend(full,&filling,0);filling=nullptr;
 }
 ++lost;
}
void tick(){
 if(filling&&filling->due(esp_timer_get_time())){xQueueSend(full,&filling,0);filling=nullptr;}
}
void describe(char* out,size_t size){
 char text[TEXT];xSemaphoreTake(lock,portMAX_DELAY);strcpy(text,server);xSemaphoreGive(lock);
 if(!text[0])snprintf(out,size,"off");
 else snprintf(out,size,"%s %s, %lu frames sent, %lu lost",leaf_tunnel::connected()?"to":"waiting for the tunnel to",text,
  static_cast<unsigned long>(sent.load()),static_cast<unsigned long>(lost.load()));
}
void start(){
 empty=xQueueCreate(PACKETS,sizeof(CanPacket*));full=xQueueCreate(PACKETS,sizeof(CanPacket*));lock=xSemaphoreCreateMutex();
 assert(empty&&full&&lock);
 char text[TEXT];read_stored(text);use(text);
 xTaskCreate(task,"leaf_canlog",4096,nullptr,4,nullptr);
}
}

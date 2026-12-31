#include "control.hpp"
#include "supply.hpp"
#include "telemetry.hpp"
#if __has_include("settings.hpp")
#include "settings.hpp"
#else
#include "settings.example.hpp"
#endif
#include <atomic>
#include <cstdio>
#include <cstring>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "driver/gpio.h"
#include "driver/twai.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_http_client.h"
#include "esp_crt_bundle.h"
#include "cJSON.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_pm.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "nvs.h"
#include "nvs_flash.h"
// Rev H (4G board): set by the leaf_rev_h build. Everything else builds the Rev G Wi-Fi board as before.
#ifndef LEAF_BOARD_REV_H
#define LEAF_BOARD_REV_H 0
#endif
#if LEAF_BOARD_REV_H
#include "modem.hpp"
#include "driver/uart.h"
#include "esp_netif_ppp.h"
#include "lwip/sockets.h"
#endif
#ifndef LEAF_CAN_LISTEN_ONLY
#define LEAF_CAN_LISTEN_ONLY false
#endif
static_assert(!(LEAF_CAN_LISTEN_ONLY && LEAF_CAN_WRITE_ENABLED),
              "Receive-only diagnostics must not enable CAN writes");

#ifndef LEAF_TELEMETRY_ENABLED
#define LEAF_TELEMETRY_ENABLED true
#endif
// Optional HTTPS server the board connects OUT to (server/ in relay mode). Empty = local web page only.
#ifndef LEAF_RELAY_URL
#define LEAF_RELAY_URL ""
#endif

// Says that the board is on a bench supply. Allowed only with CAN writes locked; nothing is ever
// concluded about the supply from a low 12 V reading.
#ifndef LEAF_BENCH_MODE
#define LEAF_BENCH_MODE false
#endif
static_assert(!(LEAF_BENCH_MODE && LEAF_CAN_WRITE_ENABLED),
              "Bench mode must not enable CAN writes");
// A 12 V reading below this is not a car battery (nothing connected, or a failed input).
#ifndef LEAF_VPWR_VALID_MIN
#define LEAF_VPWR_VALID_MIN 9.0f
#endif
// Rev H: the supervisor cuts the regulator about 1.3 s after VPWR falls below 11.67 V. Three readings
// in a row below this level (0.3 s) start the shutdown at once instead of after ten seconds. 0 = off.
// Rev G has no such cutoff and keeps its behaviour.
#ifndef LEAF_SHUTDOWN_VPWR
#define LEAF_SHUTDOWN_VPWR (LEAF_BOARD_REV_H?11.95f:0.0f)
#endif
static_assert(LEAF_SHUTDOWN_VPWR<=LEAF_MIN_HEAT_VPWR,
              "LEAF_SHUTDOWN_VPWR lies above LEAF_MIN_HEAT_VPWR: raise the On limit or set a lower LEAF_SHUTDOWN_VPWR in settings.hpp");
// Rev H: data APN of the SIM ("" = the modem's default bearer), optional PAP user and password, and
// whether the modem may run on USB power (a plain USB port gives 500 mA; the modem can draw more).
#ifndef LEAF_LTE_APN
#define LEAF_LTE_APN ""
#endif
#ifndef LEAF_LTE_USER
#define LEAF_LTE_USER ""
#endif
#ifndef LEAF_LTE_PASSWORD
#define LEAF_LTE_PASSWORD ""
#endif
#ifndef LEAF_LTE_ON_USB
#define LEAF_LTE_ON_USB false
#endif

static const char* TAG="leaf";
static constexpr gpio_num_t STB=GPIO_NUM_1, TX=GPIO_NUM_4, RX=GPIO_NUM_5;
static uint64_t now_ms(){return esp_timer_get_time()/1000;}
struct Request{bool on;uint64_t expires_ms;};
static QueueHandle_t requests;
static std::atomic<bool> busy{false},heat_requested{false},battery_ok{false};
static std::atomic<int> vpwr_mv{0},last_error{0},auto_off_seconds{-1};
// battery_valid: the 12 V conversion worked and shows a car battery. supply_critical: the supply is about
// to be cut (held until the voltage is 0.15 V above the shutdown level again). restart_uncertain: the heat mark was found in flash
// at start and no Off has gone out in full since. supply_source: a leaf::Source; Rev G never changes it.
static std::atomic<bool> battery_valid{false},supply_critical{false},restart_uncertain{false};
static std::atomic<int> supply_source{0};
static std::atomic<const char*> lte_text{"none"};
// Written by the control task for every request it takes off the queue, so the relay can tell
// "queued" from "started" in its answer: a count of handled requests and what became of the last one.
enum RequestOutcome{
 REQUEST_STARTED=0,     // The first frames went out and the sequence is running.
 REQUEST_EXPIRED=1,     // An On waited past its window. Nothing was sent.
 REQUEST_REFUSED=2,     // Locked, low/unknown voltage, or a sequence was running. Nothing was sent.
 REQUEST_SEND_FAILED=3  // The first frames could not be sent. For On the Off timer is armed all the same.
};
static std::atomic<unsigned> requests_handled{0};
static std::atomic<int> last_request_outcome{REQUEST_STARTED};
static bool can_started=false;
static leaf::Retry retry;
static portMUX_TYPE retry_mux=portMUX_INITIALIZER_UNLOCKED;
static std::atomic<bool> online{false};     // Wi-Fi has an address.
static std::atomic<bool> lte_online{false}; // Rev H: PPP over the modem has an address.
static bool connected(){return online||lte_online;}
static esp_timer_handle_t reconnect_timer;
static adc_oneshot_unit_handle_t adc;
static adc_cali_handle_t calibration=nullptr;
#if LEAF_CAN_LISTEN_ONLY
static std::atomic<bool> listen_running{false};
static std::atomic<unsigned> listen_frames{0},listen_last_id{0},listen_bus_errors{0},listen_dropped{0};
static std::atomic<int> listen_error{0};
#endif

// One task owns both CAN modes. HTTP only reads the protected telemetry snapshot.
static leaf::BatteryTelemetry telemetry;
static portMUX_TYPE telemetry_mux=portMUX_INITIALIZER_UNLOCKED;
static std::atomic<int> telemetry_error{0};
#if LEAF_TELEMETRY_ENABLED && !LEAF_CAN_LISTEN_ONLY
static bool passive_started=false;
static uint64_t passive_due=0,passive_end=0;
static void passive_stop(){
 if(!passive_started)return;
 gpio_set_level(STB,1);twai_stop();twai_driver_uninstall();passive_started=false;
}
static void telemetry_drain(){
 twai_message_t m{};
 for(unsigned i=0;i<128;i++){
  const auto err=twai_receive(&m,0);
  if(err==ESP_ERR_TIMEOUT)break;
  if(err!=ESP_OK){telemetry_error=err;passive_stop();break;}
  const auto at=now_ms();
  portENTER_CRITICAL(&telemetry_mux);
  telemetry.receive(m.identifier,m.data,m.data_length_code,m.extd,m.rtr,at);
  portEXIT_CRITICAL(&telemetry_mux);
 }
}
static void passive_tick(){
 if(can_started)return;
 const auto now=now_ms();
 if(passive_started){
  if(now>=passive_end){passive_stop();return;}
  telemetry_drain();return;
 }
 if(now<passive_due)return;
 passive_due=now+60000; // Never wake the car to obtain a reading.
 gpio_set_level(STB,1);
 twai_general_config_t g=TWAI_GENERAL_CONFIG_DEFAULT(TX,RX,TWAI_MODE_LISTEN_ONLY);
 g.tx_queue_len=0;g.rx_queue_len=128;
 twai_timing_config_t timing=TWAI_TIMING_CONFIG_500KBITS();
 twai_filter_config_t filter=TWAI_FILTER_CONFIG_ACCEPT_ALL();
 auto err=twai_driver_install(&g,&timing,&filter);
 if(err!=ESP_OK){telemetry_error=err;return;}
 err=twai_start();
 if(err!=ESP_OK){twai_driver_uninstall();telemetry_error=err;return;}
 passive_started=true;passive_end=now+1500;telemetry_error=ESP_OK;
 gpio_set_level(STB,0);esp_rom_delay_us(100);
}
#endif

static void can_stop(){
 gpio_set_level(STB,1);
 if(can_started){twai_stop();twai_driver_uninstall();can_started=false;}
}
static bool can_send(const leaf::Frame& f){
 if(!LEAF_CAN_WRITE_ENABLED)return false;
#if LEAF_TELEMETRY_ENABLED && !LEAF_CAN_LISTEN_ONLY
 passive_stop(); // Commands preempt the non-transmitting sampling window.
#endif
 if(!can_started){
  twai_general_config_t g=TWAI_GENERAL_CONFIG_DEFAULT(TX,RX,TWAI_MODE_NORMAL);
  g.tx_queue_len=0;g.rx_queue_len=128;
  twai_timing_config_t t=TWAI_TIMING_CONFIG_500KBITS();twai_filter_config_t filter=TWAI_FILTER_CONFIG_ACCEPT_ALL();
  auto err=twai_driver_install(&g,&t,&filter);
  if(err!=ESP_OK){last_error=err;return false;}
  err=twai_start();
  if(err!=ESP_OK){twai_driver_uninstall();last_error=err;return false;}
  can_started=true;gpio_set_level(STB,0);
  // TCAN3404 standby-to-normal tMODE is at most 30 us. A tick delay can
  // round to zero; this 100 us wait also runs under the TWAI driver's PM lock.
  esp_rom_delay_us(100);
 }
 auto err=twai_reconfigure_alerts(TWAI_ALERT_TX_SUCCESS|TWAI_ALERT_TX_FAILED|TWAI_ALERT_BUS_OFF,nullptr);
 if(err!=ESP_OK){last_error=err;can_stop();return false;}
 uint32_t alerts=0;twai_read_alerts(&alerts,0);
 // Normal CAN retries handle arbitration loss. The 40 ms result wait below
 // bounds the retry window; stopping the driver cancels any pending frame.
 twai_message_t m{};m.identifier=f.id;m.data_length_code=f.size;m.ss=0;
 memcpy(m.data,f.data,f.size);
 err=twai_transmit(&m,0); // TX queue is disabled: submit directly or fail.
 if(err==ESP_OK){
  err=twai_read_alerts(&alerts,pdMS_TO_TICKS(40));
  if(err==ESP_OK&&(!(alerts&TWAI_ALERT_TX_SUCCESS)||
     (alerts&(TWAI_ALERT_TX_FAILED|TWAI_ALERT_BUS_OFF))))err=ESP_FAIL;
 }
 if(err!=ESP_OK){last_error=err;can_stop();return false;}
 return true;
}
static leaf::Reading read_vpwr(){
 if(!calibration)return {false,0};
 int total=0;
 for(int i=0;i<16;i++){
  int raw=0,mv=0;
  if(adc_oneshot_read(adc,ADC_CHANNEL_0,&raw)!=ESP_OK||adc_cali_raw_to_voltage(calibration,raw,&mv)!=ESP_OK)return {false,0};
  total+=mv;
 }
 return {true,static_cast<int>((total/16.0f)*LEAF_ADC_SCALE*LEAF_ADC_CORRECTION)};
}
#if LEAF_BOARD_REV_H
// Rev H pins. All 15 GPIOs are in use: 0 BAT_SENSE, 1 CAN_STB, 3 the sense node below, 4/5 CAN,
// 9 BOOT, 20/21 UART0 to the USB bridge, and these.
static constexpr gpio_num_t MODEM_DTR=GPIO_NUM_2,MODEM_TX=GPIO_NUM_6,STATUS_LED=GPIO_NUM_7,MODEM_RI=GPIO_NUM_8,
 MODEM_RX=GPIO_NUM_10,MODEM_PWRKEY=GPIO_NUM_18,MODEM_PWR_EN=GPIO_NUM_19;
// GPIO3 (ADC1 channel 3): power multiplexer status and the modem's 1.8 V output on one node, see supply.hpp.
static adc_cali_handle_t sense_calibration=nullptr;
static leaf::SenseFilter sense_filter; // Control task only.
static std::atomic<int> modem_sensed{-1}; // 1 on, 0 off, -1 no valid reading.
static std::atomic<bool> supply_settled{false},modem_changing{false};
static int read_sense_mv(){
 if(!sense_calibration)return -1;
 int total=0;
 for(int i=0;i<4;i++){
  int raw=0,mv=0;
  if(adc_oneshot_read(adc,ADC_CHANNEL_3,&raw)!=ESP_OK||adc_cali_raw_to_voltage(sense_calibration,raw,&mv)!=ESP_OK)return -1;
  total+=mv;
 }
 return total/4;
}
static void supply_sample(){
 sense_filter.sample(read_sense_mv());
 const auto s=sense_filter.stable();
 supply_source=static_cast<int>(s.source);modem_sensed=s.valid?(s.modem_on?1:0):-1;
 if(sense_filter.settled())supply_settled=true;
}
[[maybe_unused]] static bool supply_agrees(){return sense_filter.source_agrees();} // Control task only.
// Ten readings a second while the node is moving or the modem is being switched.
[[maybe_unused]] static bool supply_fast(){return !sense_filter.settled()||modem_changing;}
#else
static void supply_sample(){} // Rev G has no supply indication. Nothing is read and nothing is inferred.
[[maybe_unused]] static bool supply_agrees(){return true;}
[[maybe_unused]] static bool supply_fast(){return false;}
#endif
// Why the supply forbids an On, as a short code; nullptr when it does not.
static const char* supply_block(){return leaf::on_block(static_cast<leaf::Source>(supply_source.load()),LEAF_BOARD_REV_H,LEAF_BENCH_MODE);}
// One byte in flash: an On went out and no Off sequence has been sent in full since. It outlives a
// loss of power, which the 15-minute timer does not.
[[maybe_unused]] static bool heat_mark_read(){
 nvs_handle_t h;uint8_t value=0;
 if(nvs_open("leaf",NVS_READONLY,&h)!=ESP_OK)return false; // No such namespace yet: never written.
 const bool set=nvs_get_u8(h,"heat",&value)==ESP_OK&&value==1;
 nvs_close(h);return set;
}
[[maybe_unused]] static int heat_mark_write(bool set){
 nvs_handle_t h;auto err=nvs_open("leaf",NVS_READWRITE,&h);
 if(err!=ESP_OK)return err;
 err=nvs_set_u8(h,"heat",set?1:0);
 if(err==ESP_OK)err=nvs_commit(h);
 nvs_close(h);return err;
}
#if LEAF_CAN_LISTEN_ONLY
static esp_err_t listen_start(){
 gpio_set_level(STB,1);
 twai_general_config_t g=TWAI_GENERAL_CONFIG_DEFAULT(TX,RX,TWAI_MODE_LISTEN_ONLY);
 g.tx_queue_len=0;g.rx_queue_len=128;
 twai_timing_config_t timing=TWAI_TIMING_CONFIG_500KBITS();
 twai_filter_config_t filter=TWAI_FILTER_CONFIG_ACCEPT_ALL();
 auto err=twai_driver_install(&g,&timing,&filter);
 if(err!=ESP_OK){listen_error=err;return err;}
 err=twai_start();
 if(err!=ESP_OK){twai_driver_uninstall();listen_error=err;return err;}
 // Controller is already in listen-only mode before enabling the transceiver.
 gpio_set_level(STB,0);esp_rom_delay_us(100);listen_running=true;
 return ESP_OK;
}
static void listen_poll(){
 if(!listen_running)return;
 twai_message_t message{};
 for(unsigned i=0;i<128;i++){
  auto err=twai_receive(&message,0);
  if(err==ESP_ERR_TIMEOUT)break;
  if(err!=ESP_OK){
   listen_error=err;gpio_set_level(STB,1);twai_stop();twai_driver_uninstall();
   listen_running=false;return;
  }
  ++listen_frames;listen_last_id=message.identifier;
#if LEAF_TELEMETRY_ENABLED
  const auto at=now_ms();
  portENTER_CRITICAL(&telemetry_mux);
  telemetry.receive(message.identifier,message.data,message.data_length_code,message.extd,message.rtr,at);
  portEXIT_CRITICAL(&telemetry_mux);
#endif
 }
 twai_status_info_t info{};
 auto err=twai_get_status_info(&info);
 if(err==ESP_OK){listen_bus_errors=info.bus_error_count;listen_dropped=info.rx_missed_count+info.rx_overrun_count;}
 else listen_error=err;
}
static void listen_task(void*){
 auto err=listen_start();
 ESP_LOGI(TAG,"CAN receive-only diagnostic: start=%d; 500 kbit/s; no TX/ACK/error frames",err);
 uint64_t sample_due=0,report_due=0;
 while(true){
  listen_poll();auto now=now_ms();
  if(now>=sample_due){
   // Sent nowhere in this mode; the status still says whether the reading is valid and where power comes from.
   sample_due=now+(supply_fast()?100:1000);const leaf::Reading v=read_vpwr();vpwr_mv=v.mv;
   battery_valid=v.ok&&v.mv>=LEAF_VPWR_VALID_MIN*1000;supply_sample();
  }
  if(now>=report_due){
   report_due=now+5000;
   ESP_LOGI(TAG,"CAN listen: running=%d frames=%u last_id=0x%03X bus_errors=%u dropped=%u error=%d VPWR=%.2f V",
    listen_running.load(),listen_frames.load(),listen_last_id.load(),listen_bus_errors.load(),listen_dropped.load(),listen_error.load(),vpwr_mv/1000.0);
  }
  vTaskDelay(1);
 }
}
#endif
[[maybe_unused]] static void control_task(void*){
 leaf::Control control(can_send);
 uint64_t sample_due=0,low_since=0,mark_retry=0;bool low_off_sent=false,off_pending=false;int critical_run=0;
 // The heat mark: written to flash before an On goes out, cleared when an Off sequence has been sent in
 // full. Found set at start: the heater may be running with no timer behind it.
 bool mark=heat_mark_read(),resume_due=mark;
 restart_uncertain=mark;
 const auto sample=[&](uint64_t now){
  const leaf::Reading v=read_vpwr();const int mv=v.ok?v.mv:0;vpwr_mv=mv;
  battery_valid=v.ok&&mv>=LEAF_VPWR_VALID_MIN*1000;
  battery_ok=battery_valid&&mv>=LEAF_MIN_HEAT_VPWR*1000;
  supply_sample();
  // Three readings in a row below the shutdown level: the supervisor is about to cut the supply, so the
  // Off goes out now. A failed conversion is not such a reading; it takes the ten-second path.
  const bool below=v.ok&&mv<LEAF_SHUTDOWN_VPWR*1000;
  critical_run=below?(critical_run<3?critical_run+1:3):0;
  // Held until the reading is 0.15 V above the level again, so that the modem is not switched to and fro.
  if(critical_run>=3)supply_critical=true;
  else if(v.ok&&mv>=(LEAF_SHUTDOWN_VPWR+0.15f)*1000)supply_critical=false;
  if(!battery_ok){
   if(!low_since)low_since=now;
   if(control.heating_requested()&&!control.switching_off()&&!low_off_sent&&(critical_run>=3||now-low_since>=10000)){
    control.request(false,now,LEAF_CAN_WRITE_ENABLED,false);low_off_sent=true;
   }
  }else if(mv>(LEAF_MIN_HEAT_VPWR+0.2f)*1000){low_since=0;low_off_sent=false;}
  // Ten readings a second while an Off may be owed; one a second when parked.
  sample_due=now+(control.heating_requested()||control.busy()||supply_fast()?100:1000);
 };
 while(true){
  auto now=now_ms();
  Request request{};const bool received=xQueueReceive(requests,&request,0)==pdTRUE;
  // An On is decided on a reading taken now: when parked, the last one can be a second old.
  if(now>=sample_due||(received&&request.on))sample(now);
  // Restart with the mark set. Once the 12 V reading is valid the sequencer gets the Off the lost timer
  // owed: one attempt per start, three seconds from now. With CAN locked nothing can be sent, and the
  // uncertainty stays in the status. While a sequence runs the Off stays owed: Control would not take it.
  if(resume_due&&battery_valid&&LEAF_CAN_WRITE_ENABLED&&!control.busy()){resume_due=false;control.resume_uncertain(now,3000);}
  if(received){
   int outcome=REQUEST_EXPIRED;
   // Rev H: On needs the car supply as well as the voltage. Off needs neither.
   bool on_ok=battery_ok&&!supply_block()&&supply_agrees();
   bool admit=request.on&&now<=request.expires_ms&&LEAF_CAN_WRITE_ENABLED&&on_ok&&!control.busy();
   int mark_error=0;
   // Before the first frame: if power fails after the On, the next start finds the mark.
   if(admit&&!mark){
    mark_error=heat_mark_write(true);mark=mark_error==0;now=now_ms();
    // The write takes time. Look at the supply once more; a mark for an On that is not sent is cleared below.
    if(mark){sample(now);on_ok=battery_ok&&!supply_block()&&supply_agrees();admit=on_ok;}
   }
   if(!request.on||now<=request.expires_ms){
    last_error=0;
    if(admit&&!mark){last_error=mark_error;outcome=REQUEST_REFUSED;} // No record, no On.
    else{
     // Re-arm for every admitted On, even if its wake transmission then fails:
     // Control retains an uncertain heat request in that case. Rejected On
     // requests must not postpone the current session's low-battery shutdown.
     if(admit){low_since=0;low_off_sent=false;restart_uncertain=false;resume_due=false;sample_due=now+100;}
     if(control.request(request.on,now,LEAF_CAN_WRITE_ENABLED,on_ok)){outcome=REQUEST_STARTED;off_pending=!request.on&&resume_due;}
     else{last_error=ESP_ERR_INVALID_STATE;outcome=control.attempted()?REQUEST_SEND_FAILED:REQUEST_REFUSED;}
    }
   }else last_error=ESP_ERR_TIMEOUT;
   last_request_outcome=outcome;++requests_handled;
  }
  control.tick(now_ms());busy=control.busy();heat_requested=control.heating_requested();
  // A sequence that stopped before its end used to leave no trace. Show it in the status until the next request.
  if(control.aborted()&&last_error==0)last_error=ESP_ERR_NOT_FINISHED;
  auto_off_seconds=control.auto_off_seconds(now_ms());
  // An Off asked for while the restart Off was still owed: sent in full, it is that Off.
  if(off_pending&&!control.busy()){off_pending=false;if(!control.aborted())resume_due=false;}
  // No request stands and nothing is running: an Off went out in full, or an On was never sent. The mark
  // goes, and with it the uncertainty. A flash error is tried again after a minute.
  if(mark&&!resume_due&&!control.heating_requested()&&!control.busy()&&now>=mark_retry){
   if(heat_mark_write(false)==0){mark=false;restart_uncertain=false;}else mark_retry=now+60000;
  }
  #if LEAF_TELEMETRY_ENABLED && !LEAF_CAN_LISTEN_ONLY
  if(!control.busy()){
   if(can_started)can_stop();
   passive_tick();
  }else if(can_started)telemetry_drain();
#else
  if(!control.busy())can_stop();
#endif
  vTaskDelay(pdMS_TO_TICKS(20));
 }
}
static void schedule_reconnect(){
 if(online)return;
 portENTER_CRITICAL(&retry_mux);auto delay=retry.next_ms();portEXIT_CRITICAL(&retry_mux);
 esp_timer_stop(reconnect_timer);
 esp_timer_start_once(reconnect_timer,static_cast<uint64_t>(delay)*1000);
}
static void reconnect(void*){if(!online&&esp_wifi_connect()!=ESP_OK)schedule_reconnect();}
static void wifi_event(void*,esp_event_base_t base,int32_t id,void* data){
 if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_START)reconnect(nullptr);
 else if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_DISCONNECTED){online=false;schedule_reconnect();}
 else if(base==IP_EVENT&&id==IP_EVENT_STA_GOT_IP){
  online=true;esp_timer_stop(reconnect_timer);
  portENTER_CRITICAL(&retry_mux);retry.connected();portEXIT_CRITICAL(&retry_mux);
  auto* e=static_cast<ip_event_got_ip_t*>(data);
  ESP_LOGI(TAG,"Open http://" IPSTR " (reserve this address in your router)",IP2STR(&e->ip_info.ip));
 }
}
static const char PAGE[]=R"HTML(<!doctype html><html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Leafy</title><style>body{font:18px system-ui;max-width:34em;margin:3em auto;padding:1em}button,input{font:inherit;padding:.7em;margin:.3em}pre{white-space:pre-wrap}#result,#keyStatus{white-space:pre-wrap}small{display:block}</style><h1>Leafy</h1><p>Connected locally. Commands do not confirm the car's actual heater state.</p><label for="key">Control key</label><br><input id="key" type="password" placeholder="Control key" autocomplete="off" autocapitalize="none" spellcheck="false"><button id="saveKey" type="button">Save key for this tab</button><button id="forgetKey" type="button">Forget key</button><small>Stored in this browser tab's session, not permanently. Saving checks the key without controlling the heater.</small><p id="keyStatus" role="status"></p><p><button id="on" type="button">Heat on</button><button id="off" type="button">Heat off</button></p><p id="result" role="status"></p><pre id="status"></pre><script>
const KEY_STORAGE='leafy.controlKey';
const keyInput=document.getElementById('key');
const keyStatus=document.getElementById('keyStatus');
const result=document.getElementById('result');
try{const saved=sessionStorage.getItem(KEY_STORAGE);if(saved){keyInput.value=saved;keyStatus.textContent='Key restored for this tab. Use Save key to check it again.'}}catch(e){keyStatus.textContent='Session storage unavailable. You can still enter a key and use the buttons.'}
function clearSavedKey(){try{sessionStorage.removeItem(KEY_STORAGE)}catch(e){}}
function forgetKey(){clearSavedKey();keyInput.value='';keyStatus.textContent='Key forgotten.';result.textContent=''}
async function saveKey(){
 const key=keyInput.value.trim();keyInput.value=key;
 if(!key){keyStatus.textContent='Enter the control key first.';return}
 const button=document.getElementById('saveKey');button.disabled=true;keyStatus.textContent='Checking key...';
 try{
  const response=await fetch('/api/auth',{cache:'no-store',headers:{'X-Leaf-Key':key}});
  const message=await response.text();
  if(!response.ok){if(response.status===401)clearSavedKey();keyStatus.textContent='Key not saved (HTTP '+response.status+'): '+message;return}
  try{sessionStorage.setItem(KEY_STORAGE,key);keyStatus.textContent='Key verified and saved for this tab.'}
  catch(e){keyStatus.textContent='Key verified, but this browser cannot save it for the session. Keep this page open.'}
 }catch(e){keyStatus.textContent='Could not verify the key: connection failed. No heater command was sent.'}
 finally{button.disabled=false}
}
const pending={on:false,off:false};
async function command(action){
 if(action!=='on'&&action!=='off')return;
 if(pending[action])return;
 const key=keyInput.value.trim();
 if(!key){result.textContent='Enter your control key, then use Save key to verify it.';return}
 pending[action]=true;const button=document.getElementById(action);button.disabled=true;
 result.textContent='Sending Heat '+action+' request...';
 try{
  const response=await fetch('/api/'+action,{method:'POST',headers:{'X-Leaf-Key':key}});
  const message=await response.text();
  result.textContent=(response.ok?'Heat '+action+' request accepted':'Heat '+action+' request rejected')+' (HTTP '+response.status+'): '+message;
  if(response.status===401){clearSavedKey();keyStatus.textContent='Control key missing or incorrect. Verify it with Save key.'}
 }catch(e){result.textContent='Connection lost. Command outcome unknown; check the car. Do not repeatedly press Heat on.'}
 finally{pending[action]=false;button.disabled=false;refresh()}
}
let refreshing=false;
async function refresh(){
 if(refreshing)return;
 refreshing=true;
 const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),3000);
 try{
  const response=await fetch('/api/status',{cache:'no-store',signal:controller.signal});
  if(!response.ok)throw Error('status');
  document.getElementById('status').textContent=await response.text();
 }catch(e){document.getElementById('status').textContent='Device unreachable. Battery reading and timer unavailable. Retrying status only...'}
 finally{clearTimeout(timeout);refreshing=false}
}
// Bind listeners in script scope: inline handlers can shadow functions with
// native element properties such as HTMLButtonElement.command.
document.getElementById('saveKey').addEventListener('click',saveKey);
document.getElementById('forgetKey').addEventListener('click',forgetKey);
document.getElementById('on').addEventListener('click',()=>command('on'));
document.getElementById('off').addEventListener('click',()=>command('off'));
setInterval(refresh,5000);refresh();
</script></html>)HTML";
// Shared by the local web API and the relay: same checks, same queue, same answers.
// window_ms: how long an On may wait in the queue (a relayed On gets what is left of its expiry, at most 1 s).
// only_if_idle: refuse an On while a heat request is already active, so that it cannot restart the
// 15-minute timer unnoticed. The local web page always shows the live state, so its On stays deliberate.
static int submit(bool on,const char** message,const char** reason=nullptr,uint32_t window_ms=1000,bool only_if_idle=false){
 if(reason)*reason=nullptr;
 if(!LEAF_CAN_WRITE_ENABLED){*message="CAN is locked until commissioning checks pass.";return 403;}
 // Rev H: no On on USB power or while the supply source is unknown. Off is never held back by the supply.
 if(const char* why=on?supply_block():nullptr){*message=leaf::on_block_text(why);if(reason)*reason=why;return 409;}
 if(on&&only_if_idle&&heat_requested){
  *message="Heat is already requested. Nothing was sent and the timer was not restarted.";
  if(reason)*reason="already_requested";
  return 409;
 }
 if(on&&(!battery_ok||busy)){*message="Low/unknown battery voltage or a command is running.";return 409;}
 Request q{on,now_ms()+(window_ms<1000?window_ms:1000)};
 // A length-one queue lets Off replace a not-yet-executed On. Never queue On behind Off.
 if(on){if(xQueueSend(requests,&q,0)!=pdTRUE){*message="A command is pending.";return 409;}}
 else xQueueOverwrite(requests,&q);
 *message="Request submitted. Verify the heater in the car.";return 202;
}
static esp_err_t home(httpd_req_t* r){httpd_resp_set_type(r,"text/html");httpd_resp_set_hdr(r,"Cache-Control","no-store");return httpd_resp_send(r,PAGE,HTTPD_RESP_USE_STRLEN);}
static esp_err_t status(httpd_req_t*r){
 // Keep the normal web page independent of the optional API bridge.
 portENTER_CRITICAL(&telemetry_mux);const auto snapshot=telemetry;portEXIT_CRITICAL(&telemetry_mux);
 const auto now=now_ms();
 char dashboard[192];
 if(!LEAF_TELEMETRY_ENABLED)snprintf(dashboard,sizeof(dashboard),"Main battery (dashboard): reader disabled");
 else if(!snapshot.dashboard_valid())snprintf(dashboard,sizeof(dashboard),"Main battery (dashboard): waiting for a CAN reading");
 else{
  const auto age=snapshot.dashboard_age(now);
  snprintf(dashboard,sizeof(dashboard),age>120000?
   "Main battery (dashboard): Last known %d%% - %llu seconds ago (stale)":
   "Main battery (dashboard): %d%% - updated %llu seconds ago",
   snapshot.dashboard_percent(),static_cast<unsigned long long>(age/1000));
 }
 char battery[192];
 if(!LEAF_TELEMETRY_ENABLED)snprintf(battery,sizeof(battery),"Main battery (BMS): reader disabled");
 else if(!snapshot.valid())snprintf(battery,sizeof(battery),"Main battery (BMS): waiting for a CAN reading");
 else{
  const auto age=snapshot.age(now);
  snprintf(battery,sizeof(battery),age>120000?
   "Main battery (BMS): Last known %.1f%% - %llu seconds ago (stale)":
   "Main battery (BMS): %.1f%% - updated %llu seconds ago",
   snapshot.tenths()/10.0,static_cast<unsigned long long>(age/1000));
 }
 char timer[128];const int remaining=auto_off_seconds.load();
 if(remaining<0)snprintf(timer,sizeof(timer),"Automatic Off request: no timer");
 else if(remaining==0)snprintf(timer,sizeof(timer),"Automatic Off request: timer elapsed; verify heater in car");
 else snprintf(timer,sizeof(timer),"Automatic Off request: in %02d:%02d (local timer)",remaining/60,remaining%60);
 // New lines go at the end: the API bridge reads the earlier ones by their exact wording.
 char out[1024];snprintf(out,sizeof(out),"%s\n%s\nBMS percentage may differ from the dashboard.\nBattery reader error: %d\n\nCAN controls: %s\nProtected supply: %.2f V (after input diode)\nRequest sequence: %s\nLocal heat request / timer: %s\n%s\nLast command error: %d\nActual heater state: unverified\n\nSupply source: %s\n12 V reading: %s\nAfter restart: %s\nLTE: %s",
  dashboard,battery,telemetry_error.load(),LEAF_CAN_WRITE_ENABLED?"enabled":"locked for commissioning",vpwr_mv/1000.0,busy?"running":"idle",heat_requested?"active or outcome uncertain":"none",timer,last_error.load(),
  leaf::source_name(static_cast<leaf::Source>(supply_source.load()),LEAF_BOARD_REV_H,LEAF_BENCH_MODE),
  battery_valid?"valid":"not valid (failed, or no car battery)",
  restart_uncertain?"heat state unknown since the restart; one Off is sent when possible":"nothing pending",lte_text.load());
#if LEAF_CAN_LISTEN_ONLY
 snprintf(out,sizeof(out),"CAN controls: locked; RECEIVE-ONLY diagnostic\nProtected supply: %.2f V (after input diode)\nListener: %s\nReceived frames: %u\nLast CAN ID: 0x%03X\nBus errors: %u\nDropped frames: %u\nListener error: %d\nNo transmitted frames, ACKs or error frames.\nActual heater state: unverified",
  vpwr_mv/1000.0,listen_running?"running":"stopped",listen_frames.load(),listen_last_id.load(),listen_bus_errors.load(),listen_dropped.load(),listen_error.load());
#endif
 httpd_resp_set_hdr(r,"Cache-Control","no-store");return httpd_resp_send(r,out,HTTPD_RESP_USE_STRLEN);
}
static bool valid_control_key(httpd_req_t*r){
 char key[129]{};
 auto len=httpd_req_get_hdr_value_len(r,"X-Leaf-Key");
 return len>0&&len<sizeof(key)&&httpd_req_get_hdr_value_str(r,"X-Leaf-Key",key,sizeof(key))==ESP_OK&&leaf::authorized(key,LEAF_CONTROL_KEY);
}
static esp_err_t auth_check(httpd_req_t*r){
 httpd_resp_set_hdr(r,"Cache-Control","no-store");
 if(!valid_control_key(r)){
  httpd_resp_set_status(r,"401 Unauthorized");
  return httpd_resp_sendstr(r,"Control key missing or incorrect.");
 }
 return httpd_resp_sendstr(r,"Control key accepted. No heater command sent.");
}
static esp_err_t command(httpd_req_t*r){
 httpd_resp_set_hdr(r,"Cache-Control","no-store");
 if(!valid_control_key(r)){
  httpd_resp_set_status(r,"401 Unauthorized");return httpd_resp_sendstr(r,"Control key missing or incorrect.");
 }
 if(r->content_len!=0)return httpd_resp_send_err(r,HTTPD_400_BAD_REQUEST,"Request body must be empty.");
 const char* message;const char* reason;
 // The API bridge adds this header to a plain On; the web page never does.
 const bool only_if_idle=httpd_req_get_hdr_value_len(r,"X-Leaf-Only-If-Idle")>0;
 const int code=submit(strcmp(r->uri,"/api/on")==0,&message,&reason,1000,only_if_idle);
 if(code==403)return httpd_resp_send_err(r,HTTPD_403_FORBIDDEN,message);
 if(reason)httpd_resp_set_hdr(r,"X-Leaf-Reason",reason);
 httpd_resp_set_status(r,code==202?"202 Accepted":"409 Conflict");return httpd_resp_sendstr(r,message);
}
static void status_json(char* out,size_t size){
 const auto now=now_ms();
 portENTER_CRITICAL(&telemetry_mux);const auto snapshot=telemetry;portEXIT_CRITICAL(&telemetry_mux);
 char soc[16]="null",age[32]="null";
 if(snapshot.valid()){
  snprintf(soc,sizeof(soc),"%d",snapshot.tenths());
  snprintf(age,sizeof(age),"%llu",static_cast<unsigned long long>(snapshot.age(now)));
 }
 // autoOffSeconds: seconds until the local timer asks the car for Off; -1 = no timer, 0 = it has run out.
 // Added for Rev H.4, all optional for readers: batteryValid (false: the 12 V conversion failed or shows no
 // car battery; protectedSupplyMv is then 0 or the low figure), supplySource (car, usb, unknown, bench, or
 // not_indicated on Rev G), uncertainAfterRestart, lte (the modem sequence's state, none on Rev G).
 snprintf(out,size,"{\"schemaVersion\":1,\"uptimeMs\":%llu,\"canWriteEnabled\":%s,\"protectedSupplyMv\":%d,\"requestBusy\":%s,\"heatRequested\":%s,\"autoOffSeconds\":%d,\"lastCommandError\":%d,\"socTenths\":%s,\"socAgeMs\":%s,\"telemetryEnabled\":%s,\"telemetryError\":%d,\"batteryValid\":%s,\"supplySource\":\"%s\",\"uncertainAfterRestart\":%s,\"lte\":\"%s\"}",
  static_cast<unsigned long long>(now),LEAF_CAN_WRITE_ENABLED?"true":"false",vpwr_mv.load(),busy?"true":"false",heat_requested?"true":"false",auto_off_seconds.load(),last_error.load(),soc,age,LEAF_TELEMETRY_ENABLED?"true":"false",telemetry_error.load(),
  battery_valid?"true":"false",leaf::source_name(static_cast<leaf::Source>(supply_source.load()),LEAF_BOARD_REV_H,LEAF_BENCH_MODE),restart_uncertain?"true":"false",lte_text.load());
}
static esp_err_t json_status(httpd_req_t*r){
 httpd_resp_set_hdr(r,"Cache-Control","no-store");
 if(!valid_control_key(r)){httpd_resp_set_status(r,"401 Unauthorized");return httpd_resp_sendstr(r,"Control key missing or incorrect.");}
 char out[640];status_json(out,sizeof(out));
 httpd_resp_set_type(r,"application/json");return httpd_resp_send(r,out,HTTPD_RESP_USE_STRLEN);
}

// Relay client: hold an outbound HTTPS long-poll to the server. The server answers
// with at most one command, which goes through submit() exactly like the web page.
// The answer is posted once; if that post fails the server reports "unknown" and
// never resends. Nothing is queued while offline.
struct RelayBuffer{char data[384];int len;};
static RelayBuffer relay_reply;
// Connections opened (each one a TLS handshake) and requests sent, for the parked-consumption log.
static uint32_t relay_connections=0,relay_requests=0;
static esp_err_t relay_event(esp_http_client_event_t* e){
 if(e->event_id==HTTP_EVENT_ON_CONNECTED)++relay_connections;
 if(e->event_id==HTTP_EVENT_ON_DATA&&e->user_data){
  auto* b=static_cast<RelayBuffer*>(e->user_data);
  const int room=static_cast<int>(sizeof(b->data))-1-b->len,n=e->data_len<room?e->data_len:room;
  if(n>0){memcpy(b->data+b->len,e->data,n);b->len+=n;b->data[b->len]=0;}
 }
 return ESP_OK;
}
static int relay_post(esp_http_client_handle_t client,const char* url,const char* body){
 relay_reply.len=0;relay_reply.data[0]=0;++relay_requests;
 esp_http_client_set_url(client,url);esp_http_client_set_method(client,HTTP_METHOD_POST);
 esp_http_client_set_post_field(client,body,strlen(body));
 if(esp_http_client_perform(client)!=ESP_OK){esp_http_client_close(client);return -1;}
 return esp_http_client_get_status_code(client);
}
static bool relay_valid_id(const char* id){
 if(!id||strlen(id)!=36)return false;
 for(int i=0;i<36;i++){
  const char c=id[i];
  if(i==8||i==13||i==18||i==23){if(c!='-')return false;}
  else if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
 }
 return true;
}
// One poll. A reused connection can have been closed by the server or a proxy since the last reply. That only
// shows when the next request fails, so `again` allows a second try on a new connection. Repeating a poll is
// safe: the server hands a command out at most once. The status is built for each try: a dead connection can
// take 40 s to fail, and the server counts a report's age from its arrival. round_trip: of the last try.
static int relay_poll(esp_http_client_handle_t client,const char* url,char* status,size_t size,bool again,uint64_t* round_trip){
 int code=-1;
 for(int left=again?2:1;left>0&&code<0;left--){
  status_json(status,size);
  const uint64_t started=now_ms();
  code=relay_post(client,url,status);
  *round_trip=now_ms()-started;
 }
 return code;
}
// What the server handed out with one poll, and what the board answers. Kept free of HTTP and JSON
// so that the host tests run the real decision.
struct RelayCommand{bool on;bool has_expiry;int64_t ttl_ms,held_ms;bool extend;};
struct RelayAnswer{int status;const char* message;const char* reason;};
static RelayAnswer relay_execute(const RelayCommand& c,uint64_t round_trip_ms){
 uint32_t window=1000;
 if(c.on){
  // One expiry from the phone's tap to here. Without it, or past it, an On is refused and never kept for later.
  if(!c.has_expiry)return {409,"The server sent no expiry for this On. Nothing was sent to the car. Update the server.","no_expiry"};
  const int64_t left=leaf::relay_on_budget_ms(true,c.ttl_ms,c.held_ms,round_trip_ms);
  if(left<0)return {409,"The request was too old when it reached Leafy. Nothing was sent to the car.","expired"};
  if(left<window)window=static_cast<uint32_t>(left);
 }
 const unsigned before=requests_handled.load();
 const char* message;const char* reason;
 const int answer=submit(c.on,&message,&reason,window,c.on&&!c.extend);
 if(answer!=202)return {answer,message,reason};
 // Wait for the control task to take the request (it runs every 20 ms), so that "queued" is not reported
 // as "accepted" when the request then could not start. The last pause lets it publish the status the
 // caller reads next.
 for(int i=0;i<10&&requests_handled.load()==before;i++)vTaskDelay(pdMS_TO_TICKS(20));
 if(requests_handled.load()==before)return {202,message,nullptr}; // Still queued: the status will tell.
 const int outcome=last_request_outcome.load();
 vTaskDelay(pdMS_TO_TICKS(20));
 switch(outcome){
  case REQUEST_EXPIRED:return {409,"The request waited too long inside Leafy. Nothing was sent to the car.","expired"};
  case REQUEST_REFUSED:return {409,"Leafy could not start the request: low or unknown battery voltage, or a command is running. Nothing was sent to the car.","not_started"};
  // Not 409: the first frames failed, so what the car saw is not known. The server reports "unknown".
  case REQUEST_SEND_FAILED:return {500,"Leafy could not send the request on the CAN bus. Check the car.","send_failed"};
  default:return {202,message,nullptr};
 }
}
static void relay_task(void*){
 static char poll_url[192],result_url[256],status[640],result[1024];
 snprintf(poll_url,sizeof(poll_url),"%s/v1/device/poll",LEAF_RELAY_URL);
 esp_http_client_config_t cfg{};
 cfg.url=poll_url;cfg.crt_bundle_attach=esp_crt_bundle_attach;cfg.timeout_ms=40000;
 cfg.keep_alive_enable=true;cfg.event_handler=relay_event;cfg.user_data=&relay_reply;cfg.disable_auto_redirect=true;
 auto client=esp_http_client_init(&cfg);
 esp_http_client_set_header(client,"Authorization","Bearer " LEAF_CONTROL_KEY);
 esp_http_client_set_header(client,"Content-Type","application/json");
 uint32_t backoff=5000,logged_connections=0;
 bool kept=false; // The last exchange succeeded, so the server may have left the connection open for reuse.
 while(true){
  if(!connected()){vTaskDelay(pdMS_TO_TICKS(1000));continue;}
  uint64_t round_trip=0;
  const int code=relay_poll(client,poll_url,status,sizeof(status),kept,&round_trip);
  kept=code==200;
  if(relay_connections!=logged_connections){
   logged_connections=relay_connections;
   ESP_LOGI(TAG,"Relay: connection %lu after %lu requests",static_cast<unsigned long>(relay_connections),static_cast<unsigned long>(relay_requests));
  }
  if(code!=200){
   ESP_LOGW(TAG,"Relay poll failed (%d); retrying in %lu s",code,static_cast<unsigned long>(backoff/1000));
   vTaskDelay(pdMS_TO_TICKS(backoff));backoff=backoff<60000?backoff*2:60000;continue;
  }
  backoff=5000;
  cJSON* root=cJSON_Parse(relay_reply.data);
  const cJSON* command=root?cJSON_GetObjectItemCaseSensitive(root,"command"):nullptr;
  if(cJSON_IsObject(command)){
   const cJSON* id=cJSON_GetObjectItemCaseSensitive(command,"id");
   const cJSON* action=cJSON_GetObjectItemCaseSensitive(command,"action");
   const bool on=cJSON_IsString(action)&&strcmp(action->valuestring,"on")==0;
   const bool off=cJSON_IsString(action)&&strcmp(action->valuestring,"off")==0;
   if(cJSON_IsString(id)&&relay_valid_id(id->valuestring)&&(on||off)){
    const cJSON* ttl=cJSON_GetObjectItemCaseSensitive(command,"ttlMs");
    const cJSON* held=cJSON_GetObjectItemCaseSensitive(command,"heldMs");
    RelayCommand received{on,cJSON_IsNumber(ttl)&&cJSON_IsNumber(held),0,0,cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(command,"extend"))!=0};
    if(received.has_expiry){received.ttl_ms=static_cast<int64_t>(ttl->valuedouble);received.held_ms=static_cast<int64_t>(held->valuedouble);}
    const RelayAnswer answer=relay_execute(received,round_trip);
    status_json(status,sizeof(status));
    snprintf(result_url,sizeof(result_url),"%s/v1/device/commands/%s/result",LEAF_RELAY_URL,id->valuestring);
    // Messages and reasons are fixed texts without quotes or backslashes.
    if(answer.reason)snprintf(result,sizeof(result),"{\"status\":%d,\"message\":\"%s\",\"reason\":\"%s\",\"device\":%s}",answer.status,answer.message,answer.reason,status);
    else snprintf(result,sizeof(result),"{\"status\":%d,\"message\":\"%s\",\"device\":%s}",answer.status,answer.message,status);
    ESP_LOGI(TAG,"Relay command %s: %d%s%s (poll took %llu ms)",on?"on":"off",answer.status,answer.reason?" ":"",answer.reason?answer.reason:"",static_cast<unsigned long long>(round_trip));
    int posted=relay_post(client,result_url,result);
    // Once more on a new connection. The server takes a result only once (the second copy gets 404).
    if(posted<0)posted=relay_post(client,result_url,result);
    kept=posted==200;
    if(posted!=200)ESP_LOGW(TAG,"Relay result not delivered (%d); the server reports the command as unknown unless an earlier copy arrived",posted);
   }
  }
  cJSON_Delete(root);
 }
}
#if LEAF_BOARD_REV_H
// LTE data path: PPP (lwIP, through esp_netif) over UART1 to the SIM7670G. The sequence that powers the
// modem, attaches and recovers is leaf::Modem (modem.hpp, host-tested); this is only its wiring.
// First run on a board on 28 December 2026, on USB power. See the README for what is still to be checked.
static esp_netif_t* ppp_netif=nullptr;
static esp_netif_driver_base_t ppp_driver{};
static esp_pm_lock_handle_t modem_awake=nullptr;
// ppp_route: UART bytes belong to PPP. ppp_dead: the PPP session has ended completely.
static std::atomic<bool> ppp_route{false},ppp_dead{true};
static bool ppp_started=false; // Modem task only: started and not yet asked to stop.
static uint64_t ppp_stop_ms=0; // Modem task only: when it was last asked to stop.
static esp_err_t ppp_transmit(void*,void* data,size_t length){
 if(!ppp_route)return ESP_FAIL;
 return uart_write_bytes(UART_NUM_1,data,length)==static_cast<int>(length)?ESP_OK:ESP_FAIL;
}
static esp_err_t ppp_post_attach(esp_netif_t* netif,esp_netif_iodriver_handle handle){
 esp_netif_driver_ifconfig_t driver{};driver.handle=handle;driver.transmit=ppp_transmit;
 return esp_netif_set_driver_config(netif,&driver);
}
static void ppp_event(void*,esp_event_base_t base,int32_t id,void*){
 if(base==IP_EVENT){lte_online=id==IP_EVENT_PPP_GOT_IP;return;}
 // ESP-IDF picks the default route when the address arrives, but lwIP marks the PPP link up just after that,
 // so PPP is passed over and nothing can be sent. Choose again now that the link is up; Wi-Fi keeps priority.
 if(id==NETIF_PPP_ERRORNONE&&!ppp_dead){esp_netif_action_connected(ppp_netif,nullptr,0,nullptr);return;}
 // lwIP reports an error only when the session has ended, so an error counts as the end as well.
 if(id==NETIF_PPP_PHASE_DEAD||id==NETIF_PPP_CONNECT_FAILED||(id>NETIF_PPP_ERRORNONE&&id<NETIF_PP_PHASE_OFFSET)){lte_online=false;ppp_route=false;ppp_dead=true;}
}
static void ppp_data(bool on){
 if(on){ppp_started=true;ppp_dead=false;ppp_route=true;esp_netif_action_start(ppp_netif,nullptr,0,nullptr);}
 // Closes in the background; the events above report the end. Also called after PPP ended by itself,
 // so that esp-netif stops treating the interface as a route.
 else if(ppp_started){ppp_started=false;ppp_stop_ms=now_ms();esp_netif_action_stop(ppp_netif,nullptr,0,nullptr);}
}
// Has PPP let go of the UART? lwIP is done 12 s after the stop (two terminate requests, 6 s each), but its event
// is lost when the event queue is full. Without this the modem's answers would go to PPP until the next restart.
static bool ppp_idle(){
 if(!ppp_dead&&!ppp_started&&now_ms()-ppp_stop_ms>=15000){
  ESP_LOGW(TAG,"LTE: the end of PPP was never reported; the UART is taken back");
  lte_online=false;ppp_route=false;ppp_dead=true;
 }
 return ppp_dead;
}
// The local web page is for the home network. A connection that arrives on the mobile address is closed.
static esp_err_t http_open(httpd_handle_t,int fd){
 esp_netif_ip_info_t ip{};
 if(!ppp_netif||!lte_online||esp_netif_get_ip_info(ppp_netif,&ip)!=ESP_OK||ip.ip.addr==0)return ESP_OK;
 struct sockaddr_storage local{};socklen_t length=sizeof(local);
 if(getsockname(fd,reinterpret_cast<struct sockaddr*>(&local),&length)!=0)return ESP_FAIL;
 uint32_t address=0;
 if(local.ss_family==AF_INET)address=reinterpret_cast<struct sockaddr_in*>(&local)->sin_addr.s_addr;
#if CONFIG_LWIP_IPV6
 else if(local.ss_family==AF_INET6)memcpy(&address,reinterpret_cast<struct sockaddr_in6*>(&local)->sin6_addr.s6_addr+12,4); // IPv4-mapped.
#endif
 return address==ip.ip.addr?ESP_FAIL:ESP_OK;
}
static void modem_task(void*){
 leaf::ModemPort port;
 port.rail=[](bool on){gpio_set_level(MODEM_PWR_EN,on);};
 port.pwrkey=[](bool pressed){gpio_set_level(MODEM_PWRKEY,pressed);}; // High drives the transistor that pulls PWRKEY low.
 port.send=[](const char* text){uart_write_bytes(UART_NUM_1,text,strlen(text));};
 port.data=ppp_data;port.idle=ppp_idle;
 static leaf::Modem modem(port,LEAF_LTE_APN);
 static uint8_t buffer[512];
 char line[96];size_t used=0;bool allowed=false,was_up=false,awake=false;
 const char* shown="";const char* fault="";
 // The first decision needs to know where the power comes from.
 while(!supply_settled&&now_ms()<3000)vTaskDelay(pdMS_TO_TICKS(50));
 while(true){
  allowed=leaf::lte_allowed(static_cast<leaf::Source>(supply_source.load()),supply_critical,LEAF_LTE_ON_USB,allowed);
  modem.allow(allowed,supply_critical);
  // Light sleep stops the UART, so it is held off while the modem or its rail is in use.
  if(modem.powered()!=awake){
   awake=modem.powered();
   // What the line picked up while the modem had no supply is not modem text.
   if(awake){esp_pm_lock_acquire(modem_awake);uart_flush_input(UART_NUM_1);}else esp_pm_lock_release(modem_awake);
  }
  const int received=awake?uart_read_bytes(UART_NUM_1,buffer,sizeof(buffer),pdMS_TO_TICKS(20)):0;
  if(!awake)vTaskDelay(pdMS_TO_TICKS(200));
  for(int i=0;i<received;){
   // After CONNECT the rest of the buffer already belongs to PPP.
   if(ppp_route){esp_netif_receive(ppp_netif,buffer+i,received-i,nullptr);break;}
   const char c=static_cast<char>(buffer[i++]);
   if(c=='\r'||c=='\n'){if(used){line[used]=0;used=0;modem.line(line);}}
   else if(used<sizeof(line)-1)line[used++]=c;
  }
  const bool up=lte_online;
  if(up!=was_up){was_up=up;modem.link(up);}
  else if(!up&&ppp_dead&&modem.state()==leaf::Modem::Linking)modem.link(false); // PPP gave up before it had an address.
  modem.tick(now_ms(),modem_sensed);
  modem_changing=modem.changing();lte_text=modem.name();
  if(modem.name()!=shown||modem.fault()!=fault){
   shown=modem.name();fault=modem.fault();
   ESP_LOGI(TAG,"LTE: %s (last fault: %s, failures in a row: %d, last switch-off %s)",shown,*fault?fault:"none",modem.fails(),modem.off_validated()?"confirmed":"not confirmed");
  }
 }
}
static void lte_start(){
 esp_netif_config_t config=ESP_NETIF_DEFAULT_PPP();
 ppp_netif=esp_netif_new(&config);assert(ppp_netif);
 ppp_driver.post_attach=ppp_post_attach;
 ESP_ERROR_CHECK(esp_netif_attach(ppp_netif,&ppp_driver));
 esp_netif_ppp_config_t events{};events.ppp_phase_event_enabled=true;events.ppp_error_event_enabled=true;
 ESP_ERROR_CHECK(esp_netif_ppp_set_params(ppp_netif,&events));
 if(strlen(LEAF_LTE_USER)>0)ESP_ERROR_CHECK(esp_netif_ppp_set_auth(ppp_netif,NETIF_PPP_AUTHTYPE_PAP,LEAF_LTE_USER,LEAF_LTE_PASSWORD));
 ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_PPP_GOT_IP,ppp_event,nullptr));
 ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_PPP_LOST_IP,ppp_event,nullptr));
 ESP_ERROR_CHECK(esp_event_handler_register(NETIF_PPP_STATUS,ESP_EVENT_ANY_ID,ppp_event,nullptr));
 // The crystal as clock source keeps 115200 baud steady while the CPU frequency is scaled.
 uart_config_t uart{};uart.baud_rate=115200;uart.data_bits=UART_DATA_8_BITS;uart.parity=UART_PARITY_DISABLE;
 uart.stop_bits=UART_STOP_BITS_1;uart.flow_ctrl=UART_HW_FLOWCTRL_DISABLE;uart.source_clk=UART_SCLK_XTAL;
 ESP_ERROR_CHECK(uart_driver_install(UART_NUM_1,4096,2048,0,nullptr,0));
 ESP_ERROR_CHECK(uart_param_config(UART_NUM_1,&uart));
 ESP_ERROR_CHECK(uart_set_pin(UART_NUM_1,MODEM_TX,MODEM_RX,UART_PIN_NO_CHANGE,UART_PIN_NO_CHANGE));
 ESP_ERROR_CHECK(esp_pm_lock_create(ESP_PM_NO_LIGHT_SLEEP,0,"modem",&modem_awake));
 xTaskCreate(modem_task,"leaf_modem",6144,nullptr,4,nullptr);
}
#endif
extern "C" void app_main(){
 // Standby before any network or ADC initialization. External R10 also holds standby at reset.
 gpio_set_level(STB,1);gpio_set_direction(STB,GPIO_MODE_OUTPUT);
#if LEAF_BOARD_REV_H
 // GPIO18 and GPIO19 come out of reset as the USB-Serial-JTAG pads. gpio_config() selects the GPIO
 // function, which releases them; the H sdkconfig also switches the USB block off at startup. Levels are
 // latched before the pins become outputs: the modem rail stays on, as its pull-up held it through the
 // reset, and PWRKEY stays released. DTR and RI stay inputs on their pull-ups: modem sleep is not in use,
 // and a DTR that never changes cannot end a data call.
 gpio_set_level(MODEM_PWR_EN,1);gpio_set_level(MODEM_PWRKEY,0);gpio_set_level(STATUS_LED,0);
 gpio_config_t outputs{};outputs.pin_bit_mask=BIT64(MODEM_PWR_EN)|BIT64(MODEM_PWRKEY)|BIT64(STATUS_LED);outputs.mode=GPIO_MODE_OUTPUT;
 ESP_ERROR_CHECK(gpio_config(&outputs));
 gpio_config_t inputs{};inputs.pin_bit_mask=BIT64(MODEM_DTR)|BIT64(MODEM_RI);inputs.mode=GPIO_MODE_INPUT;
 ESP_ERROR_CHECK(gpio_config(&inputs));
#endif
 auto err=nvs_flash_init();
 if(err==ESP_ERR_NVS_NO_FREE_PAGES||err==ESP_ERR_NVS_NEW_VERSION_FOUND){ESP_ERROR_CHECK(nvs_flash_erase());err=nvs_flash_init();}
 ESP_ERROR_CHECK(err);
 restart_uncertain=heat_mark_read(); // Shown by every build; the control task acts on it.
 esp_pm_config_t pm{};pm.max_freq_mhz=80;pm.min_freq_mhz=40;pm.light_sleep_enable=true;
 ESP_ERROR_CHECK(esp_pm_configure(&pm));
 adc_oneshot_unit_init_cfg_t unit{};unit.unit_id=ADC_UNIT_1;
 ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit,&adc));
 adc_oneshot_chan_cfg_t ch{};ch.atten=ADC_ATTEN_DB_6;ch.bitwidth=ADC_BITWIDTH_DEFAULT;
 ESP_ERROR_CHECK(adc_oneshot_config_channel(adc,ADC_CHANNEL_0,&ch));
 adc_cali_curve_fitting_config_t cal{};cal.unit_id=ADC_UNIT_1;cal.chan=ADC_CHANNEL_0;cal.atten=ADC_ATTEN_DB_6;cal.bitwidth=ADC_BITWIDTH_DEFAULT;
 if(adc_cali_create_scheme_curve_fitting(&cal,&calibration)!=ESP_OK){calibration=nullptr;ESP_LOGE(TAG,"ADC calibration unavailable: Heat on remains blocked");}
#if LEAF_BOARD_REV_H
 // The sense node reaches 2.06 V: 12 dB attenuation. Without calibration every reading is "unknown".
 adc_oneshot_chan_cfg_t sense{};sense.atten=ADC_ATTEN_DB_12;sense.bitwidth=ADC_BITWIDTH_DEFAULT;
 ESP_ERROR_CHECK(adc_oneshot_config_channel(adc,ADC_CHANNEL_3,&sense));
 adc_cali_curve_fitting_config_t sense_cal{};sense_cal.unit_id=ADC_UNIT_1;sense_cal.chan=ADC_CHANNEL_3;sense_cal.atten=ADC_ATTEN_DB_12;sense_cal.bitwidth=ADC_BITWIDTH_DEFAULT;
 if(adc_cali_create_scheme_curve_fitting(&sense_cal,&sense_calibration)!=ESP_OK){sense_calibration=nullptr;ESP_LOGE(TAG,"Supply-source ADC calibration unavailable: Heat on and LTE remain blocked");}
#endif
 requests=xQueueCreate(1,sizeof(Request));assert(requests);
#if LEAF_CAN_LISTEN_ONLY
 ESP_ERROR_CHECK(xTaskCreate(listen_task,"leaf_listen",4096,nullptr,5,nullptr)==pdPASS?ESP_OK:ESP_ERR_NO_MEM);
#else
 xTaskCreate(control_task,"leaf_control",4096,nullptr,5,nullptr);
#endif
 ESP_ERROR_CHECK(esp_netif_init());ESP_ERROR_CHECK(esp_event_loop_create_default());
 auto* sta=esp_netif_create_default_wifi_sta();ESP_ERROR_CHECK(esp_netif_set_hostname(sta,"leaf-heat"));
 esp_timer_create_args_t timer{};timer.callback=reconnect;timer.name="wifi_retry";ESP_ERROR_CHECK(esp_timer_create(&timer,&reconnect_timer));
 ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,wifi_event,nullptr));
 ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,wifi_event,nullptr));
 wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();ESP_ERROR_CHECK(esp_wifi_init(&init));
 ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
 wifi_config_t cfg{};
 static_assert(sizeof(LEAF_WIFI_SSID)<=sizeof(cfg.sta.ssid),"SSID too long");
 static_assert(sizeof(LEAF_WIFI_PASSWORD)<=sizeof(cfg.sta.password),"Wi-Fi password too long");
 strncpy(reinterpret_cast<char*>(cfg.sta.ssid),LEAF_WIFI_SSID,sizeof(cfg.sta.ssid));
 strncpy(reinterpret_cast<char*>(cfg.sta.password),LEAF_WIFI_PASSWORD,sizeof(cfg.sta.password));
 cfg.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
 ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA,&cfg));
 ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_MIN_MODEM));
 if(strlen(LEAF_WIFI_SSID)>0)ESP_ERROR_CHECK(esp_wifi_start());
 else ESP_LOGW(TAG,"Build with local settings.hpp to join home Wi-Fi; CAN is locked by default");
#if LEAF_BOARD_REV_H
 lte_start();
#endif
 httpd_config_t http=HTTPD_DEFAULT_CONFIG();http.lru_purge_enable=true;httpd_handle_t server;
#if LEAF_BOARD_REV_H
 http.open_fn=http_open;
#endif
 ESP_ERROR_CHECK(httpd_start(&server,&http));
 httpd_uri_t routes[]={{"/",HTTP_GET,home,nullptr},{"/api/status",HTTP_GET,status,nullptr},{"/api/v1/status",HTTP_GET,json_status,nullptr},{"/api/auth",HTTP_GET,auth_check,nullptr},{"/api/on",HTTP_POST,command,nullptr},{"/api/off",HTTP_POST,command,nullptr}};
 for(auto& route:routes)ESP_ERROR_CHECK(httpd_register_uri_handler(server,&route));
 static_assert(sizeof(LEAF_RELAY_URL)<160,"Relay URL too long");
 if(strlen(LEAF_RELAY_URL)>0&&strlen(LEAF_CONTROL_KEY)>=32)xTaskCreate(relay_task,"leaf_relay",8192,nullptr,4,nullptr);
 else if(strlen(LEAF_RELAY_URL)>0)ESP_LOGE(TAG,"Relay disabled: the control key must be at least 32 characters");
}

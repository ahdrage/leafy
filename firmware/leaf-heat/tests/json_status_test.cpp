#include "supply.hpp"
#include "telemetry.hpp"
#include <atomic>
#include <cstdio>
#include <string>
#include <cassert>
#include <iostream>
using esp_err_t=int;
constexpr int HTTPD_RESP_USE_STRLEN=-1;
#define LEAF_CAN_WRITE_ENABLED true
#define LEAF_TELEMETRY_ENABLED true
#define LEAF_BOARD_REV_H true
#define LEAF_BENCH_MODE false
#define portENTER_CRITICAL(x) ((void)(x))
#define portEXIT_CRITICAL(x) ((void)(x))
static leaf::BatteryTelemetry telemetry;
static int telemetry_mux;
static std::atomic<int> vpwr_mv{12180},last_error{0},telemetry_error{0},auto_off_seconds{-1};
static std::atomic<bool> busy{false},heat_requested{false},battery_valid{true},restart_uncertain{false};
static std::atomic<int> supply_source{static_cast<int>(leaf::Source::Car)};
static std::atomic<const char*> lte_text{"online"};
static uint64_t now_ms(){return 5000;}
struct httpd_req_t{bool auth=true;std::string status="200",body,type;};
static bool valid_control_key(httpd_req_t*r){return r->auth;}
static void httpd_resp_set_hdr(httpd_req_t*,const char*,const char*){}
static void httpd_resp_set_status(httpd_req_t*r,const char*s){r->status=s;}
static int httpd_resp_sendstr(httpd_req_t*r,const char*s){r->body=s;return 0;}
static void httpd_resp_set_type(httpd_req_t*r,const char*s){r->type=s;}
static int httpd_resp_send(httpd_req_t*r,const char*s,int){r->body=s;return 0;}
#include "json_status.inc"
int main(){
 httpd_req_t r;r.auth=false;json_status(&r);assert(r.status=="401 Unauthorized");assert(r.body.find("protectedSupplyMv")==std::string::npos);
 r={};json_status(&r);assert(r.type=="application/json");assert(r.body.find("\"socTenths\":null")!=std::string::npos);assert(r.body.find("\"protectedSupplyMv\":12180")!=std::string::npos);
 const uint8_t half[]={0x7d,0,0,0,0,0,0,0};telemetry.receive(0x55b,half,8,false,false,1000);json_status(&r);
 assert(r.body.find("\"socTenths\":500")!=std::string::npos);assert(r.body.find("\"socAgeMs\":4000")!=std::string::npos);
 assert(r.body.find("\"autoOffSeconds\":-1")!=std::string::npos); // No heat request: no timer.
 heat_requested=true;auto_off_seconds=873;last_error=259;json_status(&r);
 assert(r.body.find("\"heatRequested\":true,\"autoOffSeconds\":873,\"lastCommandError\":259")!=std::string::npos);
 auto_off_seconds=0;json_status(&r);assert(r.body.find("\"autoOffSeconds\":0")!=std::string::npos); // Timer ran out.
 // Rev H.4 additions sit at the end; every earlier key keeps its place and meaning.
 assert(r.body.find("\"telemetryError\":0,\"batteryValid\":true,\"supplySource\":\"car\",\"uncertainAfterRestart\":false,\"lte\":\"online\"}")!=std::string::npos);
 battery_valid=false;supply_source=static_cast<int>(leaf::Source::Usb);restart_uncertain=true;lte_text="rail_settle";vpwr_mv=0;json_status(&r);
 assert(r.body.find("\"protectedSupplyMv\":0,")!=std::string::npos);
 assert(r.body.find("\"batteryValid\":false,\"supplySource\":\"usb\",\"uncertainAfterRestart\":true,\"lte\":\"rail_settle\"}")!=std::string::npos);
 supply_source=static_cast<int>(leaf::Source::Unknown);json_status(&r);assert(r.body.find("\"supplySource\":\"unknown\"")!=std::string::npos);
 // The longest status: every number at its widest. It has to fit the 640-byte buffers with room to spare.
 vpwr_mv=100000;last_error=-2147483647;telemetry_error=-2147483647;auto_off_seconds=-2147483647;json_status(&r);
 assert(r.body.back()=='}');assert(r.body.size()<560);
 std::cout<<"PASS authenticated JSON status, unknown battery, timed SOC snapshot, Off countdown, supply source and restart flag\n";
}

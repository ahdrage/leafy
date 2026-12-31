// Leaf wake/climate protocol derived from OVMS revision 85074a0ae7a983b308c6e2e081185492527ee073.
// Original authors and MIT terms: ../OVMS-NOTICE.txt; project provenance: ../../../CREDITS.md.
#pragma once
#include <cstdint>
#include <functional>
#include <string>
namespace leaf {
struct Frame { uint32_t id; uint8_t size; uint8_t data[8]{}; };
class Retry {
 uint32_t delay_=1000;
 public:
 uint32_t next_ms(){auto result=delay_;delay_=delay_<16000?delay_*2:30000;return result;}
 void connected(){delay_=1000;}
};
// Single-owner command sequencer. A reboot creates an idle object, never an On queue.
class Control {
 std::function<bool(const Frame&)> send_;
 bool active_=false,on_=false,heat_=false,enabled_=false;
 // attempted_: the last request() passed its checks and tried the bus. aborted_: the last admitted
 // sequence stopped before its end (a frame was not sent, or a deadline was missed).
 bool attempted_=false,aborted_=false;
 int sent_=0;
 uint64_t due_=0,finish_=0,off_due_=0;
 bool frame(uint32_t id,uint8_t size,uint8_t byte=0){Frame f{id,size,{byte}};return send_(f);}
 public:
 explicit Control(std::function<bool(const Frame&)> send):send_(send){}
 bool request(bool on,uint64_t now,bool enabled,bool battery_ok){
  attempted_=false;
  if(!enabled||(on&&(!battery_ok||active_)))return false;
  // An Off that is already going out is left to finish: a second tap would only start its 24 frames again. Not when it has missed its deadline, because tick() abandons it then.
  if(!on&&active_&&!on_&&now<=due_+250){attempted_=true;return true;}
  active_=false;on_=on;enabled_=enabled;sent_=0;finish_=0;attempted_=true;aborted_=false;
  // On may have reached the car even if a later TX fails: keep the local Off timer.
  if(on){heat_=true;off_due_=now+900000;}
  if(!frame(0x679,1)||!frame(0x5c0,8)){aborted_=true;return false;}
  active_=true;due_=now+100;return true;
 }
 void tick(uint64_t now){
  // An Off that is already running comes first. If it fails, the timer still has its own attempt.
  if(heat_&&off_due_&&now>=off_due_&&!switching_off()){off_due_=0;request(false,now,enabled_,false);}
  if(!active_||now<due_)return;
  // Missing a timing deadline abandons the command, never catches up in a burst.
  if(now>due_+250){active_=false;aborted_=true;return;}
  if(sent_<24){
   if(!frame(0x56e,1,on_?0x4e:0x56)){active_=false;aborted_=true;return;}
   ++sent_;
   if(on_&&sent_==23)finish_=now+1000;
   if(sent_==24){
    if(!on_){active_=false;heat_=false;off_due_=0;}
    else due_=finish_;
   }else due_=now+100;
  }else{frame(0x56e,1,0x46);active_=false;}
 }
 // After a restart that found the heat mark in flash: the heater may be running, and the 15-minute
 // timer went with the power. The request is shown as standing, and the timer makes the one Off
 // attempt it owed after delay_ms. Nothing is sent here; a request that already stands is left alone.
 void resume_uncertain(uint64_t now,uint32_t delay_ms){
  if(active_||heat_)return;
  heat_=true;enabled_=true;off_due_=now+delay_ms;
 }
 // Display the existing deadline; reading it never changes or re-arms the timer.
 int auto_off_seconds(uint64_t now) const{
  if(!heat_)return -1;
  return off_due_>now?static_cast<int>((off_due_-now+999)/1000):0;
 }
 bool busy() const{return active_;}
 bool heating_requested() const{return heat_;}
 bool switching_off() const{return active_&&!on_;}
 // For reporting only: neither value changes what is sent.
 bool attempted() const{return attempted_;}
 bool aborted() const{return aborted_;}
};
// A relayed On carries the time it had left when the server handed it out (ttl_ms) and how long the
// server had held this poll by then (held_ms). The board has no trusted clock. It only knows how long
// its own poll took (round_trip_ms). Whatever part of that was not the server's hold may have passed
// after the hand-out, so all of it counts against the time left. One sixteenth is added because the
// board's clock can run slow in light sleep. Returns the milliseconds left, or -1 when the On must be
// refused: no expiry supplied, too old, or timing that does not add up. Off is never passed through here.
inline int64_t relay_on_budget_ms(bool has_expiry,int64_t ttl_ms,int64_t held_ms,uint64_t round_trip_ms){
 if(!has_expiry||ttl_ms<=0||held_ms<0||round_trip_ms>600000)return -1;
 if(ttl_ms>10000)ttl_ms=10000; // The server's own limit; a larger figure is not believed.
 const int64_t measured=static_cast<int64_t>(round_trip_ms+round_trip_ms/16);
 if(measured<held_ms)return -1; // A poll cannot have been held longer than it took: do not guess.
 const int64_t left=ttl_ms-(measured-held_ms);
 return left>0?left:-1;
}
inline bool authorized(const std::string &provided,const std::string &expected){
 if(expected.size()<12||provided.size()!=expected.size())return false;
 unsigned diff=0;for(size_t i=0;i<expected.size();++i)diff|=provided[i]^expected[i];return diff==0;
}
}

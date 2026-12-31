// SIM7670G power, attach and recovery sequence for Rev H.
// Pure logic: the port functions do the I/O, so the host tests run the whole sequence without a
// modem. The AT strings and timings follow SIMCom's published sequence and limits for this module
// family. The README (Rev H) says which parts have run on a board.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <string>
namespace leaf {
struct ModemPort {
 std::function<void(bool)> rail;        // MODEM_PWR_EN: the load switch that feeds the modem.
 std::function<void(bool)> pwrkey;      // true = PWRKEY held low ("pressed").
 std::function<void(const char*)> send; // Bytes to the modem's UART, exactly as given.
 std::function<void(bool)> data;        // true: start PPP on the UART. false: ask PPP to close.
 std::function<bool()> idle;            // PPP has closed completely; the UART carries AT text again.
};
struct ModemTiming {
 uint32_t rail_settle_ms=500;   // Load switch on -> first use.
 uint32_t key_on_ms=200;        // PWRKEY low to switch on (module needs 50 ms or more).
 uint32_t key_off_ms=3000;      // PWRKEY low to switch off (module needs 2.5 s or more).
 uint32_t boot_ms=20000;        // Longest wait for the 1.8 V output after the on-pulse.
 uint32_t boot_blind_ms=8000;   // Wait used instead when the 1.8 V reading is not available.
 uint32_t at_interval_ms=1000;
 uint32_t sync_ms=20000;        // Longest wait for the first OK after boot.
 uint32_t guard_ms=1200;        // Silence before and after "+++".
 uint32_t command_ms=6000;      // Longest wait for an answer (SIMCom: 5 s) before a command is sent again.
 uint32_t hangup_ms=55000;      // The same for ATH (SIMCom: 50 s), which is sent once.
 uint32_t sim_ms=30000;         // A restart during a data call: the first answer has taken 12 s on a board.
 uint32_t register_ms=180000;
 uint32_t poll_ms=2000;
 uint32_t dial_ms=55000;        // SIMCom allows the module 50 s to answer the dial command.
 uint32_t link_ms=30000;        // CONNECT -> IP address.
 uint32_t stable_ms=120000;     // Online this long: earlier failures are forgotten.
 uint32_t close_ms=20000;       // Longest wait for PPP to close (two terminate requests, 6 s each).
 uint32_t off_wait_ms=12000;    // Longest wait for the 1.8 V output to drop after the off-pulse.
 uint32_t rail_off_ms=2000;
 uint32_t backoff_ms=5000;      // Doubles with every failure in a row...
 uint32_t backoff_max_ms=300000;// ...up to this.
 int probe_tries=3,command_tries=3;
 int soft_tries=3;              // Every third failure in a row ends in a full power cycle.
 int power_ups_per_hour=4;      // Load switch on at most this often in any hour (at most 8).
};
class Modem {
 public:
 enum State:uint8_t{Start,Down,RailSettle,Probe,Escape,KeyOn,Boot,Sync,Setup,Sim,Register,Dial,Linking,Online,Backoff,Closing,KeyOff,OffWait,RailOff};
 Modem(ModemPort port,const char* apn,ModemTiming timing=ModemTiming()):port_(port),t_(timing),apn_(apn?apn:""){}
 // Policy input. false: switch the modem off in the proper order and keep it off. urgent: the supply is about
 // to go, so a modem whose state is not known is not asked first.
 void allow(bool run,bool urgent=false){run_=run;urgent_=urgent;}
 // One response line from the modem while the UART carries AT text.
 void line(const char* s){
  const bool ok=!strcmp(s,"OK");
  const bool error=!strcmp(s,"ERROR")||!strncmp(s,"+CME ERROR",10)||!strcmp(s,"NO CARRIER")||!strcmp(s,"BUSY")||!strcmp(s,"NO DIALTONE");
  switch(state_){
   case Probe:case Sync:if(ok){alive_=true;step_=0;if(!asking_)enter(Setup);}break;
   case Setup:
    if(ok||(error&&optional_)){++step_;tries_=0;awaiting_=false;}
    else if(error)awaiting_=false; // Sent again, up to command_tries times.
    break;
   case Sim:
    if(!strncmp(s,"+CPIN: READY",12))flag_=true;
    else if(ok&&flag_)enter(Register);
    else if(ok||error)answered();
    break;
   case Register:
    if(!strncmp(s,"+CEREG:",7)){
     // "+CEREG: <n>,<stat>" answers the query; a bare "+CEREG: <stat>" is the unsolicited form.
     const char* comma=strchr(s,',');const int stat=atoi(comma?comma+1:s+7);
     flag_=stat==1||stat==5; // Registered: home network or roaming.
    }else if(ok&&flag_)enter(Dial);
    else if(ok||error)answered();
    break;
   case Dial:
    if(!strncmp(s,"CONNECT",7)){port_.data(true);enter(Linking);}
    else if(error)fail("dial");
    break;
   default:break;
  }
 }
 // PPP got an address (true) or lost the link (false).
 void link(bool up){
  if(up&&state_==Linking)enter(Online);
  else if(!up&&state_==Online)fail("link_lost");
  else if(!up&&state_==Linking)fail("ppp");
 }
 // sensed: the modem's 1.8 V output. 1 = on, 0 = off, -1 = no valid reading.
 void tick(uint64_t now,int sensed){
  now_=now;sensed_=sensed;
  if(!run_&&state_!=Down&&!going_down())power_down(false);
  // Switching off, and asking first whether the modem runs. It answers, the reading comes back, or time runs out.
  if(asking_&&(alive_||sensed_>=0||urgent_)){if(sensed_!=0&&(alive_||sensed_==1))press_off();else cut(sensed_==0);}
  switch(state_){
   case Start:bring_up();break; // Out of reset the load switch is on, and the modem may still be running.
   case Down:
    if(run_&&now_>=not_before_&&power_up_permitted()){
     ups_[up_next_]=now_;up_used_[up_next_]=true;up_next_=(up_next_+1)%kUps;
     port_.rail(true);enter(RailSettle);
    }
    break;
   case RailSettle:if(elapsed(t_.rail_settle_ms))bring_up();break;
   case Probe:
    if(now_<next_)break;
    if(tries_<t_.probe_tries){port_.send("AT\r");++tries_;next_=now_+t_.at_interval_ms;break;}
    // No answer. A modem left in data mode by a restart of the MCU answers only after the escape sequence.
    if(!escaped_){escaped_=true;enter(Escape);}
    else if(asking_)cut(false); // Off, as far as can be told. No pulse: it would start a modem that is off.
    else if(sensed_==1||keyed_)fail("mute");
    else press_on();
    break;
   case Escape:
    if(!flag_){if(elapsed(t_.guard_ms)){port_.send("+++");flag_=true;next_=now_+t_.guard_ms;}}
    else if(now_>=next_)enter(Probe);
    break;
   case KeyOn:if(elapsed(t_.key_on_ms)){key(false);enter(Boot);}break;
   case Boot:
    if(sensed_==1||(sensed_<0&&elapsed(t_.boot_blind_ms)))enter(Sync);
    else if(elapsed(t_.boot_ms))fail("no_power_on");
    break;
   case Sync:
    if(elapsed(t_.sync_ms))fail("no_at");
    else if(now_>=next_){port_.send("AT\r");next_=now_+t_.at_interval_ms;}
    break;
   case Setup:
    if(awaiting_){if(now_>=next_)awaiting_=false;break;}
    if(!setup_command(step_)){enter(Sim);break;}
    if(tries_>=t_.command_tries){
     if(!optional_){fail("setup");break;}
     ++step_;tries_=0;break; // A step the sequence can do without.
    }
    if(once_)tries_=t_.command_tries;else ++tries_;
    port_.send(command_);awaiting_=true;next_=now_+(once_?t_.hangup_ms:t_.command_ms);
    break;
   case Sim:
    if(elapsed(t_.sim_ms))fail("sim");
    else if(now_>=next_){flag_=false;port_.send("AT+CPIN?\r");next_=now_+t_.command_ms;}
    break;
   case Register:
    if(elapsed(t_.register_ms))fail("no_network");
    else if(now_>=next_){port_.send("AT+CEREG?\r");next_=now_+t_.command_ms;}
    break;
   case Dial:
    if(!awaiting_){port_.send("ATD*99#\r");awaiting_=true;}
    else if(elapsed(t_.dial_ms))fail("dial");
    break;
   case Linking:if(elapsed(t_.link_ms))fail("ppp");break;
   case Online:if(fails_&&elapsed(t_.stable_ms))fails_=0;break;
   case Backoff:if(now_>=next_)bring_up();break;
   case Closing:
    if(!port_.idle()&&!elapsed(t_.close_ms))break;
    if(!off_){enter(Backoff);next_=now_+backoff();break;}
    // Off: the off-pulse only when the modem is on, or may be. Pulsing a modem that is off would start it.
    if(sensed_==0)cut(true);
    else if(sensed_>0||alive_)press_off();
    // No reading, and it has not answered yet: ask, because a cut under a running modem can damage its flash.
    // Not in a power cycle after failures (it has been asked), and not when the supply is about to go.
    else if(restart_||urgent_)cut(false);
    else{asking_=true;escaped_=false;enter(Probe);}
    break;
   case KeyOff:if(elapsed(t_.key_off_ms)){key(false);enter(OffWait);}break;
   case OffWait:
    if(sensed_==0)cut(true);
    else if(elapsed(t_.off_wait_ms))cut(false); // Never confirmed off: reported, then cut anyway.
    break;
   case RailOff:
    if(elapsed(t_.rail_off_ms)){alive_=false;not_before_=restart_?now_+backoff():now_;enter(Down);}
    break;
  }
 }
 State state() const{return state_;}
 const char* name() const{
  static const char* const names[]={"start","down","rail_settle","probe","escape","key_on","boot","sync","setup","sim","register","dial","linking","online","backoff","closing","key_off","off_wait","rail_off"};
  return names[state_];
 }
 const char* fault() const{return fault_;}        // The last failure, "" if none.
 int fails() const{return fails_;}                // Failures in a row.
 bool off_validated() const{return off_validated_;} // The last switch-off saw the 1.8 V output drop before the rail was cut.
 bool powered() const{return state_!=Down;}       // The modem or its rail is in use: keep the UART awake.
 bool changing() const{return state_==Start||state_==KeyOn||state_==Boot||state_==Closing||state_==KeyOff||state_==OffWait;}
 private:
 static constexpr int kUps=8;
 ModemPort port_;ModemTiming t_;std::string apn_;
 State state_=Start;
 uint64_t now_=0,since_=0,next_=0,not_before_=0,ups_[kUps]{};
 bool up_used_[kUps]{};
 int sensed_=-1,tries_=0,step_=0,fails_=0,up_next_=0;
 bool run_=false,off_=false,restart_=false,alive_=false,escaped_=false,keyed_=false,flag_=false,awaiting_=false,optional_=false,key_down_=false,off_validated_=false,
  urgent_=false,asking_=false,once_=false;
 const char* fault_="";
 char command_[96]{};
 bool elapsed(uint32_t ms) const{return now_-since_>=ms;}
 void enter(State s){state_=s;since_=now_;next_=now_;tries_=0;flag_=false;awaiting_=false;}
 void key(bool down){if(key_down_!=down){key_down_=down;port_.pwrkey(down);}}
 // The answer is complete: ask again after the normal pause.
 void answered(){next_=now_+t_.poll_ms;}
 void press_off(){asking_=false;key(true);enter(KeyOff);}
 void cut(bool validated){asking_=false;off_validated_=validated;port_.rail(false);enter(RailOff);}
 bool going_down() const{return asking_||(state_==Closing&&off_&&!restart_)||state_==KeyOff||state_==OffWait||state_==RailOff;}
 uint32_t backoff() const{
  uint64_t delay=t_.backoff_ms;
  for(int i=1;i<fails_&&delay<t_.backoff_max_ms;i++)delay*=2;
  return static_cast<uint32_t>(delay<t_.backoff_max_ms?delay:t_.backoff_max_ms);
 }
 bool power_up_permitted() const{
  const int limit=t_.power_ups_per_hour<kUps?t_.power_ups_per_hour:kUps;
  int recent=0;
  for(int i=0;i<kUps;i++)if(up_used_[i]&&now_-ups_[i]<3600000)++recent;
  return recent<limit;
 }
 // The rail is on. A modem that is off gets the on-pulse; one that is on, or may be, is asked first.
 void bring_up(){
  escaped_=false;keyed_=false;
  if(sensed_==0)press_on();else enter(Probe);
 }
 void press_on(){keyed_=true;alive_=false;key(true);enter(KeyOn);}
 bool setup_command(int step){
  // Echo off. After an escape from data mode: hang up the old data call (the sequence goes on if the
  // modem refuses). Then the data APN, when one is configured.
  optional_=once_=false;
  if(step==0){snprintf(command_,sizeof(command_),"ATE0\r");return true;}
  if(step==1&&escaped_){optional_=once_=true;snprintf(command_,sizeof(command_),"ATH\r");return true;}
  if(step<=2&&!apn_.empty()){step_=2;snprintf(command_,sizeof(command_),"AT+CGDCONT=1,\"IP\",\"%s\"\r",apn_.c_str());return true;}
  return false;
 }
 void close(bool off){off_=off;key(false);port_.data(false);enter(Closing);}
 void power_down(bool restart){restart_=restart;close(true);}
 void fail(const char* why){
  fault_=why;++fails_;
  if(t_.soft_tries>0&&fails_%t_.soft_tries==0)power_down(true); // Full power cycle, limited per hour in Down.
  else close(false);                                            // Back off, then ask the modem again.
 }
};
}

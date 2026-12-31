// Where the board's power comes from, and whether the 12 V reading can be trusted.
// No ESP-IDF in this file: the host tests compile it as it is.
#pragma once
#include <cstdint>
namespace leaf {
// One ADC result. A failed conversion is "unknown". It is never passed on as a low voltage,
// and a low voltage is never taken to mean USB power.
struct Reading { bool ok; int mv; };

enum class Source : uint8_t { Unknown, Car, Usb };

// Rev H.4, GPIO3. The power multiplexer's status output and the modem's 1.8 V output are mixed
// into one node with four nominal levels:
//   0.00 V  USB, modem off        0.62 V  car supply, modem off
//   1.48 V  USB, modem on         2.06 V  car supply, modem on
// A node that is shorted or floats low reads as "USB, modem off": On locked and the modem left off.
struct Sense {
 bool valid; Source source; bool modem_on;
 bool operator==(const Sense& o) const{return valid==o.valid&&source==o.source&&modem_on==o.modem_on;}
};
inline Sense decode_sense(int mv){
 if(mv<0||mv>2400)return {false,Source::Unknown,false}; // Failed conversion, or above anything the network can produce.
 if(mv<310)return {true,Source::Usb,false};
 if(mv<1050)return {true,Source::Car,false};
 if(mv<1770)return {true,Source::Usb,true};
 return {true,Source::Car,true};
}
// The node passes through the levels in between when the modem or the multiplexer switches, so a
// state counts only after three readings in a row agree. Until then the previous state stands.
class SenseFilter {
 Sense stable_{false,Source::Unknown,false},last_{false,Source::Unknown,false};
 int run_=0;
 public:
 static constexpr int kAgree=3;
 void sample(int mv){
  const Sense s=decode_sense(mv);
  if(s==last_){if(run_<kAgree)++run_;}else{last_=s;run_=1;}
  if(run_>=kAgree)stable_=last_;
 }
 const Sense& stable() const{return stable_;}
 bool settled() const{return run_>=kAgree;}
 // The newest reading names the same source as the filtered state. The modem's part of the node may be moving.
 bool source_agrees() const{return last_.valid&&stable_.valid&&last_.source==stable_.source;}
};
// Why an On may not start because of the supply, as a short code; nullptr when the supply does not
// object. `indicated` is false on Rev G, which has nothing to read: there the 12 V limit alone
// decides, exactly as before, and nothing is guessed from a low reading.
inline const char* on_block(Source source,bool indicated,bool bench){
 if(bench)return "bench_mode";
 if(!indicated)return nullptr;
 if(source==Source::Usb)return "usb_power";
 if(source==Source::Unknown)return "supply_unknown";
 return nullptr;
}
// Fixed texts without quotes or backslashes: they are placed inside JSON as they are.
inline const char* on_block_text(const char* why){
 if(!why)return "";
 if(why[0]=='u')return "Leafy is running on USB power. Heat on is locked until the car supply is present.";
 if(why[0]=='b')return "Bench mode: CAN is locked.";
 return "Leafy cannot tell where its power comes from. Heat on is locked.";
}
inline const char* source_name(Source source,bool indicated,bool bench){
 if(bench)return "bench";
 if(!indicated)return "not_indicated";
 return source==Source::Car?"car":source==Source::Usb?"usb":"unknown";
}
// May the modem run? On the car supply unless that supply is about to go. On USB only when the build
// says the port can feed it (a plain USB port may give 500 mA). With no valid reading the previous
// answer stands; before the first valid reading that is "no".
inline bool lte_allowed(Source source,bool supply_critical,bool lte_on_usb,bool previous){
 if(source==Source::Car)return !supply_critical;
 if(source==Source::Usb)return lte_on_usb;
 return previous;
}
}

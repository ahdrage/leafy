// Known Wi-Fi networks in order of preference, and which one to use. No ESP-IDF: tested on a PC.
#pragma once
#include <cstdint>
#include <cstring>
namespace leaf {
struct WifiNetwork{char ssid[33];char password[65];};

// Stored as one block in NVS. Changing the layout means a new VERSION.
struct WifiList{
 static constexpr uint8_t VERSION=1;
 static constexpr unsigned STORED_MAX=8;           // from the list on the PC
 static constexpr unsigned CAPACITY=STORED_MAX+1;  // plus the network in settings.hpp
 uint8_t version=VERSION,count=0;
 WifiNetwork items[CAPACITY]{};

 int find(const char* ssid) const{
  for(unsigned i=0;i<count;i++)if(!strcmp(items[i].ssid,ssid))return static_cast<int>(i);
  return -1;
 }
 // Appends with the lowest preference. Returns what is wrong, or nullptr when added.
 const char* add(const char* ssid,const char* password,unsigned limit=STORED_MAX){
  if(!ssid||!password)return "each network needs an ssid and a password";
  const size_t name=strlen(ssid),secret=strlen(password);
  if(name<1||name>32)return "an ssid must be 1 to 32 bytes";
  // Open networks are left out on purpose: the control key travels unencrypted inside the network.
  if(secret<8||secret>64)return "a password must be 8 to 64 characters";
  if(find(ssid)>=0)return "the same ssid is listed twice";
  if(count>=limit||count>=CAPACITY)return "too many networks";
  memcpy(items[count].ssid,ssid,name+1);memcpy(items[count].password,password,secret+1);
  ++count;return nullptr;
 }
 // The network built into the firmware goes last. It may repeat an ssid with another password, so that
 // a typing mistake in the list does not lock the board out.
 void add_built_in(const char* ssid,const char* password){
  const int same=find(ssid);
  if(same>=0&&!strcmp(items[same].password,password))return;
  WifiList one;
  if(one.add(ssid,password)||count>=CAPACITY)return;
  items[count++]=one.items[0];
 }
 // For a block read back from flash.
 bool valid() const{
  if(version!=VERSION||count>CAPACITY)return false;
  for(unsigned i=0;i<count;i++)
   if(!items[i].ssid[0]||!memchr(items[i].ssid,0,sizeof(items[i].ssid))||!memchr(items[i].password,0,sizeof(items[i].password)))return false;
  return true;
 }
};

// Chooses by order, not by signal. A network that fails is set aside for a while, so that a wrong
// password at the top does not keep the others from being used.
class WifiPicker{
 uint8_t fails_[WifiList::CAPACITY]{};
 uint64_t blocked_until_[WifiList::CAPACITY]{};
 unsigned blind_=0;
 public:
 static constexpr int8_t NOT_SEEN=-128;
 static constexpr int8_t SWITCH_RSSI=-75; // moving to a preferred network must be worth it
 void reset(){*this=WifiPicker{};}
 void worked(int i){fails_[i]=0;blocked_until_[i]=0;}
 // Set aside for 1, 2, 4, 8, then 15 minutes.
 void failed(int i,uint64_t now){
  if(fails_[i]<5)++fails_[i];
  blocked_until_[i]=now+(fails_[i]<5?60000ull<<(fails_[i]-1):900000ull);
 }
 // rssi[i] is the strongest signal seen for network i, or NOT_SEEN. Returns -1 only for an empty list.
 int pick(const WifiList& list,const int8_t* rssi,uint64_t now){
  int soonest=-1;
  for(int i=0;i<list.count;i++){
   if(rssi[i]==NOT_SEEN)continue;
   if(now>=blocked_until_[i])return i;
   if(soonest<0||blocked_until_[i]<blocked_until_[soonest])soonest=i;
  }
  if(soonest>=0||!list.count)return soonest;
  return static_cast<int>(blind_++%list.count); // nothing seen: one may be hidden, so try them in turn
 }
 // While connected to `current`: a preferred network worth moving to, or -1. One that has failed three
 // times in a row is not worth leaving a working network for; it is still tried when that one is lost.
 int better(const WifiList& list,const int8_t* rssi,int current,uint64_t now) const{
  for(int i=0;i<current&&i<list.count;i++)
   if(rssi[i]!=NOT_SEEN&&rssi[i]>=SWITCH_RSSI&&fails_[i]<3&&strcmp(list.items[i].ssid,list.items[current].ssid)&&now>=blocked_until_[i])return i;
  return -1;
 }
};
}

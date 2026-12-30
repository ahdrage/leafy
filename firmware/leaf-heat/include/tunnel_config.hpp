// The WireGuard settings, checked before they are stored. No ESP-IDF here, so it is tested on a PC.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
namespace leaf {
struct Tunnel{
 static constexpr uint32_t VERSION=1;
 static constexpr unsigned MAX_ALLOWED=4;
 struct Range{char ip[16],mask[16];};
 uint32_t version=VERSION;
 char private_key[45]{},public_key[45]{},preshared_key[45]{};
 Range address{};
 char endpoint[64]{};
 uint16_t port=0,keepalive=0;
 uint32_t allowed_count=0;
 Range allowed[MAX_ALLOWED]{};

 bool configured() const{return private_key[0]!=0;}

 // 32 bytes in base64: 43 characters, the last with two spare bits that must be zero, and one '='.
 static bool key_ok(const char* key){
  static const char ALPHABET[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  if(!key||strlen(key)!=44||key[43]!='=')return false;
  for(int i=0;i<43;i++)if(!strchr(ALPHABET,key[i]))return false;
  return (strchr(ALPHABET,key[42])-ALPHABET)%4==0;
 }
 // "10.0.0.7/24". Without a slash it is one address.
 static bool range(const char* text,Range& out){
  if(!text)return false;
  unsigned part[4],bits=32;const char* at=text;
  for(int i=0;i<4;i++){
   if(!number(at,255,part[i]))return false;
   if(i<3&&*at++!='.')return false;
  }
  if(*at=='/'){++at;if(!number(at,32,bits))return false;}
  if(*at)return false;
  const uint32_t mask=bits?0xffffffffu<<(32-bits):0;
  snprintf(out.ip,sizeof(out.ip),"%u.%u.%u.%u",part[0]&255,part[1]&255,part[2]&255,part[3]&255);
  snprintf(out.mask,sizeof(out.mask),"%u.%u.%u.%u",static_cast<unsigned>(mask>>24),static_cast<unsigned>(mask>>16&255),
   static_cast<unsigned>(mask>>8&255),static_cast<unsigned>(mask&255));
  return true;
 }
 // Each returns nullptr, or what is wrong.
 const char* set_keys(const char* own,const char* server,const char* shared){
  if(!key_ok(own))return "private_key is not a WireGuard key";
  if(!key_ok(server))return "public_key is not a WireGuard key";
  if(shared&&shared[0]&&!key_ok(shared))return "preshared_key is not a WireGuard key";
  strcpy(private_key,own);strcpy(public_key,server);strcpy(preshared_key,shared?shared:"");
  return nullptr;
 }
 const char* set_address(const char* text){
  return range(text,address)&&strcmp(address.ip,"0.0.0.0")?nullptr:"address must look like 10.0.0.7/24";
 }
 const char* set_endpoint(const char* text){
  static const char* const PROBLEM="endpoint must look like vpn.example.com:51820";
  const char* colon=text?strrchr(text,':'):nullptr;
  if(!colon||colon==text||static_cast<size_t>(colon-text)>=sizeof(endpoint))return PROBLEM;
  for(const char* c=text;c<colon;c++)
   if(!((*c>='a'&&*c<='z')||(*c>='A'&&*c<='Z')||(*c>='0'&&*c<='9')||*c=='.'||*c=='-'))return PROBLEM;
  const char* at=colon+1;unsigned value;
  if(!number(at,65535,value)||*at||!value)return PROBLEM;
  memcpy(endpoint,text,colon-text);endpoint[colon-text]=0;port=static_cast<uint16_t>(value);
  return nullptr;
 }
 const char* add_allowed(const char* text){
  if(allowed_count>=MAX_ALLOWED)return "at most 4 allowed_ips";
  if(!range(text,allowed[allowed_count]))return "allowed_ips must look like 10.0.0.0/24";
  ++allowed_count;return nullptr;
 }
 const char* set_keepalive(double seconds){
  if(!(seconds>=0&&seconds<=65535)||seconds!=static_cast<uint16_t>(seconds))return "persistent_keepalive must be 0 to 65535 seconds";
  keepalive=static_cast<uint16_t>(seconds);return nullptr;
 }
 // For a block read back from flash.
 bool valid() const{
  if(version!=VERSION||allowed_count>MAX_ALLOWED)return false;
  if(!configured())return true;
  if(!key_ok(ended(private_key))||!key_ok(ended(public_key))||(preshared_key[0]&&!key_ok(ended(preshared_key))))return false;
  if(!ended(address.ip)||!ended(address.mask)||!ended(endpoint)||!endpoint[0]||!port||!allowed_count)return false;
  for(unsigned i=0;i<allowed_count;i++)if(!ended(allowed[i].ip)||!ended(allowed[i].mask))return false;
  return true;
 }
private:
 template<size_t N> static const char* ended(const char(&text)[N]){return memchr(text,0,N)?text:nullptr;}
 static bool number(const char*& at,unsigned max,unsigned& out){
  int digits=0;out=0;
  while(*at>='0'&&*at<='9'){out=out*10+(*at++-'0');if(++digits>5)return false;}
  return digits&&out<=max;
 }
};
}

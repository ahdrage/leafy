#include "tunnel_config.hpp"
#include <iostream>
#include <stdexcept>
#include <string>
#define CHECK(x) do{if(!(x))throw std::runtime_error(std::string("line ")+std::to_string(__LINE__)+": " #x);}while(0)
using leaf::Tunnel;
// Made-up keys: the right form, not in use anywhere.
static const char A[]="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",B[]="BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBA=";
static Tunnel good(){
 Tunnel t;CHECK(!t.set_keys(A,B,""));CHECK(!t.set_address("10.0.0.7/24"));CHECK(!t.set_endpoint("vpn.example.com:51820"));
 CHECK(!t.add_allowed("10.0.0.0/24"));CHECK(!t.set_keepalive(25));return t;
}
int main(){try{
 CHECK(strlen(A)==44&&strlen(B)==44);
 {
  const auto t=good();CHECK(t.valid()&&t.configured());
  CHECK(!strcmp(t.address.ip,"10.0.0.7")&&!strcmp(t.address.mask,"255.255.255.0"));
  CHECK(!strcmp(t.endpoint,"vpn.example.com")&&t.port==51820&&t.keepalive==25);
  CHECK(Tunnel{}.valid()&&!Tunnel{}.configured());
  std::cout<<"PASS a complete tunnel is accepted, and no tunnel is valid too\n";
 }
 {
  Tunnel t;
  for(const char* key:{"","short","the server's public key","AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB=","AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA","AAAAAAAAAAAAAAAAAAAAA AAAAAAAAAAAAAAAAAAAAA="})
   CHECK(t.set_keys(key,B,"")&&t.set_keys(A,key,"")&&(!key[0]||t.set_keys(A,B,key)));
  CHECK(t.set_keys(nullptr,B,"")&&t.set_keys(A,nullptr,"")&&!t.configured());CHECK(!t.set_keys(A,B,nullptr)&&!t.set_keys(A,B,B));
  for(const char* a:{"","10.0.0","10.0.0.256/24","10.0.0.7/33","10.0.0.7/","10.0.0.7/24x","10.0.0.7.1","a.b.c.d","0.0.0.0/0","fd00::1/64","10.0.0.000007"})CHECK(t.set_address(a));
  CHECK(t.set_address(nullptr));
  for(const char* e:{"","vpn.example.com","vpn.example.com:","vpn.example.com:0","vpn.example.com:65536",":51820","[fd00::1]:51820","a b:1","https://x:1","x:12a"})CHECK(t.set_endpoint(e));
  CHECK(t.set_endpoint(nullptr)&&t.set_endpoint((std::string(64,'a')+":1").c_str())&&!t.set_endpoint((std::string(63,'a')+":1").c_str()));
  CHECK(t.set_keepalive(-1)&&t.set_keepalive(65536)&&t.set_keepalive(2.5)&&!t.set_keepalive(0));
  std::cout<<"PASS wrong keys, addresses, endpoints and intervals are refused\n";
 }
 {
  Tunnel t;CHECK(!t.add_allowed("0.0.0.0/0")&&!strcmp(t.allowed[0].mask,"0.0.0.0"));
  CHECK(!t.add_allowed("10.1.2.3")&&!strcmp(t.allowed[1].mask,"255.255.255.255"));
  CHECK(!t.add_allowed("172.16.0.0/12")&&!strcmp(t.allowed[2].mask,"255.240.0.0"));
  CHECK(t.add_allowed("nonsense")&&t.allowed_count==3);CHECK(!t.add_allowed("10.0.0.0/31")&&t.add_allowed("10.0.0.0/24"));
  std::cout<<"PASS address ranges are converted correctly and limited to four\n";
 }
 {
  auto t=good();t.version=9;CHECK(!t.valid());t=good();t.allowed_count=5;CHECK(!t.valid());t=good();t.allowed_count=0;CHECK(!t.valid());
  t=good();t.public_key[3]=0;CHECK(!t.valid());t=good();memset(t.private_key,'A',sizeof(t.private_key));CHECK(!t.valid());
  t=good();memset(t.endpoint,'a',sizeof(t.endpoint));CHECK(!t.valid());t=good();memset(t.allowed[0].mask,'1',16);CHECK(!t.valid());
  std::cout<<"PASS damaged storage is recognised\n";
 }
 return 0;
}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}

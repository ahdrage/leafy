#include "can_log.hpp"
#include <iostream>
#include <stdexcept>
#include <string>
#define CHECK(x) do{if(!(x))throw std::runtime_error(std::string("line ")+std::to_string(__LINE__)+": " #x);}while(0)
using leaf::CanPacket;
static std::string hex(const CanPacket& p){
 std::string s;char b[3];for(unsigned i=0;i<p.size();i++){snprintf(b,sizeof(b),"%02x",p.bytes()[i]);s+=b;}return s;
}
// server/can-log/test_can_log.py reads this same packet. Change both, and the version, together.
static const char PACKET[]=
 "4c43414e0101030004030201070000000500000000101558b95e060040420f0000000000"
 "00005b050000087d00000000000001" "9600d8daf198020102" "e803000200" "4008";
int main(){try{
 const uint8_t data[8]={0x7d,0,0,0,0,0,0,1};
 {
  CanPacket p;CHECK(p.add(1,1000000,0x55B,false,false,8,data));CHECK(p.add(1,1001500,0x18F1DAD8,true,false,2,(const uint8_t*)"\1\2"));
  CHECK(p.add(1,1010000,0x200,false,true,8,data));
  p.finish(0x01020304,7,5,1793000000000000LL);CHECK(p.frames()==3);
  if(hex(p)!=PACKET)throw std::runtime_error("packet is\n"+hex(p)+"\nnot\n"+PACKET);
  std::cout<<"PASS the packet format is the one the server reads\n";
 }
 {
  CanPacket p;unsigned n=0;while(p.add(0,5,1,false,false,8,data))++n;
  CHECK(n==(CanPacket::CAPACITY-CanPacket::HEADER)/15&&p.size()<=CanPacket::CAPACITY&&p.frames()==n);
  p.clear();CHECK(!p.frames()&&p.size()==CanPacket::HEADER);
  CHECK(p.add(0,100,1,false,false,15,data)&&p.size()==CanPacket::HEADER+15&&p.bytes()[CanPacket::HEADER+6]==8);
  CHECK(!p.due(100+249999)&&p.due(100+250000));CHECK(p.add(0,100+655359,1,false,false,0,data)&&!p.add(0,100+655360,1,false,false,0,data));
  p.clear();CHECK(!p.due(~0ull));CHECK(p.add(1,5,1,false,false,8,data)&&!p.add(0,6,1,false,false,8,data)&&p.add(1,6,1,false,false,8,data));
  std::cout<<"PASS a full or old packet is closed, and none is longer than allowed\n";
 }
 return 0;
}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}

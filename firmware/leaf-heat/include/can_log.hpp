// Packs CAN frames for the log server. No ESP-IDF here, so it is tested on a PC.
// server/can-log/can_log.py reads this format. All numbers are little-endian:
//   header, 36 bytes: "LCAN", version 1 (u8), bus (u8: 0 EV-CAN, 1 Car-CAN), frames (u16), boot id (u32), packet number (u32),
//                     frames lost since start (u32), Unix time at power-on in us or 0 if unknown (i64),
//                     time since power-on of the first frame in us (u64)
//   each frame:       time after the first in 10 us (u16), id (u32, bit 31 extended, bit 30 remote),
//                     length (u8), data
#pragma once
#include <cstdint>
#include <cstring>
namespace leaf {
class CanPacket{
public:
 static constexpr unsigned HEADER=36,CAPACITY=1300; // fits in one WireGuard packet
 static constexpr uint64_t MAX_AGE_US=250000;
 // False if the packet is full, from the other bus, or its first frame too old for the time field.
 bool add(unsigned bus,uint64_t at_us,uint32_t id,bool extended,bool remote,unsigned length,const uint8_t* data){
  if(length>8)length=8; // CAN allows 9 to 15 and means 8
  const unsigned bytes=remote?0:length;
  if(!frames_){first_us_=at_us;bus_=bus;}
  const uint64_t after=at_us>first_us_?at_us-first_us_:0;
  if(bus!=bus_||size_+7+bytes>CAPACITY||after/10>0xffff)return false;
  put(bytes_+size_,after/10,2);put(bytes_+size_+2,id|(extended?0x80000000u:0)|(remote?0x40000000u:0),4);
  bytes_[size_+6]=static_cast<uint8_t>(length);
  if(bytes)memcpy(bytes_+size_+7,data,bytes);
  size_+=7+bytes;++frames_;return true;
 }
 bool due(uint64_t now_us) const{return frames_&&now_us-first_us_>=MAX_AGE_US;}
 // Fills in the header just before sending: the clock may have been set after the frames came.
 void finish(uint32_t boot,uint32_t number,uint32_t lost,int64_t unix_at_start_us){
  memcpy(bytes_,"LCAN",4);bytes_[4]=1;bytes_[5]=static_cast<uint8_t>(bus_);put(bytes_+6,frames_,2);put(bytes_+8,boot,4);put(bytes_+12,number,4);
  put(bytes_+16,lost,4);put(bytes_+20,static_cast<uint64_t>(unix_at_start_us),8);put(bytes_+28,first_us_,8);
 }
 void clear(){size_=HEADER;frames_=0;}
 const uint8_t* bytes() const{return bytes_;}
 unsigned size() const{return size_;}
 unsigned frames() const{return frames_;}
private:
 static void put(uint8_t* to,uint64_t value,int count){for(int i=0;i<count;i++)to[i]=static_cast<uint8_t>(value>>(8*i));}
 uint8_t bytes_[CAPACITY]{};
 unsigned size_=HEADER,frames_=0,bus_=0;
 uint64_t first_us_=0;
};
}

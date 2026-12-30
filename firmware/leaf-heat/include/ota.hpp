// Decisions and log storage for updates over Wi-Fi. No ESP-IDF here, so the host tests run it as is.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
namespace leaf {
struct OtaConditions {
 bool heat_requested=false,busy=false,pending_confirm=false,signed_app=false;
 int vpwr_mv=0,min_vpwr_mv=0;
};
// Below this the 12 V input is not what powers the board: it runs from USB on the bench.
constexpr int OTA_USB_VPWR_MV=3000;
// Why an update must not start now, or nullptr when it may.
inline const char* ota_block(const OtaConditions& c){
 if(!c.signed_app)return "Running firmware is not signed. Flash a signed build over USB first.";
 if(c.pending_confirm)return "The running update is not confirmed yet.";
 if(c.busy||c.heat_requested)return "Heat is requested or a command is running.";
 if(c.vpwr_mv>=OTA_USB_VPWR_MV&&c.vpwr_mv<c.min_vpwr_mv)return "12 V supply is too low.";
 return nullptr;
}
inline const char* ota_size_block(size_t length,size_t slot){
 if(length<65536)return "File is too small to be firmware.";
 if(length>slot)return "File is larger than the program slot.";
 return nullptr;
}
// Text log in memory that survives a crash or restart, but not a power loss. Positions count
// all bytes ever written, so a reader can ask for "everything after N".
template<size_t N> struct LogRing {
 static constexpr uint32_t MAGIC=0x4C454146u^static_cast<uint32_t>(N);
 uint32_t magic,total;
 char data[N];
 bool valid() const{return magic==MAGIC;}
 void reset(){magic=MAGIC;total=0;}
 uint32_t oldest() const{return total>N?total-static_cast<uint32_t>(N):0;}
 void append(const char* text,size_t length){
  for(size_t i=0;i<length;i++)data[total++%N]=text[i];
 }
 // Copies from *position, which is moved into range first and then past what was copied.
 size_t read(uint32_t* position,char* out,size_t capacity) const{
  if(*position>total||*position<oldest())*position=oldest();
  size_t count=0;
  while(count<capacity&&*position<total)out[count++]=data[(*position)++%N];
  return count;
 }
};
}

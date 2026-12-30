#include "ota.hpp"
#include <iostream>
#include <stdexcept>
#include <string>
#define CHECK(x) do { if(!(x))throw std::runtime_error(#x); } while(0)
static leaf::OtaConditions ready(){leaf::OtaConditions c;c.signed_app=true;c.vpwr_mv=12600;c.min_vpwr_mv=12200;return c;}
using Ring=leaf::LogRing<16>;
static std::string read(const Ring& r,uint32_t* at,size_t max=64){char b[64];return std::string(b,r.read(at,b,max));}
int main(){try{
 auto c=ready();CHECK(!leaf::ota_block(c));
 c.vpwr_mv=12200;CHECK(!leaf::ota_block(c));
 c.vpwr_mv=12199;CHECK(leaf::ota_block(c));
 c.vpwr_mv=5000;CHECK(leaf::ota_block(c));
 c.vpwr_mv=210;CHECK(!leaf::ota_block(c)); // USB on the bench, nothing on the 12 V input
 std::cout<<"PASS update needs a healthy 12 V supply, or USB with no 12 V at all\n";
 c=ready();c.heat_requested=true;CHECK(leaf::ota_block(c));
 c=ready();c.busy=true;CHECK(leaf::ota_block(c));
 std::cout<<"PASS update is refused while heat is requested or a command runs\n";
 c=ready();c.pending_confirm=true;CHECK(leaf::ota_block(c));
 c=ready();c.signed_app=false;CHECK(leaf::ota_block(c));
 CHECK(leaf::ota_block(leaf::OtaConditions{}));
 std::cout<<"PASS unsigned or unconfirmed firmware cannot start an update\n";
 CHECK(leaf::ota_size_block(0,1000000));CHECK(leaf::ota_size_block(65535,1000000));
 CHECK(!leaf::ota_size_block(1000000,1000000));CHECK(leaf::ota_size_block(1000001,1000000));
 std::cout<<"PASS file size must fit the slot\n";
 Ring r;r.magic=0x12345678;r.total=99;CHECK(!r.valid());r.reset();CHECK(r.valid()&&r.total==0);
 uint32_t at=0;CHECK(read(r,&at).empty()&&at==0);
 r.append("hello ",6);r.append("world",5);CHECK(read(r,&at)=="hello world"&&at==11);CHECK(read(r,&at).empty());
 r.append("!",1);CHECK(read(r,&at)=="!"&&at==12);
 std::cout<<"PASS log reader gets each byte once\n";
 r.append("0123456789",10);at=0;CHECK(read(r,&at)=="world!0123456789"&&at==22);
 at=1000;CHECK(read(r,&at,4)=="worl"&&at==10); // position from before a power loss
 std::cout<<"PASS old text is overwritten and stale positions restart at the oldest text\n";
 return 0;
}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}

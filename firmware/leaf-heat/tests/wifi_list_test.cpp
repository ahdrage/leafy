#include "wifi_list.hpp"
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#define CHECK(x) do { if(!(x))throw std::runtime_error(#x); } while(0)
using leaf::WifiList;using leaf::WifiPicker;
static constexpr int8_t NO=WifiPicker::NOT_SEEN;
static WifiList three(){WifiList l;CHECK(!l.add("phone","password1"));CHECK(!l.add("home","password2"));CHECK(!l.add("work","password3"));return l;}
int main(){try{
 {
  WifiList l;CHECK(l.valid()&&l.count==0);
  CHECK(l.add("","password1"));CHECK(l.add(std::string(33,'a').c_str(),"password1"));CHECK(!l.add(std::string(32,'a').c_str(),"password1"));
  CHECK(l.add("short","1234567"));CHECK(l.add("open",""));CHECK(l.add("long",std::string(65,'x').c_str()));CHECK(!l.add("hex",std::string(64,'f').c_str()));
  CHECK(l.add("hex","password1"));CHECK(l.add(nullptr,"password1"));CHECK(l.add("x",nullptr));
  CHECK(l.count==2&&l.find("hex")==1&&l.find("none")==-1&&l.valid());
  for(int i=0;i<6;i++)CHECK(!l.add(("n"+std::to_string(i)).c_str(),"password1"));
  CHECK(l.add("ninth","password1"));CHECK(!l.add("ninth","password1",WifiList::CAPACITY));CHECK(l.add("tenth","password1",99));CHECK(l.valid());
  std::cout<<"PASS list accepts only usable networks, keeps order and has a limit\n";
 }
 {
  auto l=three();l.version=2;CHECK(!l.valid());l=three();l.count=200;CHECK(!l.valid());
  l=three();memset(l.items[1].ssid,'a',sizeof(l.items[1].ssid));CHECK(!l.valid());
  l=three();memset(l.items[1].password,'a',sizeof(l.items[1].password));CHECK(!l.valid());l=three();l.items[0].ssid[0]=0;CHECK(!l.valid());
  std::cout<<"PASS damaged storage is recognised\n";
 }
 {
  auto l=three();WifiPicker p;
  const int8_t all[]={-80,-40,-30},no_phone[]={NO,-60,-30},none[]={NO,NO,NO};
  CHECK(p.pick(l,all,0)==0);CHECK(p.pick(l,no_phone,0)==1);
  CHECK(p.pick(l,none,0)==0&&p.pick(l,none,0)==1&&p.pick(l,none,0)==2&&p.pick(l,none,0)==0);
  CHECK(p.pick(WifiList{},none,0)==-1);
  std::cout<<"PASS the first listed network in range wins, whatever its signal; hidden ones are tried in turn\n";
 }
 {
  auto l=three();WifiPicker p;const int8_t two[]={-50,-50,NO};
  p.failed(0,1000);CHECK(p.pick(l,two,1000)==1);CHECK(p.pick(l,two,60999)==1);CHECK(p.pick(l,two,61000)==0);
  p.failed(0,61000);CHECK(p.pick(l,two,180999)==1&&p.pick(l,two,181000)==0);
  p.failed(1,61000);CHECK(p.pick(l,two,62000)==1); // both set aside: the one free soonest, never nothing
  for(int i=0;i<300;i++)p.failed(0,0);
  CHECK(p.pick(l,two,899999)==1&&p.pick(l,two,900000)==0);
  p.worked(0);CHECK(p.pick(l,two,0)==0);p.failed(0,0);CHECK(p.pick(l,two,60000)==0);
  std::cout<<"PASS a failing network is set aside 1 to 15 minutes and never blocks the others\n";
 }
 {
  auto l=three();WifiPicker p;const int8_t good[]={-75,-40,-30},weak[]={-76,-40,-30};
  CHECK(p.better(l,good,2,0)==0);CHECK(p.better(l,weak,2,0)==1);CHECK(p.better(l,weak,1,0)==-1);CHECK(p.better(l,good,0,0)==-1);
  p.failed(0,0);CHECK(p.better(l,good,1,59999)==-1&&p.better(l,good,1,60000)==0);
  for(int i=0;i<3;i++)p.failed(0,0);
  CHECK(p.better(l,good,1,9999999)==-1&&p.pick(l,good,9999999)==0);p.worked(0);CHECK(p.better(l,good,1,0)==0);
  std::cout<<"PASS a network that keeps failing does not interrupt a working one\n";
  l.add_built_in("home","password2");CHECK(l.count==3);l.add_built_in("","");CHECK(l.count==3);
  l.add_built_in("home","corrected");CHECK(l.count==4&&!strcmp(l.items[3].password,"corrected")&&l.valid());
  WifiPicker q;const int8_t home[]={NO,-50,NO,-50};CHECK(q.pick(l,home,0)==1);q.failed(1,0);CHECK(q.pick(l,home,1000)==3);
  CHECK(q.better(l,home,3,9999999)==-1);
  std::cout<<"PASS a wrong password in the list does not lock out the built-in network\n";
  std::cout<<"PASS moves only to a preferred network with a usable signal\n";
 }
 return 0;
}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}

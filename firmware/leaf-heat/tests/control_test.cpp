#include "control.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>
#define CHECK(x) do {if(!(x)) throw std::runtime_error(#x);} while(0)
int main(){int failures=0,count=0;
auto test=[&](const char*name,auto fn){++count;try{fn();std::cout<<"PASS "<<name<<'\n';}catch(const std::exception&e){++failures;std::cout<<"FAIL "<<name<<": "<<e.what()<<'\n';}};
test("retry forever with bounded delay",[]{leaf::Retry r;for(auto n:{1000u,2000u,4000u,8000u,16000u,30000u})CHECK(r.next_ms()==n);for(int i=0;i<100000;i++)CHECK(r.next_ms()==30000);r.connected();CHECK(r.next_ms()==1000);});
test("no idle CAN or boot heat replay",[]{int n=0;leaf::Control c([&](const leaf::Frame&){++n;return true;});c.tick(0);c.tick(9999999);CHECK(n==0);CHECK(!c.heating_requested());});
test("locked commissioning rejects transmission",[]{int n=0;leaf::Control c([&](const leaf::Frame&){++n;return true;});CHECK(!c.request(true,0,false,true));CHECK(!c.request(false,0,false,true));CHECK(n==0);});
test("2013-2015 on sequence and delayed completion",[]{std::vector<leaf::Frame> v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});CHECK(c.request(true,0,true,true));CHECK(v.size()==2);CHECK(v[0].id==0x679&&v[0].size==1&&v[0].data[0]==0);CHECK(v[1].id==0x5c0&&v[1].size==8);c.tick(99);CHECK(v.size()==2);for(int i=1;i<=24;i++)c.tick(i*100);CHECK(v.size()==26);for(int i=2;i<26;i++)CHECK(v[i].id==0x56e&&v[i].size==1&&v[i].data[0]==0x4e);c.tick(3299);CHECK(v.size()==26);c.tick(3300);CHECK(v.size()==27&&v.back().data[0]==0x46);CHECK(!c.busy());CHECK(c.heating_requested());});
test("off cancels all outstanding on frames",[]{std::vector<leaf::Frame> v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});CHECK(c.request(true,0,true,true));c.tick(100);CHECK(!c.request(true,150,true,true));CHECK(c.request(false,150,true,false));size_t first=v.size();for(int t=250;t<=4000;t+=100)c.tick(t);CHECK(v.size()==first+24);for(size_t i=first;i<v.size();i++)CHECK(v[i].data[0]==0x56);CHECK(!c.heating_requested());});
test("local heat timeout works without any Wi-Fi callback",[]{std::vector<leaf::Frame>v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});CHECK(c.request(true,0,true,true));for(int i=1;i<=24;i++)c.tick(i*100);c.tick(3300);size_t n=v.size();c.tick(899999);CHECK(v.size()==n);c.tick(900000);CHECK(v.size()==n+2);for(int i=1;i<=24;i++)c.tick(900000+i*100);CHECK(v.back().data[0]==0x56);CHECK(!c.heating_requested());});
test("low battery blocks on but permits off",[]{leaf::Control c([](const leaf::Frame&){return true;});CHECK(!c.request(true,0,true,false));CHECK(c.request(false,0,true,false));});
test("TX failure aborts sequence without replays",[]{int n=0;leaf::Control c([&](const leaf::Frame&){return ++n<3;});CHECK(c.request(true,0,true,true));c.tick(100);CHECK(!c.busy());c.tick(200);CHECK(n==3);CHECK(c.heating_requested());});
test("late scheduler never bursts missed heater requests",[]{std::vector<leaf::Frame>v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});CHECK(c.request(true,0,true,true));c.tick(2000);CHECK(v.size()==2);CHECK(!c.busy());});
test("authentication rejects empty or partial credentials",[]{CHECK(!leaf::authorized("",""));CHECK(!leaf::authorized("x","long-local-key"));CHECK(leaf::authorized("long-local-key","long-local-key"));});
test("Off countdown follows actual timer including rejection, failure, expiry and reboot",[]{
 bool send_ok=true;leaf::Control c([&](const leaf::Frame&){return send_ok;});
 CHECK(c.auto_off_seconds(0)==-1);
 send_ok=false;CHECK(!c.request(true,1000,true,true));
 CHECK(c.auto_off_seconds(1000)==900);CHECK(c.auto_off_seconds(1001)==900);
 CHECK(c.auto_off_seconds(2000)==899);
 CHECK(!c.request(true,3000,true,false));CHECK(c.auto_off_seconds(3000)==898);
 c.tick(901000);CHECK(c.auto_off_seconds(901000)==0);CHECK(c.heating_requested());
 send_ok=true;CHECK(c.request(false,902000,true,false));
 for(int i=1;i<=24;i++)c.tick(902000+i*100);
 CHECK(c.auto_off_seconds(905000)==-1);
 leaf::Control reboot([](const leaf::Frame&){return true;});CHECK(reboot.auto_off_seconds(0)==-1);
});
test("relayed On: time left is the server's figure minus everything the board cannot account for",[]{
 using leaf::relay_on_budget_ms;
 CHECK(relay_on_budget_ms(true,9500,0,160)==9500-170);        // Command was waiting: the whole round trip counts.
 CHECK(relay_on_budget_ms(true,9000,24000,24320)==9000-1840); // Held 24 s: only the rest counts, plus 1/16 for a slow clock.
 CHECK(relay_on_budget_ms(true,60000,0,0)==10000);            // The server's 10 s limit is not exceeded on its say-so.
 CHECK(relay_on_budget_ms(true,1,0,0)==1);
});
test("relayed On is refused when its age is past the limit or cannot be bounded",[]{
 using leaf::relay_on_budget_ms;
 CHECK(relay_on_budget_ms(false,9000,0,100)==-1);   // Older server: no expiry supplied.
 CHECK(relay_on_budget_ms(true,0,0,0)==-1);         // Already expired at hand-out.
 CHECK(relay_on_budget_ms(true,-5,0,0)==-1);
 CHECK(relay_on_budget_ms(true,300,0,300)==-1);     // 300 ms left, 318 ms spent.
 CHECK(relay_on_budget_ms(true,3000,0,13300)==-1);  // The review's case: a reply that sat 13.3 s in transit.
 CHECK(relay_on_budget_ms(true,9000,-1,100)==-1);   // Nonsense from the server.
 CHECK(relay_on_budget_ms(true,9000,5000,1000)==-1);// "Held 5 s" on a poll that took 1 s: do not guess.
 CHECK(relay_on_budget_ms(true,9000,0,700000)==-1);
});
test("reporting flags tell a refused request from one whose frames failed, and a sequence that stopped early",[]{
 int n=0,fail_at=0;leaf::Control c([&](const leaf::Frame&){return ++n!=fail_at;});
 CHECK(!c.attempted()&&!c.aborted());
 CHECK(!c.request(true,0,true,false));CHECK(!c.attempted());CHECK(n==0);          // Low voltage: nothing sent.
 CHECK(!c.request(true,0,false,true));CHECK(!c.attempted());                     // Locked.
 fail_at=1;CHECK(!c.request(true,0,true,true));CHECK(c.attempted()&&c.aborted()); // Wake frame failed.
 CHECK(c.heating_requested());
 fail_at=0;CHECK(c.request(true,1000,true,true));CHECK(c.attempted()&&!c.aborted());
 CHECK(!c.request(true,1050,true,true));CHECK(!c.attempted());                   // Busy: refused, sequence untouched.
 CHECK(c.busy()&&!c.aborted());
 fail_at=n+3;c.tick(1100);c.tick(1200);CHECK(c.busy());c.tick(1300);            // Third climate frame fails.
 CHECK(!c.busy()&&c.aborted());CHECK(c.heating_requested());
 fail_at=0;CHECK(c.request(false,2000,true,false));CHECK(!c.aborted());
 for(int i=1;i<=24;i++){c.tick(2000+i*100);}
 CHECK(!c.aborted()&&!c.heating_requested());
 CHECK(c.request(true,10000,true,true));c.tick(12000);CHECK(!c.busy()&&c.aborted()); // Missed deadline.
});
test("restart with an unconfirmed heat request: shown as standing, one Off when the short timer runs out",[]{
 std::vector<leaf::Frame>v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});
 c.resume_uncertain(1000,3000);
 CHECK(c.heating_requested()&&!c.busy());CHECK(v.empty());CHECK(c.auto_off_seconds(1000)==3);
 c.tick(3999);CHECK(v.empty());
 c.tick(4000);CHECK(v.size()==2&&v[0].id==0x679&&v[1].id==0x5c0);CHECK(c.busy());
 for(int i=1;i<=24;i++)c.tick(4000+i*100);
 CHECK(v.size()==26);for(size_t i=2;i<v.size();i++)CHECK(v[i].id==0x56e&&v[i].data[0]==0x56);
 CHECK(!c.heating_requested()&&!c.busy());
 c.tick(9999999);CHECK(v.size()==26); // Nothing is repeated.
});
test("resume never replaces a standing request or a running sequence, and a failed Off is not retried",[]{
 std::vector<leaf::Frame>v;bool ok=true;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return ok;});
 CHECK(c.request(true,0,true,true));c.resume_uncertain(50,3000);
 CHECK(c.auto_off_seconds(50)==900);                 // The 15-minute timer of the real request is untouched.
 leaf::Control d([&](const leaf::Frame&f){v.push_back(f);return ok;});
 v.clear();ok=false;d.resume_uncertain(0,3000);d.tick(3000);
 CHECK(v.size()==1&&v[0].id==0x679);                 // The wake frame failed...
 CHECK(d.heating_requested()&&d.aborted()&&!d.busy());CHECK(d.auto_off_seconds(3000)==0);
 ok=true;d.tick(4000);d.tick(900000);CHECK(v.size()==1); // ...and there is no second automatic attempt.
});
test("Off during a running Off joins it; one that has missed its deadline is started afresh",[]{
 std::vector<leaf::Frame>v;leaf::Control c([&](const leaf::Frame&f){v.push_back(f);return true;});
 CHECK(c.request(false,0,true,false));c.tick(100);c.tick(200);
 CHECK(c.request(false,250,true,false));CHECK(c.attempted()&&c.busy());
 for(int i=3;i<=24;i++)c.tick(i*100);
 CHECK(v.size()==26);CHECK(!c.busy()&&!c.aborted());
 v.clear();CHECK(c.request(false,10000,true,false));c.tick(10100);      // The task then stalls for a second.
 CHECK(c.request(false,11100,true,false));CHECK(v.size()==5);           // Joining would abort with it: new wake frames.
 for(int i=1;i<=24;i++)c.tick(11100+i*100);
 CHECK(v.size()==29);CHECK(!c.busy()&&!c.aborted());
});
std::cout<<count<<" tests, "<<failures<<" failures\n";return failures?1:0;}

// The modem sequence in modem.hpp against a scripted stand-in for the SIM7670G. The stand-in follows
// the module's documented behaviour as the firmware assumes it; it is not evidence of how the real
// module behaves.
#include "modem.hpp"
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (0)

struct Event { uint64_t at; std::string what; };
struct Bench {
    // The stand-in modem.
    bool rail = true, key = false, on = false, data_mode = false, sim = true, answers = true, connects = true;
    bool sense_works = true, turns_off = true;
    int polls_until_registered = 2;
    // Answers that take their time, by command; overlaps counts commands sent while one was outstanding.
    std::map<std::string, uint64_t> slow; std::vector<std::pair<uint64_t, std::string>> late; int overlaps = 0;
    uint64_t key_since = 0, sense_on_at = 0, ready_at = 0, off_at = 0, last_send = 0;
    // The stand-in PPP stack.
    bool ppp_open = false, ppp_up = false; uint64_t ppp_up_at = 0, ppp_closed_at = 0; bool link_comes_up = true;
    uint64_t now = 0;
    std::vector<Event> log; std::vector<std::string> lines; std::vector<int> links;
    leaf::Modem modem;

    explicit Bench(const char* apn = "internet", leaf::ModemTiming timing = leaf::ModemTiming())
        : modem(port(), apn, timing) {}
    leaf::ModemPort port() {
        leaf::ModemPort p;
        p.rail = [this](bool up) {
            log.push_back({now, up ? "rail on" : "rail off"}); rail = up;
            if (!up) { on = false; data_mode = false; off_at = 0; sense_on_at = 0; }
        };
        p.pwrkey = [this](bool down) {
            log.push_back({now, down ? "key down" : "key up"});
            if (down) { key_since = now; key = true; return; }
            key = false;
            const uint64_t held = now - key_since;
            if (!rail) return;
            if (!on && held >= 50) { on = true; sense_on_at = now + 1000; ready_at = now + 4000; }
            else if (on && held >= 2500 && turns_off) off_at = now + 2000;
        };
        p.send = [this](const char* text) {
            log.push_back({now, std::string("send ") + text});
            const uint64_t silence = now - last_send; last_send = now;
            if (!rail || !on || now < ready_at || !answers) return;
            const std::string t = text;
            if (!late.empty() && !data_mode) ++overlaps;
            const size_t before = lines.size();
            struct Delay {                                    // Moves this command's answer to later when it is a slow one.
                Bench& b; const std::string& t; size_t before;
                ~Delay() {
                    const auto s = b.slow.find(t); if (s == b.slow.end()) return;
                    for (size_t i = before; i < b.lines.size(); i++) b.late.push_back({b.now + s->second, b.lines[i]});
                    b.lines.resize(before);
                }
            } delay{*this, t, before};
            if (data_mode) { if (t == "+++" && silence >= 1000) { data_mode = false; escaped_at = now; lines.push_back("OK"); } return; }
            if (t == "AT\r" || t == "ATE0\r" || t == "ATH\r" || t.rfind("AT+CGDCONT=", 0) == 0) lines.push_back("OK");
            else if (t == "AT+CPIN?\r") { if (sim) { lines.push_back("+CPIN: READY"); lines.push_back("OK"); } else lines.push_back("+CME ERROR: 10"); }
            else if (t == "AT+CEREG?\r") {
                lines.push_back(polls_until_registered > 0 ? "+CEREG: 0,2" : "+CEREG: 0,1"); lines.push_back("OK");
                if (polls_until_registered > 0) --polls_until_registered;
            } else if (t == "ATD*99#\r") { if (connects) { data_mode = !slow.count(t); lines.push_back("CONNECT 115200"); } else lines.push_back("NO CARRIER"); }
        };
        p.data = [this](bool up) {
            log.push_back({now, up ? "ppp start" : "ppp close"});
            if (up) { ppp_open = true; ppp_up_at = link_comes_up ? now + 1500 : 0; ppp_closed_at = 0; }
            else if (ppp_open && !ppp_closed_at) ppp_closed_at = now + 300;
        };
        p.idle = [this] { return !ppp_open; };
        return p;
    }
    uint64_t escaped_at = 0;
    int sense() const { return !sense_works ? -1 : (on && now >= sense_on_at ? 1 : 0); }
    void step() {
        now += 20;
        if (off_at && now >= off_at) { on = false; data_mode = false; off_at = 0; }
        if (ppp_open && ppp_up_at && now >= ppp_up_at && !ppp_up && on && data_mode) { ppp_up = true; ppp_up_at = 0; modem.link(true); }
        if (ppp_open && ppp_closed_at && now >= ppp_closed_at) { ppp_open = false; ppp_closed_at = 0; if (ppp_up) { ppp_up = false; modem.link(false); } }
        for (size_t i = 0; i < late.size();) {
            if (now < late[i].first) { ++i; continue; }
            if (late[i].second.rfind("CONNECT", 0) == 0) data_mode = true;
            lines.push_back(late[i].second); late.erase(late.begin() + static_cast<long>(i));
        }
        std::vector<std::string> pending; pending.swap(lines);
        for (const auto& l : pending) modem.line(l.c_str());
        modem.tick(now, sense());
    }
    void run(uint64_t ms) { for (const uint64_t end = now + ms; now < end;) step(); }
    bool run_until(leaf::Modem::State s, uint64_t limit_ms) {
        for (const uint64_t end = now + limit_ms; now < end;) { step(); if (modem.state() == s) return true; }
        return false;
    }
    void drop_link() { ppp_up = false; modem.link(false); }
    int count(const std::string& what, uint64_t from = 0, uint64_t to = UINT64_MAX) const {
        int n = 0; for (const auto& e : log) if (e.at >= from && e.at < to && e.what == what) ++n; return n;
    }
    uint64_t when(const std::string& what, int nth = 1) const {
        for (const auto& e : log) if (e.what == what && --nth == 0) return e.at;
        return UINT64_MAX;
    }
    int index(const std::string& what) const {
        for (size_t i = 0; i < log.size(); i++) if (log[i].what == what) return static_cast<int>(i);
        return -1;
    }
};

int main() {
    int count = 0, failures = 0;
    auto test = [&](const char* name, auto fn) {
        ++count;
        try { fn(); std::cout << "PASS " << name << '\n'; }
        catch (const std::exception& e) { ++failures; std::cout << "FAIL " << name << ": " << e.what() << '\n'; }
    };
    using M = leaf::Modem;

    test("cold start: one on-pulse, wait for the 1.8 V output, sync, SIM, APN, registration, dial, PPP up", [] {
        Bench b; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        CHECK(b.count("key down") == 1);
        const uint64_t held = b.when("key up") - b.when("key down");
        CHECK(held >= 200 && held < 2500);                      // Long enough to start, far too short to stop.
        CHECK(b.when("send AT\r") >= b.when("key up") + 1000);  // Nothing is sent before the 1.8 V output is up.
        const int e0 = b.index("send ATE0\r"), apn = b.index("send AT+CGDCONT=1,\"IP\",\"internet\"\r"),
                  pin = b.index("send AT+CPIN?\r"), reg = b.index("send AT+CEREG?\r"), dial = b.index("send ATD*99#\r"),
                  ppp = b.index("ppp start");
        CHECK(e0 >= 0 && e0 < apn && apn < pin && pin < reg && reg < dial && dial < ppp);
        CHECK(b.count("send AT+CEREG?\r") == 3);                // Two "searching" answers, then registered.
        CHECK(b.count("send ATD*99#\r") == 1); CHECK(b.count("rail on") == 0 && b.count("rail off") == 0);
        CHECK(std::string(b.modem.fault()).empty()); CHECK(b.modem.fails() == 0);
    });
    test("no APN configured: the modem's own default bearer is used and no APN command is sent", [] {
        Bench b(""); b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        for (const auto& e : b.log) CHECK(e.what.find("CGDCONT") == std::string::npos);
    });
    test("MCU restart with the modem still on in data mode: no on-pulse, escape with guard times, then redial", [] {
        Bench b; b.on = true; b.data_mode = true; b.polls_until_registered = 0; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        CHECK(b.count("key down") == 0); CHECK(b.count("rail off") == 0);
        const int plus = b.index("send +++");
        CHECK(plus > 0);
        CHECK(b.log[plus].at - b.log[plus - 1].at >= 1200);     // Silence before...
        CHECK(b.log[plus + 1].at - b.log[plus].at >= 1200);     // ...and after.
        CHECK(b.count("send ATH\r") == 1);                      // The old data call is hung up before dialling again.
    });
    test("MCU restart with the modem on in command mode: asked directly, no pulse and no escape", [] {
        Bench b; b.on = true; b.polls_until_registered = 0; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 30000));
        CHECK(b.count("key down") == 0); CHECK(b.count("send +++") == 0); CHECK(b.count("send ATH\r") == 0);
    });
    test("without the 1.8 V reading the sequence still works: ask, escape, pulse, fixed boot wait", [] {
        Bench b; b.sense_works = false; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 90000));
        CHECK(b.count("key down") == 1);
        CHECK(b.index("send +++") < b.index("key down"));       // A running modem is ruled out first.
    });
    test("lost link: PPP is closed, the modem is asked again after a pause, no power cycle", [] {
        Bench b; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        const uint64_t lost = b.now; b.drop_link();
        CHECK(b.modem.state() == M::Closing); CHECK(std::string(b.modem.fault()) == "link_lost");
        CHECK(b.run_until(M::Online, 60000));
        CHECK(b.count("ppp close") == 1); CHECK(b.count("key down") == 1); CHECK(b.count("rail off") == 0);
        bool early = false;                                     // Nothing is sent to the modem during the 5 s pause.
        for (const auto& e : b.log) if (e.at > lost + 400 && e.at < lost + 5000 && e.what.rfind("send", 0) == 0) early = true;
        CHECK(!early);
        CHECK(b.modem.fails() == 1);
        b.run(121000); CHECK(b.modem.fails() == 0);             // Two stable minutes clear the count.
    });
    test("no SIM: pauses grow, every third failure is a full power cycle, at most four rail-ons in any hour", [] {
        Bench b; b.sim = false; b.modem.allow(true);
        b.run(3 * 3600000);
        CHECK(b.modem.state() != M::Online); CHECK(std::string(b.modem.fault()) == "sim");
        std::vector<uint64_t> ups;
        for (const auto& e : b.log) if (e.what == "rail on") ups.push_back(e.at);
        CHECK(ups.size() >= 4);                                 // It keeps trying...
        for (size_t i = 0; i + 4 < ups.size(); i++) CHECK(ups[i + 4] - ups[i] >= 3600000); // ...but never a fifth within the hour.
        // Each power cycle is the proper one: off-pulse, 1.8 V output seen low, then the rail.
        for (size_t i = 0; i < b.log.size(); i++) {
            if (b.log[i].what != "rail off") continue;
            size_t k = i; while (k > 0 && b.log[k].what != "key up") --k;
            CHECK(b.log[k].what == "key up" && b.log[k - 1].what == "key down");
            CHECK(b.log[k].at - b.log[k - 1].at >= 3000);
        }
        CHECK(b.modem.off_validated());
        // PIN queries per hour stay bounded by the growing pause (30 s of polling every 2 s per attempt, then 5 min: 11 x 15).
        CHECK(b.count("send AT+CPIN?\r", 2 * 3600000, 3 * 3600000) <= 165);
    });
    test("no network: gives up after the registration window and backs off", [] {
        Bench b; b.polls_until_registered = 1000000; b.modem.allow(true);
        CHECK(b.run_until(M::Closing, 220000));
        CHECK(std::string(b.modem.fault()) == "no_network"); CHECK(b.count("send ATD*99#\r") == 0);
        CHECK(b.run_until(M::Backoff, 2000));
    });
    test("dial refused and PPP that never gets an address both count as failures", [] {
        Bench b; b.connects = false; b.modem.allow(true);
        CHECK(b.run_until(M::Backoff, 60000)); CHECK(std::string(b.modem.fault()) == "dial");
        CHECK(b.count("ppp start") == 0);
        Bench c; c.link_comes_up = false; c.modem.allow(true);
        CHECK(c.run_until(M::Linking, 60000));
        CHECK(c.run_until(M::Closing, 31000)); CHECK(std::string(c.modem.fault()) == "ppp");
    });
    test("modem that is on but never answers: escape tried once per attempt, then a power cycle", [] {
        Bench b; b.on = true; b.answers = false; b.modem.allow(true);
        CHECK(b.run_until(M::KeyOff, 120000));
        CHECK(std::string(b.modem.fault()) == "mute");
        CHECK(b.count("send +++") == 3); CHECK(b.modem.fails() == 3);
    });
    test("orderly switch-off: PPP closed, 3 s off-pulse, 1.8 V output seen low, then the rail", [] {
        Bench b; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        const uint64_t asked = b.now; b.modem.allow(false);
        CHECK(b.run_until(M::Down, 30000));
        const int close = b.index("ppp close"), rail = b.index("rail off");
        CHECK(close > 0 && rail > close);
        CHECK(b.log[rail - 1].what == "key up" && b.log[rail - 2].what == "key down");
        CHECK(b.log[rail - 1].at - b.log[rail - 2].at >= 3000);
        CHECK(b.log[rail].at >= b.log[rail - 1].at + 2000);     // The stand-in drops its 1.8 V output 2 s after the pulse.
        CHECK(b.modem.off_validated()); CHECK(!b.modem.powered());
        const size_t entries = b.log.size(); b.run(600000);
        CHECK(b.log.size() == entries);                         // It stays off: nothing more is done.
        CHECK(b.now - asked > 600000);
    });
    test("switch-off that is never confirmed: the rail is cut after the wait and the status says so", [] {
        Bench b; b.turns_off = false; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 60000));
        b.modem.allow(false);
        CHECK(b.run_until(M::Down, 40000));
        CHECK(!b.modem.off_validated());
        CHECK(b.when("rail off") - b.when("key up", 2) >= 12000);
    });
    test("not allowed from the start: a modem that is off gets no pulse, one that is on is switched off properly", [] {
        Bench b; b.run(5000);
        CHECK(b.modem.state() == M::Down); CHECK(b.count("key down") == 0); CHECK(b.count("rail off") == 1);
        CHECK(b.modem.off_validated());
        Bench c; c.on = true; c.run(10000);
        CHECK(c.modem.state() == M::Down); CHECK(c.count("key down") == 1);
        CHECK(c.when("key up") - c.when("key down") >= 3000);
        for (const auto& e : c.log) CHECK(e.what.rfind("send", 0) != 0);
    });
    test("permission withdrawn mid-start and given back: off first, then a fresh start counted against the hourly limit", [] {
        Bench b; b.modem.allow(true);
        CHECK(b.run_until(M::Setup, 30000));
        b.modem.allow(false); CHECK(b.run_until(M::Down, 30000));
        b.modem.allow(true); CHECK(b.run_until(M::Online, 60000));
        CHECK(b.count("rail off") == 1 && b.count("rail on") == 1);
        for (int i = 0; i < 6; i++) { b.modem.allow(false); b.run(30000); b.modem.allow(true); b.run(60000); }
        CHECK(b.count("rail on") == 4);                         // The limit holds for deliberate cycles too.
        CHECK(b.modem.state() == M::Down);
    });
    // --- H.6 review 2, finding 05.
    test("blind and not allowed: a modem that is running is asked, then switched off with a pulse before the cut", [] {
        for (const bool in_call : {false, true}) {
            Bench b; b.sense_works = false; b.on = true; b.data_mode = in_call;
            CHECK(b.run_until(M::Down, 60000));
            CHECK(b.count("key down") == 1); CHECK(b.when("key up") - b.when("key down") >= 3000);
            CHECK(b.when("rail off") > b.when("key up")); CHECK(!b.modem.off_validated());
            CHECK(b.count("send ATD*99#\r") == 0 && b.count("send ATE0\r") == 0);
            const size_t entries = b.log.size(); b.run(600000); CHECK(b.log.size() == entries);
        }
    });
    test("blind and not allowed: a modem that is off never gets a pulse, which would start it", [] {
        Bench b; b.sense_works = false;
        CHECK(b.run_until(M::Down, 60000));
        CHECK(b.count("key down") == 0); CHECK(b.count("rail off") == 1); CHECK(b.when("rail off") < 12000);
        b.modem.allow(true); CHECK(b.run_until(M::Online, 90000)); // Permission afterwards starts it normally.
    });
    test("blind and the supply about to go: no time to ask, the rail is cut at once; the same when it happens while asking", [] {
        Bench b; b.sense_works = false; b.on = true; b.modem.allow(false, true); b.run(100);
        CHECK(b.count("rail off") == 1); CHECK(b.count("send AT\r") == 0); CHECK(b.count("key down") == 0);
        Bench c; c.sense_works = false; c.on = true; c.answers = false; c.run(2000);
        CHECK(c.count("send AT\r") > 0 && c.count("rail off") == 0);
        c.modem.allow(false, true); c.run(100); CHECK(c.count("rail off") == 1);
    });
    test("the reading comes back while the modem is being asked: it decides", [] {
        for (const bool on : {true, false}) {
            Bench b; b.sense_works = false; b.on = on; b.answers = false; b.run(1500); CHECK(b.count("rail off") == 0);
            b.sense_works = true; CHECK(b.run_until(M::Down, 30000));
            CHECK(b.count("key down") == (on ? 1 : 0)); CHECK(b.modem.off_validated());
        }
    });
    // --- Finding 06.
    test("CONNECT after 35 s is inside the module's 50 s and goes online at the first dial", [] {
        Bench b; b.slow["ATD*99#\r"] = 35000; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 90000));
        CHECK(b.count("send ATD*99#\r") == 1); CHECK(b.modem.fails() == 0);
    });
    test("a dial that is never answered is given up after the module's own limit, and the sequence recovers", [] {
        Bench b; b.slow["ATD*99#\r"] = 70000; b.modem.allow(true);
        CHECK(b.run_until(M::Dial, 60000)); const uint64_t dialled = b.now;
        CHECK(b.run_until(M::Closing, 60000)); CHECK(b.now - dialled >= 50000); CHECK(std::string(b.modem.fault()) == "dial");
        b.slow.clear(); CHECK(b.run_until(M::Online, 90000));
    });
    test("no command is sent while the one before may still be answered", [] {
        Bench b; b.modem.allow(true);
        for (const char* c : {"ATE0\r", "AT+CGDCONT=1,\"IP\",\"internet\"\r", "AT+CPIN?\r", "AT+CEREG?\r"}) b.slow[c] = 5000;
        CHECK(b.run_until(M::Online, 120000));
        CHECK(b.overlaps == 0); CHECK(b.count("send ATE0\r") == 1); CHECK(b.modem.fails() == 0);
    });
    test("hanging up the old call may take ten seconds: ATH goes out once and nothing overtakes it", [] {
        Bench b; b.on = true; b.data_mode = true; b.polls_until_registered = 0; b.slow["ATH\r"] = 10000; b.modem.allow(true);
        CHECK(b.run_until(M::Online, 90000));
        CHECK(b.count("send ATH\r") == 1); CHECK(b.overlaps == 0);
    });
    std::cout << count << " tests, " << failures << " failures\n";
    return failures ? 1 : 0;
}

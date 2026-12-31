// Supply source decode (Rev H.4, GPIO3) and the rules that hang on it.
#include "supply.hpp"
#include <cstring>
#include <iostream>
#include <stdexcept>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (0)
using leaf::Source;

int main() {
    int count = 0, failures = 0;
    auto test = [&](const char* name, auto fn) {
        ++count;
        try { fn(); std::cout << "PASS " << name << '\n'; }
        catch (const std::exception& e) { ++failures; std::cout << "FAIL " << name << ": " << e.what() << '\n'; }
    };
    test("the four nominal levels decode to source and modem state", [] {
        auto s = leaf::decode_sense(0);    CHECK(s.valid && s.source == Source::Usb && !s.modem_on);
        s = leaf::decode_sense(620);       CHECK(s.valid && s.source == Source::Car && !s.modem_on);
        s = leaf::decode_sense(1480);      CHECK(s.valid && s.source == Source::Usb && s.modem_on);
        s = leaf::decode_sense(2060);      CHECK(s.valid && s.source == Source::Car && s.modem_on);
    });
    test("thresholds sit at 0.31, 1.05 and 1.77 V", [] {
        CHECK(leaf::decode_sense(309).source == Source::Usb);  CHECK(leaf::decode_sense(310).source == Source::Car);
        CHECK(!leaf::decode_sense(1049).modem_on);             CHECK(leaf::decode_sense(1050).modem_on);
        CHECK(leaf::decode_sense(1769).source == Source::Usb); CHECK(leaf::decode_sense(1770).source == Source::Car);
    });
    test("a failed conversion or an impossible level is never a valid state", [] {
        CHECK(!leaf::decode_sense(-1).valid); CHECK(leaf::decode_sense(-1).source == Source::Unknown);
        CHECK(!leaf::decode_sense(2401).valid); CHECK(!leaf::decode_sense(3300).valid);
        CHECK(leaf::decode_sense(2400).valid);
    });
    test("a state counts after three agreeing readings; until then the previous one stands", [] {
        leaf::SenseFilter f;
        CHECK(!f.stable().valid && !f.settled());
        f.sample(620); f.sample(620); CHECK(!f.stable().valid);          // Not yet.
        f.sample(620); CHECK(f.stable().valid && f.stable().source == Source::Car && f.settled());
        f.sample(1480);                                                   // On the way from 0.62 V to 2.06 V (modem switching on).
        CHECK(f.stable().source == Source::Car && !f.stable().modem_on && !f.settled());
        f.sample(2060); f.sample(2060); CHECK(!f.stable().modem_on);
        f.sample(2060); CHECK(f.stable().source == Source::Car && f.stable().modem_on);
        f.sample(0); f.sample(0); CHECK(f.stable().source == Source::Car); // Two readings are not enough for USB either.
        f.sample(0); CHECK(f.stable().source == Source::Usb && !f.stable().modem_on);
    });
    test("failed conversions turn a known state into unknown only after three in a row", [] {
        leaf::SenseFilter f; for (int i = 0; i < 3; i++) f.sample(2060);
        f.sample(-1); f.sample(2060); f.sample(-1); f.sample(-1);
        CHECK(f.stable().valid && f.stable().source == Source::Car);
        f.sample(-1); CHECK(!f.stable().valid && f.stable().source == Source::Unknown);
    });
    test("On is refused on USB and with an unknown source; Rev G has no reading and nothing is guessed", [] {
        CHECK(leaf::on_block(Source::Car, true, false) == nullptr);
        CHECK(!std::strcmp(leaf::on_block(Source::Usb, true, false), "usb_power"));
        CHECK(!std::strcmp(leaf::on_block(Source::Unknown, true, false), "supply_unknown"));
        CHECK(leaf::on_block(Source::Unknown, false, false) == nullptr);  // Rev G: the 12 V limit alone decides.
        CHECK(leaf::on_block(Source::Usb, false, false) == nullptr);
        CHECK(!std::strcmp(leaf::on_block(Source::Car, true, true), "bench_mode"));
        CHECK(!std::strcmp(leaf::on_block(Source::Unknown, false, true), "bench_mode"));
        for (const char* why : {"usb_power", "supply_unknown", "bench_mode"}) {
            const std::string text = leaf::on_block_text(why);
            CHECK(!text.empty() && text.size() < 160);
            CHECK(text.find('"') == std::string::npos && text.find('\\') == std::string::npos);
        }
    });
    test("names for the status", [] {
        CHECK(!std::strcmp(leaf::source_name(Source::Car, true, false), "car"));
        CHECK(!std::strcmp(leaf::source_name(Source::Usb, true, false), "usb"));
        CHECK(!std::strcmp(leaf::source_name(Source::Unknown, true, false), "unknown"));
        CHECK(!std::strcmp(leaf::source_name(Source::Car, false, false), "not_indicated"));
        CHECK(!std::strcmp(leaf::source_name(Source::Car, true, true), "bench"));
    });
    test("the modem runs on the car supply unless it is about to go, on USB only by build option", [] {
        CHECK(leaf::lte_allowed(Source::Car, false, false, false));
        CHECK(!leaf::lte_allowed(Source::Car, true, false, true));
        CHECK(!leaf::lte_allowed(Source::Usb, false, false, true));
        CHECK(leaf::lte_allowed(Source::Usb, false, true, false));
        CHECK(leaf::lte_allowed(Source::Usb, true, true, false));        // On USB the 12 V reading says nothing about the supply.
        CHECK(!leaf::lte_allowed(Source::Unknown, false, true, false));  // Never started on an unknown source...
        CHECK(leaf::lte_allowed(Source::Unknown, false, false, true));   // ...and not stopped by a spell of bad readings.
    });
    test("the newest source reading is compared with the filtered one; a modem being switched does not count", [] {
        leaf::SenseFilter f; CHECK(!f.source_agrees());
        for (int i = 0; i < 3; i++) f.sample(620);
        CHECK(f.source_agrees()); f.sample(2060); CHECK(f.source_agrees());   // Car both times, the modem came on.
        f.sample(0); CHECK(!f.source_agrees()); CHECK(f.stable().source == leaf::Source::Car);
        f.sample(-1); CHECK(!f.source_agrees());
    });
    std::cout << count << " tests, " << failures << " failures\n";
    return failures ? 1 : 0;
}

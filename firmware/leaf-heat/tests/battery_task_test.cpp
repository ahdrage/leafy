#include "control.hpp"
#include "supply.hpp"
#include <atomic>
#include <iostream>
#include <stdexcept>
#include <vector>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (0)
static bool can_write = true;                     // The commissioning lock; a build setting in the firmware.
#define LEAF_CAN_WRITE_ENABLED can_write
#define LEAF_MIN_HEAT_VPWR 12.2f
#define LEAF_VPWR_VALID_MIN 9.0f
static float shutdown_vpwr;                       // 0 on Rev G, 11.95 V on Rev H.
#define LEAF_SHUTDOWN_VPWR shutdown_vpwr
#define ESP_ERR_INVALID_STATE 1
#define ESP_ERR_TIMEOUT 2
#define ESP_ERR_NOT_FINISHED 3
#define pdTRUE 1
#define pdMS_TO_TICKS(x) ((x) * 100 / 1000)
struct Request { bool on; uint64_t expires_ms; };
struct EndSimulation {};
struct Input { uint64_t at; Request request; };
struct Voltage { uint64_t at; int mv; bool ok = true; };  // ok = false: the conversion failed.
struct Sent { uint64_t at; leaf::Frame frame; };
static uint64_t clock_ms, end_ms, failed_wake_at, failed_climate_from = UINT64_MAX, failed_climate_at = UINT64_MAX;
static int requests;
static std::atomic<bool> busy, heat_requested, battery_ok, battery_valid, supply_critical, restart_uncertain;
static std::atomic<int> vpwr_mv, last_error, auto_off_seconds;
// Stand-ins for what lies outside the control task: the supply source (Rev H) and the heat mark in flash.
static leaf::Source source; static bool indicated;
static const char* supply_block() { return leaf::on_block(source, indicated, false); }
static void supply_sample() {}
static bool supply_fast() { return false; }
static bool source_agrees;                        // Rev H: the newest reading of the source says the same as the filtered one.
[[maybe_unused]] static bool supply_agrees() { return source_agrees; }
static bool flash_mark; static int flash_error; static unsigned readings; static uint64_t flash_ms;
struct MarkWrite { uint64_t at; bool set; size_t frames_before; };
static std::vector<MarkWrite> mark_writes;
static std::vector<Input> inputs;
static std::vector<Voltage> voltages;
static std::vector<Sent> sent;
static uint64_t now_ms() { return clock_ms; }
static bool can_send(const leaf::Frame& frame) {
    sent.push_back({clock_ms, frame});
    if (frame.id == 0x56e && (clock_ms >= failed_climate_from || clock_ms == failed_climate_at)) return false;
    return !(clock_ms == failed_wake_at && frame.id == 0x679);
}
static void can_stop() {}
static leaf::Reading read_vpwr() {
    leaf::Reading r{true, 0}; ++readings;
    for (const auto& v : voltages) if (clock_ms >= v.at) r = {v.ok, v.ok ? v.mv : 0};
    return r;
}
static bool heat_mark_read() { return flash_mark; }
static int heat_mark_write(bool set) {
    clock_ms += flash_ms;                         // The write takes time, and the supply can fall meanwhile.
    if (flash_error) return flash_error;
    flash_mark = set; mark_writes.push_back({clock_ms, set, sent.size()}); return 0;
}
static int xQueueReceive(int, Request* request, int) {
    for (const auto& input : inputs) {
        if (input.at == clock_ms) { *request = input.request; return pdTRUE; }
    }
    return 0;
}
static void vTaskDelay(int ticks) {
    CHECK(ticks > 0);
    clock_ms += ticks * 10;
    if (clock_ms >= end_ms) throw EndSimulation{};
}

#include "request_outcome.inc"
#include "control_task.inc"

// Every run is a start of the board. restart = true keeps what the previous run left in flash.
static void run(std::vector<Voltage> voltage, std::vector<Input> input,
                uint64_t end = 40000, uint64_t fail_at = UINT64_MAX, bool restart = false) {
    voltages = voltage; inputs = input; sent.clear(); clock_ms = 0;
    end_ms = end; failed_wake_at = fail_at;
    busy = false; heat_requested = false; battery_ok = false; vpwr_mv = 0; last_error = 0;
    battery_valid = false; supply_critical = false; restart_uncertain = false; readings = 0; mark_writes.clear();
    if (!restart) flash_mark = false;
    try { control_task(nullptr); } catch (const EndSimulation&) {}
}
static void defaults() { can_write = true; shutdown_vpwr = 0; source = leaf::Source::Unknown; indicated = false; source_agrees = true; flash_error = 0; flash_ms = 0; flash_mark = false; failed_climate_at = UINT64_MAX; }
static int wake_count(uint64_t begin, uint64_t end) {
    int count = 0; for (const auto& s : sent) if (s.at >= begin && s.at < end && s.frame.id == 0x679) ++count; return count;
}
static uint64_t first_frame(uint32_t id, uint8_t byte = 0) {
    for (const auto& s : sent) if (s.frame.id == id && (id != 0x56e || s.frame.data[0] == byte)) return s.at;
    return UINT64_MAX;
}
static int climate_count(uint8_t byte, uint64_t begin, uint64_t end) {
    int count = 0;
    for (const auto& s : sent)
        if (s.at >= begin && s.at < end && s.frame.id == 0x56e && s.frame.data[0] == byte) ++count;
    return count;
}

int main() {
    int count = 0, failures = 0;
    auto test = [&](const char* name, auto fn) {
        ++count; defaults();
        try { fn(); std::cout << "PASS " << name << '\n'; }
        catch (const std::exception& e) { ++failures; std::cout << "FAIL " << name << ": " << e.what() << '\n'; }
    };
    const std::vector<Voltage> two_sessions{{0,12600},{5000,12100},{18000,12300},{24000,12100}};
    test("control task publishes countdown from the actual timer", [] {
        auto_off_seconds=-1;
        run({{0,12600}},{{20,{true,1020}}},2020);
        CHECK(auto_off_seconds==899);
        run({{0,12600}}, {},2020);CHECK(auto_off_seconds==-1);
    });
    test("low-battery Off re-arms after partial recovery and a new On", [&] {
        run(two_sessions, {{20,{true,1020}}, {19000,{true,20000}}});
        CHECK(climate_count(0x56, 0, 19000) == 24);
        CHECK(climate_count(0x4e, 19000, 24000) == 24);
        CHECK(climate_count(0x56, 24000, 34000) == 0);
        CHECK(climate_count(0x56, 34000, 40000) == 24);
        CHECK(!heat_requested);
    });
    test("uncertain On with failed wake still re-arms low-battery Off", [&] {
        run(two_sessions, {{20,{true,1020}}, {19000,{true,20000}}}, 40000, 19000);
        CHECK(climate_count(0x4e, 19000, 40000) == 0);
        CHECK(climate_count(0x56, 34000, 40000) == 24);
        CHECK(!heat_requested);
    });
    test("new heating session receives its own ten-second low-voltage interval", [] {
        run({{0,12600},{5000,12100},{9000,12300},{11000,12100}},
            {{20,{true,1020}}, {10000,{true,11000}}}, 27000);
        CHECK(climate_count(0x56, 0, 21000) == 0);
        CHECK(climate_count(0x56, 21000, 27000) == 24);
    });
    test("rejected low-voltage and expired On requests cannot postpone Off", [] {
        run({{0,12600},{5000,12100}},
            {{20,{true,1020}}, {8000,{true,9000}}, {12000,{true,11000}}}, 21000);
        CHECK(climate_count(0x56, 0, 15000) == 0);
        CHECK(climate_count(0x56, 15000, 21000) == 24);
        CHECK(!heat_requested);
    });
    test("On rejected while a sequence is busy cannot reset the low-voltage interval", [] {
        run({{0,12600},{1000,12100},{2000,12300},{3000,12100}},
            {{20,{true,1020}}, {2100,{true,3100}}}, 15000);
        CHECK(climate_count(0x56, 0, 11000) == 0);
        CHECK(climate_count(0x56, 11000, 13620) == 24);
        CHECK(!heat_requested);
    });
    test("failed low-battery Off is attempted once per low-voltage episode", [] {
        run({{0,12600},{5000,12100}}, {{20,{true,1020}}}, 40000, 15020);
        int wakes = 0;
        for (const auto& s : sent) if (s.at >= 15000 && s.frame.id == 0x679) ++wakes;
        CHECK(wakes == 1);
        CHECK(heat_requested);  // Failed Off must not claim the heater is off.
    });
    test("each request taken off the queue is counted and its outcome published", [] {
        unsigned before = requests_handled;
        run({{0,12600}}, {{20,{true,1020}}}, 2020);
        CHECK(requests_handled == before + 1); CHECK(last_request_outcome == REQUEST_STARTED); CHECK(last_error == 0);
        before = requests_handled;
        run({{0,12600}}, {{40,{true,30}}}, 2020);            // Taken 10 ms after its window closed.
        CHECK(requests_handled == before + 1); CHECK(last_request_outcome == REQUEST_EXPIRED);
        CHECK(last_error == ESP_ERR_TIMEOUT); CHECK(sent.empty()); CHECK(!heat_requested);
        run({{0,12000}}, {{20,{true,1020}}}, 2020);          // Low voltage.
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty()); CHECK(!heat_requested);
        run({{0,12600}}, {{20,{true,1020}}}, 2020, 20);      // Wake frame fails.
        CHECK(last_request_outcome == REQUEST_SEND_FAILED); CHECK(last_error == ESP_ERR_INVALID_STATE);
        CHECK(heat_requested); CHECK(auto_off_seconds > 890);  // Uncertain: the Off timer runs all the same.
        run({{0,12000}}, {{20,{false,0}}}, 4000);            // Off needs neither voltage nor a window.
        CHECK(last_request_outcome == REQUEST_STARTED); CHECK(climate_count(0x56, 0, 4000) == 24);
    });
    test("a sequence that stops midway leaves an error in the status until the next request", [] {
        failed_climate_from = 500;
        run({{0,12600}}, {{20,{true,1020}}}, 2020);
        failed_climate_from = UINT64_MAX;
        CHECK(last_request_outcome == REQUEST_STARTED);      // It did start...
        CHECK(!busy); CHECK(heat_requested);                 // ...and stopped early with the request still standing.
        CHECK(last_error == ESP_ERR_NOT_FINISHED);
        run({{0,12600}}, {{20,{true,1020}}}, 6000);          // A complete sequence reports no error.
        CHECK(!busy); CHECK(last_error == 0);
    });
    // --- H.3 review point 07: supply source and battery validity are separate things.
    test("a failed 12 V conversion is 'unknown': On is refused, and it never triggers the fast shutdown", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 0, false}}, {{20, {true, 1020}}}, 3000);
        CHECK(!battery_valid && !battery_ok); CHECK(vpwr_mv == 0); CHECK(!supply_critical);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty()); CHECK(!flash_mark);
        // Heat requested, then the conversion starts failing: Off after the usual ten seconds, not at once.
        run({{0, 12600}, {5000, 0, false}}, {{20, {true, 1020}}}, 20000);
        CHECK(climate_count(0x56, 0, 15000) == 0); CHECK(climate_count(0x56, 15000, 20000) == 24);
        CHECK(!supply_critical);
    });
    test("a reading below a car battery is not valid either, and blocks On", [] {
        run({{0, 3500}}, {{20, {true, 1020}}}, 3000);          // What a board fed from elsewhere may show.
        CHECK(!battery_valid && !battery_ok); CHECK(vpwr_mv == 3500);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty());
        run({{0, 11000}}, {}, 3000); CHECK(battery_valid && !battery_ok);   // A real but low battery.
    });
    test("Rev H on USB power: On is refused whatever the 12 V reading says; Off still goes out", [] {
        indicated = true; source = leaf::Source::Usb;
        run({{0, 13800}}, {{20, {true, 1020}}}, 3000);         // Both supplies connected, multiplexer on USB.
        CHECK(battery_ok); CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty()); CHECK(!flash_mark);
        run({{0, 0}}, {{20, {false, 0}}}, 4000);
        CHECK(last_request_outcome == REQUEST_STARTED); CHECK(climate_count(0x56, 0, 4000) == 24);
        source = leaf::Source::Unknown;                        // No valid source reading: the same lock.
        run({{0, 13800}}, {{20, {true, 1020}}}, 3000);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty());
        source = leaf::Source::Car;
        run({{0, 13800}}, {{20, {true, 1020}}}, 3000);
        CHECK(last_request_outcome == REQUEST_STARTED);
        run({{0, 12100}}, {{20, {true, 1020}}}, 3000);         // The car supply does not lift the voltage limit.
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty());
    });
    test("Rev G has no source reading: nothing is inferred and the 12 V limit decides as before", [] {
        indicated = false; source = leaf::Source::Unknown;
        run({{0, 12600}}, {{20, {true, 1020}}}, 3000); CHECK(last_request_outcome == REQUEST_STARTED);
        run({{0, 3000}}, {{20, {true, 1020}}}, 3000);  CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty());
    });
    // --- H.3 review point 08: time for a real shutdown.
    test("Rev H: three readings below the shutdown level send Off at once instead of after ten seconds", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 13800}, {5000, 11900}}, {{20, {true, 1020}}}, 20000);
        const uint64_t wake = [] { for (const auto& s : sent) if (s.at >= 5000 && s.frame.id == 0x679) return s.at; return UINT64_MAX; }();
        CHECK(wake >= 5200 && wake <= 5300);                   // Third reading, at ten readings a second.
        CHECK(climate_count(0x56, 5000, 8000) == 24);          // The whole Off is out 2.7 s after the drop.
        CHECK(climate_count(0x56, 8000, 20000) == 0);          // Once per episode: the ten-second rule adds no second Off.
        CHECK(supply_critical); CHECK(!heat_requested); CHECK(!flash_mark);
    });
    test("Rev H: a dip below the shutdown level for fewer than three readings changes nothing", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 13800}, {5000, 11900}, {5200, 13800}}, {{20, {true, 1020}}}, 20000);
        CHECK(climate_count(0x56, 0, 20000) == 0); CHECK(!supply_critical); CHECK(heat_requested);
    });
    test("Rev H: the critical state is held until the supply is 0.15 V above the shutdown level again", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 13800}, {2000, 11900}, {6000, 12050}}, {}, 9000);  CHECK(supply_critical);
        run({{0, 13800}, {2000, 11900}, {6000, 12150}}, {}, 9000);  CHECK(!supply_critical);
        run({{0, 13800}, {2000, 11900}, {6000, 0, false}}, {}, 9000); CHECK(supply_critical);  // A failed reading releases nothing.
    });
    test("Rev G: no shutdown level, the ten-second rule alone applies", [] {
        run({{0, 13800}, {5000, 11000}}, {{20, {true, 1020}}}, 20000);
        CHECK(climate_count(0x56, 0, 15000) == 0); CHECK(climate_count(0x56, 15000, 20000) == 24);
        CHECK(!supply_critical);
    });
    test("the 12 V input is read ten times a second while a heat request stands, once a second when parked", [] {
        run({{0, 12600}}, {}, 10000); CHECK(readings >= 10 && readings <= 11);
        run({{0, 12600}}, {{20, {true, 1020}}}, 10000); CHECK(readings >= 99 && readings <= 102);
    });
    test("the heat mark is in flash before the first frame of an On and gone after a complete Off", [] {
        run({{0, 12600}}, {{20, {true, 1020}}, {6000, {false, 0}}}, 10000);
        CHECK(mark_writes.size() == 2);
        CHECK(mark_writes[0].set && mark_writes[0].at == 20 && mark_writes[0].frames_before == 0);
        CHECK(first_frame(0x679) == 20);
        CHECK(!mark_writes[1].set); CHECK(mark_writes[1].at >= 8400 && mark_writes[1].at <= 8500); // After the 24th Off frame.
        CHECK(!flash_mark);
        run({{0, 12600}}, {{20, {true, 1020}}, {5000, {true, 6000}}}, 10000);   // An extension writes nothing new.
        CHECK(mark_writes.size() == 1); CHECK(flash_mark);
    });
    test("an On that is not sent leaves no mark; one whose first frame failed keeps it", [] {
        run({{0, 12000}}, {{20, {true, 1020}}}, 3000);   CHECK(mark_writes.empty()); CHECK(!flash_mark);  // Low voltage.
        run({{0, 12600}}, {{40, {true, 30}}}, 3000);     CHECK(mark_writes.empty()); CHECK(!flash_mark);  // Expired.
        run({{0, 12600}}, {{20, {true, 1020}}}, 3000, 20); CHECK(flash_mark); CHECK(heat_requested);      // Wake frame failed: uncertain.
    });
    test("no record, no On: a flash error refuses the On and nothing is sent", [] {
        flash_error = 4357;
        run({{0, 12600}}, {{20, {true, 1020}}}, 3000);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(last_error == 4357); CHECK(sent.empty()); CHECK(!heat_requested);
        run({{0, 12600}}, {{20, {false, 0}}}, 4000);     // Off does not depend on the flash.
        CHECK(last_request_outcome == REQUEST_STARTED); CHECK(climate_count(0x56, 0, 4000) == 24);
    });
    test("restart with the mark set: reported, and the one Off the lost timer owed goes out", [] {
        run({{0, 12600}}, {{20, {true, 1020}}}, 5000);   CHECK(flash_mark);   // Power is lost here, 5 s into the session.
        run({{0, 12900}}, {}, 2500, UINT64_MAX, true);
        CHECK(restart_uncertain); CHECK(heat_requested); CHECK(sent.empty()); CHECK(auto_off_seconds == 1);
        run({{0, 12900}}, {}, 10000, UINT64_MAX, true);
        CHECK(first_frame(0x679) >= 3000 && first_frame(0x679) <= 3100);
        CHECK(climate_count(0x56, 0, 10000) == 24); CHECK(climate_count(0x4e, 0, 10000) == 0);
        CHECK(!flash_mark); CHECK(!restart_uncertain); CHECK(!heat_requested);
        run({{0, 12900}}, {}, 10000, UINT64_MAX, true);  // The next start is an ordinary one.
        CHECK(sent.empty()); CHECK(!restart_uncertain);
    });
    test("restart with the mark set and no valid 12 V reading: nothing is sent and the uncertainty stays", [] {
        flash_mark = true;
        run({{0, 0, false}}, {}, 20000, UINT64_MAX, true);
        CHECK(sent.empty()); CHECK(restart_uncertain); CHECK(flash_mark); CHECK(!heat_requested);
        run({{0, 0, false}, {8000, 12900}}, {}, 20000, UINT64_MAX, true);   // The reading comes back: Off 3 s later.
        CHECK(first_frame(0x679) >= 11000 && first_frame(0x679) <= 12100);
        CHECK(climate_count(0x56, 0, 20000) == 24); CHECK(!flash_mark); CHECK(!restart_uncertain);
    });
    test("an Off asked for before the restart Off could go out settles it when sent in full", [] {
        flash_mark = true;                               // No valid 12 V reading, so the automatic Off waits.
        run({{0, 0, false}, {12000, 12900}}, {{2000, {false, 0}}}, 25000, UINT64_MAX, true);
        CHECK(climate_count(0x56, 2000, 5000) == 24); CHECK(climate_count(0x56, 5000, 25000) == 0);  // No second Off later.
        CHECK(!flash_mark); CHECK(!restart_uncertain);
        flash_mark = true;                               // The same Off, but its wake frame fails: still owed.
        run({{0, 0, false}, {12000, 12900}}, {{2000, {false, 0}}}, 25000, 2000, true);
        CHECK(climate_count(0x56, 0, 12000) == 0); CHECK(climate_count(0x56, 12000, 25000) == 24);
        CHECK(!flash_mark); CHECK(!restart_uncertain);
    });
    test("restart Off that cannot be sent: one attempt, and the request stays marked as uncertain", [] {
        flash_mark = true;
        run({{0, 12900}}, {}, 30000, 3000, true);        // The wake frame at 3 s fails.
        int wakes = 0; for (const auto& s : sent) if (s.frame.id == 0x679) ++wakes;
        CHECK(wakes == 1); CHECK(climate_count(0x56, 0, 30000) == 0);
        CHECK(restart_uncertain); CHECK(flash_mark); CHECK(heat_requested); CHECK(auto_off_seconds == 0);
        flash_mark = true;                               // The user's own Off then settles it.
        run({{0, 12900}}, {{10000, {false, 0}}}, 30000, 3000, true);
        CHECK(climate_count(0x56, 10000, 30000) == 24); CHECK(!restart_uncertain); CHECK(!flash_mark);
    });
    test("restart with the mark set and CAN locked: nothing is sent, the mark and the uncertainty stay", [] {
        flash_mark = true; can_write = false;
        run({{0, 12900}}, {{5000, {false, 0}}, {9000, {true, 10000}}}, 20000, UINT64_MAX, true);
        CHECK(sent.empty()); CHECK(restart_uncertain); CHECK(flash_mark); CHECK(mark_writes.empty());
    });
    test("a new On after such a restart is an ordinary request again", [] {
        flash_mark = true;
        run({{0, 12900}}, {{1000, {true, 2000}}}, 6000, UINT64_MAX, true);
        CHECK(climate_count(0x4e, 1000, 6000) == 24); CHECK(climate_count(0x56, 0, 6000) == 0);
        CHECK(!restart_uncertain); CHECK(flash_mark); CHECK(heat_requested); CHECK(auto_off_seconds > 890);
    });
    // --- H.6 review 2, finding 01.
    test("the owed restart Off survives a manual Off that fails while the 12 V reading turns valid", [] {
        flash_mark = true; failed_climate_at = 1300;           // The fifth frame of the manual Off.
        run({{0, 0, false}, {1000, 12900}}, {{800, {false, 0}}}, 3000, UINT64_MAX, true);
        CHECK(flash_mark); CHECK(restart_uncertain);           // Not settled: the warning stands.
        flash_mark = true;
        run({{0, 0, false}, {1000, 12900}}, {{800, {false, 0}}}, 30000, UINT64_MAX, true);
        CHECK(climate_count(0x56, 1320, 30000) == 24); CHECK(wake_count(1320, 30000) == 1);
        CHECK(!flash_mark); CHECK(!restart_uncertain); CHECK(!heat_requested);
    });
    test("the owed restart Off is never lost, whenever the reading turns valid", [] {
        for (uint64_t valid = 100; valid <= 4100; valid += 100) {
            flash_mark = true; failed_climate_at = 1300;
            run({{0, 0, false}, {valid, 12900}}, {{800, {false, 0}}}, 30000, UINT64_MAX, true);
            CHECK(climate_count(0x56, 1320, 30000) == 24); CHECK(!restart_uncertain);
        }
    });
    // --- Finding 02.
    test("On is decided on a reading taken now, not on one up to a second old", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 12600}, {400, 11500}}, {{600, {true, 1600}}}, 5000);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty()); CHECK(mark_writes.empty()); CHECK(!heat_requested);
    });
    test("a supply that falls during the flash write stops the On before its first frame", [] {
        flash_ms = 40;
        run({{0, 12600}, {620, 11500}}, {{600, {true, 1600}}}, 5000);
        CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty()); CHECK(!heat_requested);
        CHECK(!flash_mark); CHECK(!restart_uncertain);         // The mark goes again: nothing was sent.
    });
    test("an On that expires during the flash write is not sent either", [] {
        flash_ms = 100;
        run({{0, 12600}}, {{600, {true, 640}}}, 5000);
        CHECK(last_request_outcome == REQUEST_EXPIRED); CHECK(sent.empty()); CHECK(!heat_requested); CHECK(!flash_mark);
    });
    test("fast sampling starts with the On itself", [] {
        shutdown_vpwr = 11.95f;
        run({{0, 12600}, {700, 11500}}, {{600, {true, 1600}}}, 5000);
        CHECK(last_request_outcome == REQUEST_STARTED);
        CHECK(wake_count(620, 921) == 1);                      // Third low reading at 900 ms at the latest.
        CHECK(!heat_requested);
    });
    test("Rev H: On is refused while the newest source reading disagrees with the filtered one; Off is not", [] {
        indicated = true; source = leaf::Source::Car; source_agrees = false;
        run({{0, 13800}}, {{20, {true, 1020}}}, 3000); CHECK(last_request_outcome == REQUEST_REFUSED); CHECK(sent.empty());
        run({{0, 13800}}, {{20, {false, 0}}}, 4000);   CHECK(climate_count(0x56, 0, 4000) == 24);
    });
    // --- Finding 04.
    test("a running Off that fails leaves the low-voltage trigger and the timer their own attempt", [] {
        failed_climate_at = 15200;                             // Off at 13200, the trigger is due at 15020.
        run({{0, 12600}, {5000, 12100}}, {{20, {true, 1020}}, {13200, {false, 0}}}, 40000);
        CHECK(wake_count(13220, 40000) == 1); CHECK(climate_count(0x56, 15220, 40000) == 24); CHECK(!heat_requested);
        failed_climate_at = 900120;                            // Off at 898020, the timer is due at 900020.
        run({{0, 12600}}, {{20, {true, 1020}}, {898020, {false, 0}}}, 910000);
        CHECK(wake_count(898040, 910000) == 1); CHECK(climate_count(0x56, 900140, 910000) == 24); CHECK(!heat_requested);
    });
    test("the timer and the low-voltage trigger leave a running Off to finish: 24 frames, one wake", [] {
        run({{0, 12600}}, {{20, {true, 1020}}, {898020, {false, 0}}}, 910000);
        CHECK(climate_count(0x56, 0, 910000) == 24); CHECK(wake_count(1000, 910000) == 1); CHECK(!heat_requested);
        run({{0, 12600}, {5000, 12100}}, {{20, {true, 1020}}, {13200, {false, 0}}}, 30000);
        CHECK(climate_count(0x56, 0, 30000) == 24); CHECK(wake_count(1000, 30000) == 1); CHECK(!heat_requested); CHECK(!flash_mark);
        run({{0, 12600}}, {{20, {false, 0}}, {1020, {false, 0}}}, 10000);   // Two taps.
        CHECK(climate_count(0x56, 0, 10000) == 24); CHECK(last_request_outcome == REQUEST_STARTED);
    });
    std::cout << count << " tests, " << failures << " failures\n";
    return failures ? 1 : 0;
}

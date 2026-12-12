// The relay's command intake, compiled from the production source: submit() and relay_execute().
// The control task is simulated: it takes the queued request after `take_after_ms` and publishes
// the outcome the test scripted, exactly as control_task() does (see battery_task_test.cpp for that half).
#include "control.hpp"
#include "supply.hpp"
#include <atomic>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (0)
static bool can_enabled = true;
#define LEAF_CAN_WRITE_ENABLED can_enabled
#define pdTRUE 1
#define pdMS_TO_TICKS(x) ((x) / 10)
struct Request { bool on; uint64_t expires_ms; };
static std::atomic<bool> busy{false}, heat_requested{false}, battery_ok{true};
static uint64_t clock_ms = 1000;
static uint64_t now_ms() { return clock_ms; }
static int requests;                       // Stands in for the queue handle.
static bool queued = false; static Request queue_slot{};
static int xQueueSend(int, const Request* r, int) { if (queued) return 0; queue_slot = *r; queued = true; return pdTRUE; }
static void xQueueOverwrite(int, const Request* r) { queue_slot = *r; queued = true; }
static leaf::Source source = leaf::Source::Car;   // Rev H: what the multiplexer status says.
static const char* supply_block() { return leaf::on_block(source, true, false); }

#include "request_outcome.inc"

static uint64_t take_after_ms = 20, queued_at = 0; static int scripted = REQUEST_STARTED; static int taken = 0;
static Request last_taken{};
static void vTaskDelay(int ticks) {
    CHECK(ticks > 0);
    clock_ms += ticks * 10;
    if (!queued) return;
    if (!queued_at) queued_at = clock_ms - ticks * 10;
    if (clock_ms - queued_at < take_after_ms) return;
    queued = false; queued_at = 0; last_taken = queue_slot; ++taken;
    int outcome = queue_slot.on && clock_ms > queue_slot.expires_ms ? REQUEST_EXPIRED : scripted;
    if (outcome == REQUEST_STARTED) { busy = true; heat_requested = queue_slot.on; }
    if (outcome == REQUEST_SEND_FAILED && queue_slot.on) heat_requested = true;
    last_request_outcome = outcome; ++requests_handled;
}

#include "submit.inc"
#include "relay_execute.inc"

static void reset() {
    can_enabled = true; busy = false; heat_requested = false; battery_ok = true; queued = false; queued_at = 0;
    source = leaf::Source::Car;
    take_after_ms = 20; scripted = REQUEST_STARTED; taken = 0; clock_ms += 100000;
}
static bool reason_is(const RelayAnswer& a, const char* expected) {
    return expected ? a.reason && std::strcmp(a.reason, expected) == 0 : a.reason == nullptr;
}

int main() {
    int count = 0, failures = 0;
    auto test = [&](const char* name, auto fn) {
        ++count; reset();
        try { fn(); std::cout << "PASS " << name << '\n'; }
        catch (const std::exception& e) { ++failures; std::cout << "FAIL " << name << ": " << e.what() << '\n'; }
    };
    test("fresh relayed On is queued with the usual one-second window and answered once it has started", [] {
        const uint64_t at = clock_ms;
        const RelayAnswer a = relay_execute({true, true, 9000, 500, false}, 700);
        CHECK(a.status == 202); CHECK(reason_is(a, nullptr)); CHECK(taken == 1);
        CHECK(last_taken.on); CHECK(last_taken.expires_ms == at + 1000);
    });
    test("relayed On without an expiry (older server) is refused and never queued", [] {
        const RelayAnswer a = relay_execute({true, false, 0, 0, false}, 100);
        CHECK(a.status == 409); CHECK(reason_is(a, "no_expiry")); CHECK(!queued); CHECK(taken == 0);
    });
    test("relayed On that is too old on arrival is refused and never queued", [] {
        RelayAnswer a = relay_execute({true, true, 300, 0, false}, 400);
        CHECK(a.status == 409); CHECK(reason_is(a, "expired")); CHECK(!queued); CHECK(taken == 0);
        a = relay_execute({true, true, 3000, 0, false}, 13300);  // Reply sat in transit past the server's timeout.
        CHECK(a.status == 409); CHECK(reason_is(a, "expired")); CHECK(taken == 0);
        a = relay_execute({true, true, 9000, 5000, false}, 1000); // Timing that does not add up.
        CHECK(a.status == 409); CHECK(reason_is(a, "expired")); CHECK(taken == 0);
    });
    test("the queue window is never longer than the time the On has left", [] {
        const uint64_t at = clock_ms;
        const RelayAnswer a = relay_execute({true, true, 600, 0, false}, 200);  // 600 - 212 = 388 ms left.
        CHECK(a.status == 202); CHECK(last_taken.expires_ms == at + 388);
    });
    test("an On that outlives its window inside the board is reported expired, not accepted", [] {
        take_after_ms = 60;
        const RelayAnswer a = relay_execute({true, true, 240, 0, false}, 200);  // 28 ms left, taken after 60 ms.
        CHECK(a.status == 409); CHECK(reason_is(a, "expired")); CHECK(taken == 1); CHECK(!heat_requested);
    });
    test("Off needs no expiry, passes with low voltage and replaces a waiting On", [] {
        battery_ok = false;
        RelayAnswer a = relay_execute({false, false, 0, 0, false}, 39000);
        CHECK(a.status == 202); CHECK(taken == 1); CHECK(!last_taken.on);
        reset(); const char* m; take_after_ms = 100000;
        CHECK(submit(true, &m) == 202); CHECK(queued && queue_slot.on);
        take_after_ms = 20;
        a = relay_execute({false, false, 0, 0, false}, 100);
        CHECK(a.status == 202); CHECK(taken == 1); CHECK(!last_taken.on);
    });
    test("relayed On while heat is already requested needs extend; Off does not", [] {
        heat_requested = true;
        RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 409); CHECK(reason_is(a, "already_requested")); CHECK(taken == 0);
        a = relay_execute({true, true, 9000, 0, true}, 100);
        CHECK(a.status == 202); CHECK(taken == 1);
        reset(); heat_requested = true;
        a = relay_execute({false, false, 0, 0, false}, 100);
        CHECK(a.status == 202); CHECK(taken == 1);
    });
    test("the local page's On stays deliberate; the API bridge can ask for only-if-idle", [] {
        heat_requested = true; const char* m; const char* why;
        CHECK(submit(true, &m) == 202); queued = false;
        CHECK(submit(true, &m, &why, 1000, true) == 409); CHECK(std::strcmp(why, "already_requested") == 0); CHECK(!queued);
        CHECK(submit(false, &m, &why, 1000, true) == 202); CHECK(why == nullptr);
    });
    test("a request the control task could not start is reported as not started", [] {
        scripted = REQUEST_REFUSED;
        const RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 409); CHECK(reason_is(a, "not_started"));
    });
    test("frames that failed at the start are reported as a failure that is not a rejection", [] {
        scripted = REQUEST_SEND_FAILED;
        RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 500); CHECK(reason_is(a, "send_failed")); CHECK(heat_requested);
        a = relay_execute({false, false, 0, 0, false}, 100);
        CHECK(a.status == 500); CHECK(reason_is(a, "send_failed"));
    });
    test("locked board and low voltage answer as before, and a slow control task still gets 202", [] {
        can_enabled = false;
        RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 403); CHECK(taken == 0);
        reset(); battery_ok = false;
        a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 409); CHECK(reason_is(a, nullptr)); CHECK(taken == 0);
        reset(); take_after_ms = 5000; const uint64_t at = clock_ms;
        a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 202); CHECK(taken == 0); CHECK(clock_ms - at == 200);
    });
    test("on USB power, or with the supply source unknown, On is refused with its reason and never queued; Off passes", [] {
        source = leaf::Source::Usb;
        RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
        CHECK(a.status == 409); CHECK(reason_is(a, "usb_power")); CHECK(!queued); CHECK(taken == 0);
        CHECK(std::string(a.message).find("USB") != std::string::npos);
        a = relay_execute({true, true, 9000, 0, true}, 100);      // An extension is an On too.
        CHECK(a.status == 409); CHECK(reason_is(a, "usb_power")); CHECK(taken == 0);
        a = relay_execute({false, false, 0, 0, false}, 100);
        CHECK(a.status == 202); CHECK(taken == 1); CHECK(!last_taken.on);
        reset(); source = leaf::Source::Unknown; const char* m; const char* why;
        CHECK(submit(true, &m, &why) == 409); CHECK(std::strcmp(why, "supply_unknown") == 0); CHECK(!queued);
        CHECK(submit(false, &m, &why) == 202); CHECK(why == nullptr);
        reset(); source = leaf::Source::Usb; can_enabled = false;  // The commissioning lock still answers first.
        CHECK(submit(true, &m, &why) == 403);
    });
    test("fixed answer texts are safe inside the JSON result", [] {
        for (int outcome : {REQUEST_STARTED, REQUEST_REFUSED, REQUEST_SEND_FAILED}) {
            reset(); scripted = outcome;
            const RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
            const std::string text = a.message;
            CHECK(text.find('"') == std::string::npos); CHECK(text.find('\\') == std::string::npos);
            CHECK(text.size() < 160);
        }
        for (leaf::Source held : {leaf::Source::Usb, leaf::Source::Unknown}) {   // The supply refusals too.
            reset(); source = held;
            const RelayAnswer a = relay_execute({true, true, 9000, 0, false}, 100);
            const std::string text = a.message, why = a.reason ? a.reason : "";
            CHECK(a.status == 409); CHECK(!why.empty()); CHECK(why.size() <= 40);   // The server keeps 40 characters.
            CHECK(text.find('"') == std::string::npos); CHECK(text.find('\\') == std::string::npos);
            CHECK(!text.empty()); CHECK(text.size() < 160);
        }
    });
    std::cout << count << " tests, " << failures << " failures\n";
    return failures ? 1 : 0;
}

// The PPP wiring around the modem sequence and the relay's poll, compiled from the production source against
// stand-ins for ESP-IDF. Says what this code does with the events, not what lwIP sends.
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (0)
#define ESP_LOGW(tag, ...) (++warnings)
static int warnings;
typedef int esp_err_t; typedef const char* esp_event_base_t; typedef int esp_netif_t; typedef void* esp_netif_iodriver_handle;
typedef void* esp_pm_lock_handle_t;
struct esp_netif_driver_base_t {}; struct esp_netif_driver_ifconfig_t { void* handle; esp_err_t (*transmit)(void*, void*, size_t); };
enum { ESP_OK = 0, ESP_FAIL = -1, UART_NUM_1 = 1 };
enum { IP_EVENT_PPP_GOT_IP = 1, IP_EVENT_PPP_LOST_IP = 2 };
enum { NETIF_PPP_ERRORNONE = 0, NETIF_PPP_ERRORCONNECT = 8, NETIF_PP_PHASE_OFFSET = 0x100, NETIF_PPP_PHASE_DEAD = 0x100,
       NETIF_PPP_PHASE_RUNNING = 0x10a, NETIF_PPP_CONNECT_FAILED = 0x200 };
static const char ip_base[] = "ip", ppp_base[] = "ppp";
#define IP_EVENT ip_base
static std::atomic<bool> lte_online{false};
static uint64_t clock_ms; static uint64_t now_ms() { return clock_ms; }
static int starts, stops, routes;
static int uart_write_bytes(int, const void*, size_t n) { return static_cast<int>(n); }
static esp_err_t esp_netif_set_driver_config(esp_netif_t*, esp_netif_driver_ifconfig_t*) { return ESP_OK; }
static void esp_netif_action_start(void*, void*, int, void*) { ++starts; }
static void esp_netif_action_stop(void*, void*, int, void*) { ++stops; }
static void esp_netif_action_connected(void*, void*, int, void*) { ++routes; }
#include "ppp.inc"

typedef int esp_http_client_handle_t;
struct Post { std::string body; int code; uint64_t takes; };
static std::vector<Post> script; static std::vector<std::string> posted;
static void status_json(char* out, size_t size) { snprintf(out, size, "uptime %llu", static_cast<unsigned long long>(clock_ms)); }
static int relay_post(esp_http_client_handle_t, const char*, const char* body) {
    const Post p = script.at(posted.size()); posted.push_back(body); clock_ms += p.takes; return p.code;
}
#include "relay_poll.inc"

int main() {
    int count = 0, failures = 0;
    (void)ppp_driver; (void)modem_awake; // Used only outside the extracted part; GCC warns about them.
    esp_netif_t netif = 0; CHECK(ppp_post_attach(&netif, nullptr) == ESP_OK);
    auto test = [&](const char* name, auto fn) {
        ++count; clock_ms = 100000; starts = stops = routes = warnings = 0; script.clear(); posted.clear();
        lte_online = false; ppp_route = false; ppp_dead = true; ppp_started = false; ppp_stop_ms = 0;
        try { fn(); std::cout << "PASS " << name << '\n'; }
        catch (const std::exception& e) { ++failures; std::cout << "FAIL " << name << ": " << e.what() << '\n'; }
    };
    const auto online = [] {
        ppp_data(true); CHECK(starts == 1 && !ppp_idle() && ppp_route);
        ppp_event(nullptr, IP_EVENT, IP_EVENT_PPP_GOT_IP, nullptr); CHECK(lte_online);
        ppp_event(nullptr, ppp_base, NETIF_PPP_ERRORNONE, nullptr);
    };
    test("the route is chosen again once PPP reports the link up, and not for a session that has ended", [&] {
        online(); CHECK(routes == 1);
        ppp_event(nullptr, ppp_base, NETIF_PPP_PHASE_DEAD, nullptr);
        ppp_event(nullptr, ppp_base, NETIF_PPP_ERRORNONE, nullptr); CHECK(routes == 1);
    });
    test("a reported end frees the UART at once", [&] {
        online(); ppp_data(false); CHECK(stops == 1 && !ppp_idle());
        ppp_event(nullptr, ppp_base, NETIF_PPP_PHASE_DEAD, nullptr);
        CHECK(ppp_idle() && !ppp_route && !lte_online); CHECK(warnings == 0);
    });
    test("an end that is never reported: the UART is taken back 15 s after the stop, not before", [&] {
        online(); clock_ms += 3600000; CHECK(!ppp_idle());        // An hour online is not a missing end.
        ppp_data(false); clock_ms += 14990; ppp_data(false);      // Asking twice does not move the limit.
        CHECK(!ppp_idle() && ppp_route); clock_ms += 10;
        CHECK(ppp_idle()); CHECK(!ppp_route && !lte_online && warnings == 1); CHECK(stops == 1);
        ppp_data(true); CHECK(!ppp_idle() && ppp_route && starts == 2);  // The next session starts clean.
    });
    test("a poll that is tried again carries a new status, and only the answered try counts as round trip", [] {
        script = {{"", -1, 40000}, {"", 200, 700}}; char status[64]; uint64_t trip = 0;
        CHECK(relay_poll(0, "u", status, sizeof(status), true, &trip) == 200); CHECK(trip == 700);
        CHECK(posted.size() == 2 && posted[0] == "uptime 100000" && posted[1] == "uptime 140000");
    });
    test("one try only on a new connection, and an HTTP error is an answer", [] {
        script = {{"", -1, 10}}; char status[64]; uint64_t trip = 0;
        CHECK(relay_poll(0, "u", status, sizeof(status), false, &trip) == -1); CHECK(posted.size() == 1);
        posted.clear(); script = {{"", 502, 10}};
        CHECK(relay_poll(0, "u", status, sizeof(status), true, &trip) == 502); CHECK(posted.size() == 1);
    });
    std::cout << count << " tests, " << failures << " failures\n";
    return failures ? 1 : 0;
}

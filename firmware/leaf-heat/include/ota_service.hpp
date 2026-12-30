// Signed firmware updates over Wi-Fi with automatic rollback, and the log over Wi-Fi.
#pragma once
#include "esp_http_server.h"
#include "ota.hpp"
namespace leaf_ota {
// Call first in app_main: starts the log copy and notes whether this is an unconfirmed update.
void begin();
// Adds the routes. authorized() checks the control key; conditions() fills in heat and supply state;
// quiet() puts the CAN transceiver in standby just before a restart.
void attach(httpd_handle_t server,bool(*authorized)(httpd_req_t*),leaf::OtaConditions(*conditions)(),void(*quiet)());
// A file is arriving, or a new version waits to be confirmed.
bool in_use();
constexpr int ROUTES=5;
}

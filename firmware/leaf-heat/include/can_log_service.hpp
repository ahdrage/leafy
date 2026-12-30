// Sends every received CAN frame to a log server, through the WireGuard tunnel only.
#pragma once
#include <cstddef>
#include <cstdint>
#include "esp_err.h"
namespace leaf_can_log {
// Call after NVS and the tunnel are up.
void start();
// "10.0.0.1:5577", or "" for no log. Returns nullptr, or what is wrong.
const char* check(const char* server);
esp_err_t store(const char* server);
// The CAN task calls these two. They never wait.
void record(unsigned bus,uint32_t id,bool extended,bool remote,unsigned length,const uint8_t* data);
void tick();
// One line for people.
void describe(char* out,size_t size);
}

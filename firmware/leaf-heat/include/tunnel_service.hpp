// Keeps a WireGuard tunnel up whenever Wi-Fi has internet, if one is configured.
#pragma once
#include "tunnel_config.hpp"
#include <cstddef>
#include "cJSON.h"
#include "esp_err.h"
namespace leaf_tunnel {
// Call after NVS, esp_netif and the default event loop are up.
void start();
// Reads the "wireguard" object. Null or absent means no tunnel. Returns nullptr, or what is wrong.
const char* parse(const cJSON* from,leaf::Tunnel& out);
esp_err_t read_stored(leaf::Tunnel& out);
// Stores it and starts using it.
esp_err_t store(const leaf::Tunnel& in);
bool connected();
// For binding a socket to the tunnel. False if there is none right now.
bool interface_name(char* out,size_t size);
// One line for people.
void describe(char* out,size_t size);
}

// Joins the best of several known Wi-Fi networks, takes the list over USB, and answers to leafy.local.
#pragma once
#include <atomic>
#include <cstddef>
namespace leaf_wifi {
// Call after NVS, esp_netif and the default event loop are up. `online` follows whether Wi-Fi has an
// address. may_move() is asked before leaving a working network for a preferred one.
void start(std::atomic<bool>& online,bool(*may_move)());
// One line for people: network, its place in the list, signal and address.
void describe(char* out,size_t size);
}

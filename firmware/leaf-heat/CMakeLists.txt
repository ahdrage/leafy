cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# WireGuard: Leafy's own address plus the four allowed_ips a tunnel may have.
idf_build_set_property(COMPILE_DEFINITIONS "CONFIG_WIREGUARD_MAX_SRC_IPS=5" APPEND)
project(leaf_heat)

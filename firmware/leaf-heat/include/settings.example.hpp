#pragma once
// Copy to settings.hpp locally. Never publish your Wi-Fi password or control key.
#define LEAF_WIFI_SSID ""
#define LEAF_WIFI_PASSWORD ""
#define LEAF_CONTROL_KEY ""
// Enable only after bench CAN checks, TCU confirmation and cable continuity checks.
#define LEAF_CAN_WRITE_ENABLED false
// Temporary in-car diagnostic: receive at 500 kbit/s without TX/ACK/error frames.
// This mode must not be combined with CAN writes; it keeps the CAN controller awake.
#define LEAF_CAN_LISTEN_ONLY false
// OBD-II plug-in board only, together with LEAF_CAN_LISTEN_ONLY: take turns between EV-CAN (OBD pins
// 13/12) and Car-CAN (pins 6/14). There is one CAN controller, so each bus is heard part of the time.
// Ignored by the Rev H build.
#define LEAF_CAR_CAN_LISTEN false
// VPWR is AFTER the Schottky diode. Calibrate against a meter before vehicle use.
#define LEAF_ADC_SCALE 32.2765957447f
#define LEAF_ADC_CORRECTION 1.0f
#define LEAF_MIN_HEAT_VPWR 12.2f
// Bench mode: says that the board is on a bench supply, for the status. It needs CAN writes locked
// (the build fails otherwise). The firmware never concludes "bench" or "USB" from a low 12 V reading.
#define LEAF_BENCH_MODE false

// Rev H (4G board, build with `pio run -e leaf_rev_h`). Ignored by the Rev G build.
// Data APN of the SIM; "" uses the bearer the network gives by default. User and password only if
// the operator asks for them (PAP).
#define LEAF_LTE_APN ""
#define LEAF_LTE_USER ""
#define LEAF_LTE_PASSWORD ""
// On USB power the modem stays off: a plain USB port gives 500 mA and the modem can draw more.
// true only on a port or supply known to deliver 1.5 A or more.
#define LEAF_LTE_ON_USB false
// VPWR level at which Rev H starts its shutdown at once (the supervisor cuts at about 11.67 V).
// Uncomment to change it; 0 switches the early shutdown off.
// #define LEAF_SHUTDOWN_VPWR 11.95f

// Passive 1.5-second SOC sampling every 60 seconds; no car wakeup. Re-measure current.
#define LEAF_TELEMETRY_ENABLED true

// Optional: HTTPS address of the Leafy server in relay mode, e.g. "https://your-app.up.railway.app"
// (no trailing slash). Leafy then connects out to it, so the app works away from home.
// Needs a control key of at least 32 characters. Leave empty for the local web page only.
#define LEAF_RELAY_URL ""

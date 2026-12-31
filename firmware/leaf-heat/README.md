# Rev G Leaf heat firmware

Buildable ESP32-C3 prototype for the **Rev G custom board, including the current G.5**. It serves a local Heat on/Off page and stays associated with the home Wi-Fi using modem sleep and automatic light sleep. It retries indefinitely at 1, 2, 4, 8, 16, then 30-second intervals. It does not use scheduled deep sleep, deliberately disconnect Wi-Fi, or replay Heat on after reconnect/reboot.

**CAN writing is disabled by default in the public template.** On 15 November 2026 the explicitly enabled test unit was flashed, booted and used for owner-confirmed climate On/Off with the charging cable connected. Receive-only testing and bench observations are recorded in the [commissioning log](../../docs/COMMISSIONING-2026-11-15.md). On 16 November the owner also reported successful unplugged Heat On, and the subsequent dual-battery website image was flashed and received both signals. Unplugged Off, latest-image heater regression, physical timeout/fault tests and long-term reliability remain unverified. See [the follow-up record](../../docs/WEBSITE-BATTERY-2026-11-16.md).

Use the current source tree for the November firmware. Older firmware ZIPs are historical snapshots, not the current build.

For a fresh portable setup, see [the build guide](../../docs/BUILD-GUIDE.md). The commands below also document the original local tool layout.

The same sources also build the **Rev H 4G board** (`-e leaf_rev_h`). That build first ran on a board on 28 December 2026, and on 12 V on 31 December: LTE works, CAN and the car are untested; see [Rev H.4](#rev-h4-4g-board-supply-rules-shutdown-and-lte--12-december-2026). Plain `pio run` still means Rev G.

## Configure, build and flash

1. Copy `include/settings.example.hpp` to `include/settings.hpp`. Enter the home's 2.4 GHz Wi-Fi SSID/password and a separate control key of at least 12 characters. Keep this local file private. The control key is entered on the web page and is not embedded in its HTML. Credentials are stored in the firmware image, so keep configured binaries private too.
2. Keep `LEAF_CAN_WRITE_ENABLED false` through assembly, supply/current checks and initial network commissioning. Set the ADC correction from meter measurements at VPWR. The nominal divider multiplier is **32.2765957447**, different from Rev F.
3. Build from the repository root:

   ```sh
   PLATFORMIO_CORE_DIR="$PWD/tools/platformio" tools/firmware-venv/bin/pio run -d firmware/leaf-heat
   ```

   The project pins PlatformIO Espressif32 **6.12.0**, with ESP-IDF. The bundled local environment has PlatformIO 6.1.18. A default build uses empty Wi-Fi credentials and therefore cannot join a network until configured; it is a compile-check image.
4. Power the fully assembled board from a current-limited 13.5–14 V bench supply through J1. Use a **3.3 V logic** UART adapter: TX → J3 pin 2/RX, RX → pin 3/TX, GND → pin 1. Leave the adapter's power lead insulated. Connect adapter only after board power is present; disconnect it before removing board power. There is no USB socket or UART power input.
5. Hold BOOT, press/release RESET, release BOOT. Run `pio run -d firmware/leaf-heat -t upload --upload-port /dev/cu.YOUR_ADAPTER` using the same `PLATFORMIO_CORE_DIR` and executable as above. Choose the actual adapter port, not a guessed one. The build generates the correct bootloader/partition/application offsets; do not flash the application alone at address zero.
6. Read the 115200-baud serial log for the IP address. Reserve that IP in the router and bookmark `http://ADDRESS/`. Hostname is `leaf-heat`, but `.local` discovery is not implemented. Both phone/computer and car must be on the same LAN without guest/client isolation. The page has no cloud or Internet dependencies.
7. Only after the wiring, TCU and bench CAN checks in the hardware guide pass, explicitly enable CAN writing, rebuild and flash. Test beside the car before relying on remote heating.

## Relay mode

Set `LEAF_RELAY_URL` in private `include/settings.hpp` to the server's HTTPS address, for example `"https://your-app.up.railway.app"` (no trailing slash). The board then connects out to the [Leafy server in relay mode](../../server/README.md#cloud-hosting-on-railway-relay-mode), so the iPhone app works away from home. The local web page keeps working unchanged.

- `LEAF_CONTROL_KEY` must be at least 32 characters and match the server's `LEAFY_DEVICE_KEY`; otherwise the relay stays off and the log says so.
- The board holds one HTTPS request open for up to 25 s at a time. Commands from the server go through the same `submit()` checks and one-slot queue as `/api/on` and `/api/off`. A command is never run twice.
- When a poll fails, the board waits 5 s, doubling to at most 60 s.
- With the HTTPS client the image is about 1.1 MB, so the project now uses ESP-IDF's `partitions_singleapp_large.csv` (1.5 MB app). **Flash the full build** with `-t upload`, which writes bootloader, partition table and app. Flashing only the app at the old offsets will not boot.
- **Not yet measured:** current draw with the relay running, and behaviour on the real router. The open TLS connection and a request every 25 s add some load to the 4–9 mA observed before. See [what to measure](#parked-consumption-with-the-relay-what-to-measure).

### Changes of 12 December 2026 (flashed 23 December, On and Off confirmed 27 December)

These follow points 10–13 of the H.3 engineering review. They pass the host checks. On 23 December 2026 the Rev G board was flashed with them (all hashes verified). It booted, joined a new Wi-Fi network, served its web page and polled the relay server without errors for a few minutes. It then went silent twice, on Wi-Fi and the serial port at once and without an error in the log, and came back with a cold start when the car was switched on. That points to the 12 V input (supervisor cutoff or a loose connection), but no voltage was measured. Afterwards it ran 8 minutes with 233 of 233 pings and 23 of 23 page loads answered. On 27 December the board refused Heat on at a protected-supply reading of 11.6 V, as intended with a limit of 11.9 V. At the owner's request the test unit's private `LEAF_MIN_HEAT_VPWR` was then set to 11.5 V and flashed, and the owner reported that Heat on and Heat off both work from the app through the relay. **11.5 V lies below the nominal 11.67 V hardware cutoff:** the board can lose power before the low-voltage Off or the 15-minute Off is sent. It is a temporary setting until the car's 12 V battery is charged or replaced. The 15-minute Off, the refusal reasons and the restart Off have not been tested on the board.

**One expiry for a relayed On.** The server gives an On 10 s from the tap on the phone and sends two figures with it: `ttlMs`, the time the On had left when the server handed it out, and `heldMs`, how long the server had held the poll by then. The board has no clock it can trust, but it knows how long its own poll took. Whatever part of that the hold does not explain may have passed after the hand-out, so the board takes all of it off the time left, plus one sixteenth of the poll time because its clock can run slow in light sleep (`leaf::relay_on_budget_ms` in `include/control.hpp`). If nothing is left, if the figures do not add up, or if the server sent no expiry at all, the On is refused with 409 (`reason` `expired` or `no_expiry`) and never queued. An admitted On may wait in the one-slot queue for what is left of its time, at most one second as before. Off is never checked this way.

The margin costs time on a long poll: an On that arrives at the end of a 24 s hold loses about 1.5 s of its 10 s to the clock allowance.

**Order of updates.** A server from before 12 December 2026 sends no `ttlMs`, and this firmware then refuses every relayed On (Off and the local web page still work). Deploy the server first, then flash the board. The reverse combination is safe as well: the new server works with the earlier firmware, which ignores the new fields.

**A second On does not restart the timer by accident.** A relayed On while a heat request is active is refused with 409 (`reason` `already_requested`) unless the command says `extend: true`. The local bridge can ask for the same check with the header `X-Leaf-Only-If-Idle: 1` on `/api/on`; the refusal then carries `X-Leaf-Reason: already_requested`. The board's own web page sends no such header: its On is always a deliberate tap on a page that shows the live state.

**The answer says what happened to the request.** The relay used to answer 100 ms after queuing, before the control task had looked at the request. It now waits until the control task has taken it (up to 200 ms) and answers:

| Answer | Meaning |
| --- | --- |
| 202 | The first frames went out and the sequence is running |
| 409, `expired` | The On waited past its time inside the board. Nothing was sent |
| 409, `not_started` | Low or unknown voltage, or a sequence was running. Nothing was sent |
| 409, `already_requested` | Heat was already requested and `extend` was not set. Nothing was sent |
| 409, `no_expiry` | The server sent no expiry. Nothing was sent |
| 500, `send_failed` | The first frames could not be sent. For On the local Off timer runs all the same, so the server reports the outcome as unknown |
| 403 | CAN is locked |

**Status.** `/api/v1/status` (and so every poll) has a new field `autoOffSeconds`: seconds until the local timer asks the car for Off, `-1` with no timer, `0` when the timer has run out and the heat request still stands. A sequence that stops before its end (a frame was not sent, or a deadline was missed) now sets `lastCommandError` to 268 (`ESP_ERR_NOT_FINISHED`) until the next request; before, it left no trace. 259 and 263 keep their meanings (could not start or first frames failed; On waited too long in the queue).

**Connection reuse.** The server now leaves the board's connection open between requests. `keep_alive_enable` in the HTTP client only turns on TCP keep-alive probes; with the earlier server, which closed after every reply, each poll made a new TLS connection. A reused connection can be closed by the server or a proxy without notice, which only shows when the next request fails. The relay therefore repeats a failed poll or result once on a new connection before it backs off. Repeating is safe: the server hands a command out at most once and takes a result at most once. The log prints `Relay: connection N after M requests` each time a connection is opened, which is the count of TLS handshakes.

### Parked consumption with the relay: what to measure

Nothing below has been measured. The 4–9 mA figure is from before the relay.

1. Current into J1 at 12 V over a full day with the relay running: average, and the size and length of the peaks. A shunt and logger that resolve 1 ms peaks, or a coulomb counter for the average.
2. The same with a weak Wi-Fi signal, and through a router outage and a server outage (the board then retries every 5 to 60 s).
3. TLS handshakes per hour from the `Relay: connection N after M requests` log lines, with the 12 December server. Expected: a few per day if Railway's proxy keeps the connection open, about 144 per hour if it does not. This decides whether connection reuse works in practice.
4. Bytes per day on the wire (router counters or a capture), for the later 4G data plan.
5. The same day with a longer poll hold on the server (`pollHoldMs`, for example 50 s instead of 25 s) at the same command latency, to see what the idle interval costs. The hold must stay below the board's 40 s HTTP timeout unless that is raised too, and below any proxy idle limit.

## Rev H.4 (4G board): supply rules, shutdown and LTE — 12 December 2026

**First run on a Rev H.6 board on 28 December 2026 on USB power, and on 12 V on 31 December, with CAN writes locked.** See [First bench run](#first-bench-run-28-december-2026) and [On 12 V](#on-12-v-31-december-2026). The rest of this section passes the host checks and compiles for both boards, but has not met a car. It follows points 07–09 of the H.3 engineering review.

One source tree builds both boards. `pio run` without `-e` still builds and uploads **Rev G only** (`default_envs` in `platformio.ini`). Rev H is built with:

```sh
PLATFORMIO_CORE_DIR="$PWD/tools/platformio" tools/firmware-venv/bin/pio run -d firmware/leaf-heat -e leaf_rev_h
```

A Rev H image must not be flashed to a Rev G board: it drives GPIO7, 18 and 19 as outputs. The firmware cannot tell the boards apart.

The Rev H build sets `LEAF_BOARD_REV_H=1` and reads `sdkconfig.rev_h.defaults` after `sdkconfig.defaults`. That file takes the console off the USB-Serial-JTAG block (`CONFIG_ESP_CONSOLE_SECONDARY_NONE`), switches the block off, and adds PPP. The Rev G configuration is unchanged.

| GPIO | Rev H use | In the firmware |
| --- | --- | --- |
| 0 | BAT_SENSE | ADC1 channel 0, 6 dB, as on Rev G |
| 1 | CAN_STB | as on Rev G |
| 2 | MODEM_DTR (strap, 10k pull-up) | input, not driven: modem sleep is not used |
| 3 | sense node: multiplexer status + modem 1.8 V | ADC1 channel 3, 12 dB |
| 4 / 5 | CAN_TX / CAN_RX | as on Rev G |
| 6 / 10 | MODEM_TX / MODEM_RX | UART1, 115200 8N1, no flow control, crystal clock |
| 7 | STATUS_LED | output, held low (not used yet) |
| 8 | MODEM_RI (strap, 10k pull-up) | input, not read |
| 18 | MODEM_PWRKEY | output; high pulls PWRKEY low |
| 19 | MODEM_PWR_EN | output; high = modem supply on (also the reset state) |
| 20 / 21 | UART0 to the USB bridge | console |

### Where the power comes from (point 07)

The firmware never concludes anything about the supply from a low 12 V reading. There is no automatic bench mode.

- **Rev H** reads the source from GPIO3 only (`leaf::decode_sense` in `include/supply.hpp`). Nominal levels: 0.00 V USB / modem off, 0.62 V car / modem off, 1.48 V USB / modem on, 2.06 V car / modem on; the limits between them are 0.31, 1.05 and 1.77 V. A failed conversion or a reading above 2.4 V is "unknown". A state counts after three readings in a row agree.
- **On USB power, or with the source unknown, Heat on is refused** with 409 and `reason` `usb_power` or `supply_unknown`, before anything is queued. On the car supply the 12 V limit applies as before.
- **Off is not locked on USB.** If both supplies are connected and the car supply collapses, the board runs on from USB and must still be able to send the Off it owes. User Off, the 15-minute timer and the low-voltage Off all go out whatever the source is.
- **LTE runs on the car supply only.** On USB the modem is switched off in order and stays off, unless the build sets `LEAF_LTE_ON_USB true` for a port known to deliver enough current.
- **Rev G** has nothing to read. Its source is reported as `not_indicated`, and the 12 V limit alone decides, as before.
- **The 12 V reading is "valid" or not.** A failed conversion, missing calibration or a reading below `LEAF_VPWR_VALID_MIN` (9 V) is not a car battery. It blocks On, and it is reported as `batteryValid: false` instead of looking like a low voltage. A failed conversion never triggers the fast shutdown below; it takes the ten-second path.
- **`LEAF_BENCH_MODE true`** is the only bench mode: a label in the status (`supplySource: "bench"`). The build fails if it is combined with CAN writes.

New status fields in `/api/v1/status` (schema version still 1, every earlier field unchanged): `batteryValid`, `supplySource` (`car`, `usb`, `unknown`, `bench`, `not_indicated`), `uncertainAfterRestart`, `lte` (the modem sequence's state; `none` on Rev G). The text status has the same four facts as new lines at the end. The server passes them on since API 1.2.0 (`supply.source`, `supply.batteryValid`, `uncertainAfterRestart`, `lte`), and the app has its own text for the refusal reasons `usb_power`, `supply_unknown` and `bench_mode`. The app shows `uncertainAfterRestart` as an uncertain heat state with a Stop button, in the app and in the widget. It does not show the supply source anywhere else yet.

### Shutdown when the supply goes (point 08)

The Rev H supervisor cuts the regulator about 1.3 s after VPWR falls below about 11.67 V. The earlier rule (Off after ten seconds below `LEAF_MIN_HEAT_VPWR`) could not finish in that time.

- While a heat request stands or a sequence runs, the 12 V input is now read **ten times a second** instead of once (once a second when parked, as before).
- `LEAF_SHUTDOWN_VPWR` (11.95 V on Rev H, 0 = off on Rev G): three readings in a row below it start the shutdown at once. An Off goes out if heat is requested, once per low-voltage episode, and the modem is told to switch off in order (PPP closed, 3 s PWRKEY pulse, wait for the 1.8 V output to drop, then the supply off). The log says whether the modem's switch-off was confirmed. The state is released when the reading is 0.15 V above the level again.
- **An On is decided on a reading taken when it is handled**, and once more after the flash write below, so a supply that has just fallen refuses it. On Rev H the newest reading of the supply source must also agree with the filtered one. Before 28 December the reading could be a second old.
- **A running Off is left to finish.** A second tap joins it. The timer and the low-voltage rule wait for it, and still make their own attempt if it fails.
- The ten-second rule stays for the range between the two levels. The supervisor stays as it is: it protects the 12 V battery even if the firmware hangs.
- **What firmware cannot do:** an Off takes 2.4 s on the bus and starts 0.2–0.3 s after the level is crossed. It only completes if VPWR takes about 1.4 s or more to fall from 11.95 V to 11.67 V. A sudden loss (fuse, connector) leaves no time for either the Off or the modem. That needs hold-up energy in the hardware.
- **The heat mark.** One byte in flash (NVS `leaf` / `heat`) is written before the first frame of an On and cleared when an Off sequence has been sent in full. If it cannot be written, the On is refused (`lastCommandError` carries the flash error) and nothing is sent. Two flash writes per heating session.
- **After a restart with the mark set** the status says `uncertainAfterRestart: true`. When the 12 V reading is valid and CAN writes are enabled, the heat request is shown as standing and the board makes the one Off attempt the lost timer owed, three seconds later. While another sequence runs, that Off stays owed. Sent in full, it clears the mark. If it cannot be sent, the request stays marked as uncertain and nothing is repeated; an Off from the user settles it. With CAN locked or no valid reading, nothing is sent and the flag stays. Nothing here makes an On easier: a restart never sends On, and an On still needs every earlier check plus the supply source and the flash write.

### LTE (point 09)

`include/modem.hpp` holds the whole power and attach sequence as plain logic with five port functions; `tests/modem_test.cpp` runs it against a scripted stand-in. `src/main.cpp` only wires it to GPIO, UART1 and PPP.

1. Out of reset the modem supply is on. If the 1.8 V output says the modem is off: 200 ms PWRKEY pulse, wait up to 20 s for 1.8 V (8 s blind if the reading is not available), then `AT` once a second for up to 20 s.
2. If the modem is on or the reading is unknown: `AT` three times. No answer: `+++` with 1.2 s of silence on each side (a modem left in data mode by a restart of the MCU), `AT` three times again. Still silent: the on-pulse if the 1.8 V output does not show a running modem, otherwise the failure `mute`.
3. `ATE0`; after an escape also `ATH` (skipped if refused); `AT+CGDCONT=1,"IP","<APN>"` when `LEAF_LTE_APN` is set.
4. `AT+CPIN?` until `READY` (30 s; 12 s was seen after a restart during a data call), `AT+CEREG?` every 2 s until registered at home or roaming (3 min).
5. `ATD*99#`, `CONNECT` (55 s; SIMCom allows the module 50 s), then PPP over the same UART through esp-netif (lwIP PPP, IPv4 only, PAP when `LEAF_LTE_USER` is set). An IP address within 30 s makes the link `online`.
6. Any failure closes PPP, waits for it to end, and backs off 5 s, doubling to 5 min. Every third failure in a row is a full power cycle. The modem supply is switched on at most four times in any hour. Two stable minutes online clear the failure count.
7. A command is not sent again, and the next one is not sent, until the answer has come or 6 s have passed (SIMCom: 5 s). `ATH` is sent once and may take 55 s.
8. PPP reports its own end. If that report is lost, the UART is taken back 15 s after the stop was asked for (lwIP is done within 12 s).
9. The modem has to be switched off but the 1.8 V reading is not available: it is asked with `AT` first, and with `+++` and `AT` again. If it answers it gets the off-pulse; if not, the supply is cut without a pulse, which would start a modem that is off. When the 12 V supply is about to go there is no time to ask.

The relay client runs when either Wi-Fi or LTE has an address. Wi-Fi is unchanged and is preferred as the route when both are up. The local web page is for the home network: a connection that arrives on the mobile address is closed at once.

ESP-IDF 5.5 as packaged here has lwIP PPP and esp-netif's PPP interface, which is what this uses. Espressif's `esp_modem` component is not in the framework (it is a separately downloaded component) and is not used.

**Deliberately left out:** modem sleep (`AT+CSCLK`, DTR) and MCU light sleep while the modem is powered. The firmware holds a no-light-sleep lock from the moment the modem supply is on, because light sleep stops the UART. Parked consumption with LTE is therefore unmeasured and certainly higher than Rev G's.

### New settings

All have defaults in `src/main.cpp`, so a `settings.hpp` from before this change still compiles.

| Setting | Default | Meaning |
| --- | --- | --- |
| `LEAF_BENCH_MODE` | `false` | Status label only; needs CAN writes locked |
| `LEAF_VPWR_VALID_MIN` | `9.0f` | Below this the 12 V reading is not a car battery |
| `LEAF_SHUTDOWN_VPWR` | `11.95f` on H, `0` on G | Fast-shutdown level; must not exceed `LEAF_MIN_HEAT_VPWR` (the build says so) |
| `LEAF_LTE_APN`, `LEAF_LTE_USER`, `LEAF_LTE_PASSWORD` | `""` | Data APN and optional PAP login |
| `LEAF_LTE_ON_USB` | `false` | Allow the modem on USB power |

A unit calibrated with `LEAF_MIN_HEAT_VPWR 11.9f` (the tested Rev G unit) needs a matching `LEAF_SHUTDOWN_VPWR` below it before the Rev H build accepts the pair.

### First bench run, 28 December 2026

One Rev H.6 board, powered from a Mac's USB-C port, `LEAF_BENCH_MODE true`, `LEAF_CAN_WRITE_ENABLED false`; the relay only in the last step. The LTE steps used `LEAF_LTE_ON_USB true`. No 12 V, no oscilloscope.

| Check | Result |
| --- | --- |
| Voltages on USB (meter) | 3V3 3.31 V, TP5 3.90 V, VPWR 0 V |
| Flashing | Automatic reset and download mode work; no buttons needed |
| Modem on USB with the default setting | Switched off in order and kept off |
| SIM and network | Hologram SIM, no PIN, no login. `AT+CPIN?`, `AT+CEREG?`, `AT+CGDCONT`, `ATD*99#` work as written. Registered as roaming (`0,5`) on Telenor LTE, CSQ 22 |
| APN | Left empty: the network gave `hologram` by itself |
| PPP | Up in about 0.3 s after `CONNECT`; the module answers LCP echo |
| Data | **Failed at first**, see below. With the fix 10 of 10 page fetches in about three minutes, half of them HTTPS, and no drop in the four-minute run |
| Server over LTE | Works against a separate test server: status arrives, and On and Off reach the board and are answered in about 1 s. Both were refused with 403 because CAN writes are locked, so neither an accepted command nor the `usb_power` refusal has been seen on a board |
| The firmware with the fixes for [review 2](../../hardware/reviews/2026-12-12/REVIEW-2-FIXES.md) | Online over LTE 18 s after a restart during a data call and 2 s after a start with the modem running and idle. On and Off answered in about 1 s (403, CAN locked). With LTE not allowed on USB the modem is switched off in order, confirmed 3.3 s after the pulse began |
| MCU restart during a data call | `+++` and `ATH` recover the modem; online again after about 18 s |

**Fault found and fixed: no route over LTE.** PPP had an address, but every connection ended in "Host is unreachable" or a failed name lookup. ESP-IDF chooses the default route when the address arrives, and lwIP marks the PPP link up only after that, so PPP was passed over. `ppp_event` now asks ESP-IDF to choose again when PPP reports the link up. Wi-Fi keeps its priority by route order; that combination has not been tried.

Two observations without a proven cause: the modem was already running after a flash although the firmware had not pressed PWRKEY, and the very first data call dropped after ten seconds (probably the modem ending the call from before the restart; not seen again).

`settings.hpp` for the car's Rev G unit does not build for Rev H (`LEAF_MIN_HEAT_VPWR` 11.5 lies below the default `LEAF_SHUTDOWN_VPWR`). Use a separate bench settings file. The server handles one board only, so a bench board must not share the car's relay URL and key.

### On 12 V, 31 December 2026

The same board and firmware on a bench supply, CAN writes still locked. Measurements and method: [bench test of the 4G board](../../hardware/rev-h/bench/README.md).

- Online over LTE on 12 V alone, on 12 V and USB together, and on USB after 12 V was switched off.
- `protectedSupplyVolts` read 13.25–13.37 V with 13.2 V on the meter at TP3, about 1 % high. `LEAF_ADC_CORRECTION` is 1.0 on this board; set it from a two-decimal meter reading.
- 6 mA most of the time at 13.5 V with the relay connected, up to 9 mA, spikes to 15 mA on the supply's display.
- `LEAF_BENCH_MODE` replaces the supply source in the status with `bench`, so the change between `car` and `usb` was not seen.
- A restart caused by opening the serial port was over in 22 s, with the modem running through it.

### Not verified on hardware

Except for what the two sections above cover, nothing in this list has been tried. Each point needs the first Rev H board; the items marked *car* need the car as well.

1. **GPIO18 and GPIO19 as plain GPIOs.** That the USB-Serial-JTAG pads are released, that the modem supply stays on through a reset and a flash, and that PWRKEY sees no pulse at start-up. Check with a scope from power-on.
2. **The four sense levels on GPIO3**, measured in each state, and what the node does while the modem or the multiplexer switches. The limits (0.31 / 1.05 / 1.77 V) are from nominal values.
3. **PWRKEY pulse lengths** (200 ms on, 3 s off, against the module's stated 50 ms and 2.5 s), the time from the on-pulse to 1.8 V and to the first `OK`, and the time from the off-pulse to 1.8 V gone.
4. **Every AT command** on the SIM7670G: `ATE0`, `AT+CPIN?`, `AT+CEREG?` (the network may need `CGREG` or `CREG` instead), `AT+CGDCONT`, `ATD*99#`, the `+++` escape with its guard time, and whether `ATH` ends a data call. The strings follow common SIMCom usage; the manuals below were not read for this change.
5. **PPP with the module:** LCP and IPCP, PAP, DNS servers from the network, TLS to the relay, and whether the module answers LCP echo (sent every 30 s; four misses end the link, which would then drop every two minutes).
6. **Recovery:** MCU reset while the modem is in data mode, SIM missing, no coverage, modem hang, and the power-cycle limit.
7. **Flash timing:** how long the heat-mark write delays the first frame of an On, and that a write never falls inside a CAN sequence.
8. **The shutdown level** (*car*): whether 11.95 V for 0.3 s is ever crossed in normal use (heater start, DC-DC switching off). A false trigger sends an Off and drops LTE. Watch VPWR during several heating sessions before relying on it.
9. **A real supply collapse** (*car* or bench supply ramp): whether the Off and the modem switch-off finish before the supervisor cuts.
10. **Restart with the mark set** (*car*): that the one Off after power returns does what the timer's Off does.
11. **Consumption**: online with the relay polling it is about 6 mA (31 December, no average or short peaks). Still to measure: registered and idle, and switched off (including what UART1's receive line does while the modem has no supply). Decide on modem sleep from that.
12. **The local web page from the mobile side:** that a connection to the mobile address is refused.
13. **Wi-Fi and LTE together:** which route and which DNS servers are used, and what happens when one of them drops.

SIMCom documents for this module family, to check points 3 and 4 against:
[SIM767XX Series AT Command Manual V1.01](https://files.waveshare.com/wiki/ESP32-S3-SIM7670G-4G/SIM767XX_Series_AT_Command_Manual_V1.01.pdf),
[SIM7672X Series Hardware Design V1.01](https://files.waveshare.com/wiki/ESP32-S3-SIM7670G-4G/SIM7672X_Series_Hardware_Design_V1.01.pdf),
[SIM7672X / SIM7652X Sleep Mode Application Note V1.00](https://www.waveshare.net/w/upload/2/29/SIM7672X_SIM7652X_Series_Sleep_Mode_Application_Note_V1.00.pdf).

## Behavior and limits

### Temporary receive-only commissioning

Set `LEAF_CAN_LISTEN_ONLY true` in private `include/settings.hpp`, keeping
`LEAF_CAN_WRITE_ENABLED false`. A compile-time guard rejects enabling both.
This diagnostic runs the legacy TWAI driver at 500 kbit/s in hardware listen-only
mode, with no transmit queue. It does not send data, ACKs or error frames.
The normal heater/control task is not started. HTTP commands remain locked.
The web status and five-second UART reports show received-frame count, last ID,
controller bus errors, dropped frames and listener errors. Counts are since boot;
the last ID is not a decoded vehicle state. An idle/sleeping vehicle may produce
no frames. Successful reception does not validate the transmit path.

This is temporary test firmware: the running CAN controller can prevent normal
light sleep, so do not treat its current draw as the normal parked-current result
or leave it installed for unattended use. Restore `LEAF_CAN_LISTEN_ONLY false`
and rebuild/flash after the diagnostic. Do not enable CAN writes merely because
receive counters increase.

The host runner checks six receive-only behaviours against SDK doubles using
the actual extracted listener functions, as part of the current 108-check suite.

The web page requires the configured key on every control request. **Save key for
this tab** validates it using the read-only `/api/auth` endpoint, then stores it
in browser `sessionStorage`. Saving never queues a heater command. Reloading the
same tab restores the key without replaying a command. **Forget key** removes
it; rejected keys are not saved. Session storage is not a password vault and a
browser may restore sessions, so use Forget on a shared device. The key is not
embedded in the page or placed in URLs. Responses show HTTP acceptance/rejection
separately from CAN status; a network failure is an unknown outcome, never an
automatic command retry. Commands use a custom HTTP header, accept no request
body and expose no CORS permission. HTTP is unencrypted: use only the trusted
home LAN, with no port forwarding. This is not an Internet-facing service.

The host runner now also runs three HTTP-auth checks and seven browser-script
checks (108 checks total). Browser-script checks use Node.js to execute the
actual embedded JavaScript against mocked DOM, storage and HTTP boundaries.

Run `node firmware/leaf-heat/tests/web_buttons_browser_test.cjs` from the repo
root with Playwright installed and Chrome available for the real-browser click
regression. All requests are intercepted at `http://leafy.test`; this test never
contacts a board. It reproduces the native `HTMLButtonElement.command` collision
that prevented the original inline Heat On/Off handlers from running, and verifies
the script-bound listeners, displayed HTTP result, session restore and no replay.

On wakes the 2013–2015 EV-CAN profile, sends 24 climate requests 100 ms apart and the OVMS completion frame at approximately 3.3 seconds. Off cancels an outstanding On sequence. The command queue retains at most one request; delayed On requests expire after one second. With telemetry enabled, idle CAN has a 1.5-second listen-only window each minute. Between windows the transceiver remains in hardware standby and the TWAI driver is released to allow automatic light sleep. Commands preempt the passive window. With telemetry disabled, CAN stays in standby throughout idle time. After taking the transceiver out of standby, firmware waits 100 µs before transmitting, independently of the scheduler's tick rate.

Transmissions use normal CAN arbitration/retries and require a bus acknowledgement. Each frame has a **40 ms transmit-result wait**; on timeout or a terminal error the firmware puts the transceiver in standby and stops/uninstalls the driver, cancelling any pending transmission. Scheduling delays can extend the time before this cancellation executes; this is not a hard real-time deadline. Off can preempt the remaining sequence once the current bounded send returns. A failed command is not automatically replayed. A CAN ACK is **not** a confirmation that the heater started.

A local 15-minute timer requests Off even if Wi-Fi is lost. A low/invalid voltage reading blocks On; low voltage during a heat request triggers an early Off attempt after 10 seconds (on Rev H sooner below `LEAF_SHUTDOWN_VPWR`, see [Rev H.4](#shutdown-when-the-supply-goes-point-08)). Since 12 December 2026 an On also leaves a mark in flash, so that a restart knows an Off may be owed. Every admitted On starts a fresh low-voltage interval and re-arms this protection, including an On whose wake transmission fails and leaves the outcome uncertain. Rejected requests do not reset it. A failed early Off is not repeatedly sent during the same low-voltage episode. U5 can cut power sooner in a deep voltage dip. Loss of power, failed CAN transmission, a reset, or the car ignoring a request can prevent Off. Confirm the car's own timeout and test these cases. The page reports requests and errors, never an invented actual heater state.

The cutoff protects the 12 V battery even if firmware hangs. It also makes Wi-Fi unavailable until charging restores the board's input above its recovery threshold. This exception is unavoidable for a battery-powered always-listening device. Actual connected and disconnected-router current must be measured.

## Verification

The dated JSON files under `verification/` are chronological snapshots, not interchangeable firmware releases. `dashboard-battery-2026-11-16.json` identifies the latest flashed image; `website-battery-2026-11-16.json` records the preceding BMS-only website update; `button-fix-2026-11-15.json` identifies the preceding vehicle-tested button fix. Earlier reports/source archives remain historical and were not regenerated by the documentation update. Configured images contain secrets and must stay private.

The tested unit uses `LEAF_ADC_CORRECTION 0.9820f`, `LEAF_MIN_HEAT_VPWR 11.9f`, writes enabled and listen-only disabled. Public template defaults remain correction 1.0, threshold 12.2 V and writes disabled. Hardware cutoff is unchanged; do not copy unit-specific calibration without measurement.

The current host suite contains **108 checks**: 16 for the real command/retry core (including the relayed-On time budget, the reporting flags and the Off owed after a restart), 27 for the production battery/control task (among them reading validity, the supply source, the fast shutdown and the heat mark), eight for the supply decoding in `include/supply.hpp`, 14 for the modem sequence in `include/modem.hpp`, ten for the production CAN transport, six for the receive-only listener, three for HTTP authentication, 13 for the relay's command intake (`submit()` and `relay_execute()` extracted from `src/main.cpp`), seven for browser-script behaviour, and four additional suites for SOC decoding, passive CAN scheduling, JSON status and normal website status. The last four suites each contain several assertions and are counted as one check per suite. The battery/control and CAN transport checks compile verbatim functions extracted from `src/main.cpp` against simulated SDK boundaries. They exercise the actual task and transport decisions, but do not execute ESP-IDF itself or validate electrical behavior. The runner rejects missing or ambiguous source boundaries.

Coverage includes repeated heat sessions after partial battery recovery, an uncertain On following failed transmission, rejected requests, bounded CAN contention, missing ACK, bus-off, pending-frame cancellation, and standby timing at 100/1,000 Hz. Existing tests cover command timing, Off preemption, 100,000 capped Wi-Fi retries, no boot/idle replay, the local timeout and authentication.

`verification/review-fixes-red.txt` records seven behavioral failures before the fixes; `review-fixes-green.txt` records the final 25 passing tests. The original `host-red.txt`/`host-green.txt` remain historical records. `verification/build.log` records the normal ESP32-C3 commissioning build; `can-enabled-build.log` records a separate temporary compile/link check with CAN enabled and empty Wi-Fi credentials, without flashing. See [fix details and bench checks](verification/REVIEW-FIXES.md). The earlier `integration_contract.py` source-string experiment is retained as scratch work and is not behavioral test coverage or a release check.

```sh
python3 firmware/leaf-heat/tests/run_host_tests.py
```

Hardware SDK behavior was additionally inspected for TWAI queue requirements and power-management locks. Device boot, local Wi-Fi, CAN reception and supervised plugged-in climate On/Off have since been demonstrated. The [15 November record](../../docs/COMMISSIONING-2026-11-15.md) distinguishes owner observations from captured evidence. Complete the remaining [Rev G prototype tests](../../hardware/rev-g/DESIGN-REVIEW.md); these results do not establish RF range, transient immunity or unattended reliability.

Protocol source: [pinned OVMS implementation](https://github.com/openvehicles/Open-Vehicle-Monitoring-System-3/blob/85074a0ae7a983b308c6e2e081185492527ee073/vehicle/OVMS.V3/components/vehicle_nissanleaf/src/vehicle_nissanleaf.cpp). See `OVMS-NOTICE.txt` for the upstream license. Power strategy follows [Espressif's sleep guidance](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/system/sleep_modes.html); modem sleep plus automatic light sleep maintains Wi-Fi association, whereas explicit sleep entry does not.

G.3 antenna compatibility: ESP32-C3-WROOM-02U-N4 retains the same GPIOs and 4 MB flash. No firmware code change is needed. Connect the specified external antenna before enabling Wi-Fi. All 25 host tests were rerun successfully after the hardware substitution; initial local Wi-Fi operation is now demonstrated, while RF range and environmental testing remain outstanding.

## API and main-battery telemetry — 16 November 2026

`GET /api/v1/status` returns authenticated JSON using the same `X-Leaf-Key`
header as commands. Existing browser routes are unchanged. The Node server in
[`server/`](../../server/README.md) translates this into the iOS-facing API and
supports older installed firmware with voltage-only status.

`LEAF_TELEMETRY_ENABLED true` enables passive SOC sampling (also the fallback
when older private settings omit this macro). This decodes EV-CAN 0x55B as
`((byte0 << 2) | (byte1 >> 6)) / 10.0`, rejecting values above 100%.
Frames must be standard, non-RTR and eight bytes. Sample age is measured from
reception, and no value is supplied until a valid frame arrives. This is BMS SOC,
not necessarily the dashboard figure. It does not confirm climate state.

Sampling is receive-only for 1.5 seconds per minute while idle; it does not wake
the car or ACK frames. Normal heater commands retain their existing behavior and
collect received frames while active. Both dashboard and BMS SOC have now been received from the vehicle and displayed.
A simultaneous numeric comparison with the instrument display, parked current with
the new schedule, and heater operation after switching between modes remain
vehicle acceptance tests. The initial API image was built without flashing. The subsequent normal-website
update was flashed on 16 November; see the website record below for live validation.
See [API acceptance record](../../docs/API-2026-11-16.md).

## Normal website battery display

The installed 16 November website update shows dashboard and BMS battery percentages with separate sample ages/staleness, plus a countdown from the existing automatic Off deadline. It uses the existing `/api/status` route and needs no external server. Status refresh is bounded to three seconds and does not overlap. The [native iOS app](../../ios/README.md) was subsequently built and simulator-tested; it uses the existing BMS JSON endpoint and requires the home server. No additional firmware change or flash was needed for the app. See [website change and vehicle-check record](../../docs/WEBSITE-BATTERY-2026-11-16.md).

The dashboard/BMS follow-up displays both values, dashboard first, with independent sample ages. Dashboard decoding uses `0x1DB` byte 4 masked with `0x7f` for the 2013–2015 profile; 101–127 are invalid. It does not change the BMS field in the JSON interface. Both signals were received after READY confirmation: dashboard 95%, BMS 92.5%, both aged 26 seconds, protected supply 13.70 V and reader/command errors 0. The owner accepted the display; an exact simultaneous instrument-panel comparison was not separately logged. See [latest installation evidence](verification/dashboard-battery-2026-11-16.json).

# Leafy API for an iOS app

**Status, 16 November 2026:** API/iOS work resumed. The [native Leafy app](../ios/README.md) is built and has been exercised in the iPhone simulator against this API with a fake board. Seven app-model tests and 23 server tests pass. Physical iPhone/vehicle use through the bridge remains unvalidated; the existing board-hosted website still works independently.

**Status, 12 December 2026:** changes after the H.3 engineering review of 12 December 2026, points 10–13: one expiry for On from phone to board, status age and Off countdown in `/v1/status`, a guard against restarting the timer by accident, and connection reuse for the board. 52 server tests pass. Deployed to Railway on 23 December 2026, before the Rev G board was flashed with the matching firmware the same day (see the [firmware README](../firmware/leaf-heat/README.md#changes-of-12-december-2026-flashed-23-december-on-and-off-confirmed-27-december)). That order matters: firmware with these changes refuses a relayed On from a server that sends no expiry (Off still works).

A small, single-car API bridge. It runs on a Mac, Raspberry Pi, or other computer on the same network as Leafy. No cloud account or database service is required. Node.js 22 or newer is the only server dependency.

```text
iPhone app → API server → Leafy over home Wi-Fi → Leaf EV-CAN
```

The server must be awake and able to reach the car. The iPhone must be able to reach the server. This first version is for local/private networking, not direct public-internet exposure. An off-site VPS alone cannot reach the car's private Wi-Fi address.

## Cloud hosting on Railway (relay mode)

**Status, 25 November 2026:** deployed to Railway and tested end to end with a fake board and the iOS app. The real board got the relay firmware on 26 November (see [firmware README](../firmware/leaf-heat/README.md#relay-mode)).

```text
iPhone app → HTTPS → Leafy API on Railway ← HTTPS long-poll ← Leafy board (home Wi-Fi)
```

In relay mode the server never connects to the car. The board connects **out** to the server and holds a request open for up to 25 s. The server answers that request at once when a command arrives, and the board posts the result back. Each poll carries the board's status, so `/v1/status` reflects the board's last report. The board counts as connected for 45 s after its last report. The same design will work for the 4G board.

`/v1/status` is therefore not a live reading. `observedAt` and `observedAgeSeconds` say when the board made the report, and `staleAfterSeconds` (45) is the limit for starting heat on it. To keep the report current when it matters, the server holds a poll for only about 1 s while the board says a sequence is running, and for 5 s while it says heat is requested. Completion, failure and the timer's Off attempt then reach the server within seconds instead of after a full 25 s poll. A parked, idle board keeps the 25 s hold.

Replies on the board's routes keep the connection open, so one TLS session carries poll after poll. Before 12 December 2026 every reply closed the connection, and the board needed a new TLS handshake for each poll (about 3,456 a day). Replies to the app still close. Whether Railway's proxy keeps the board's connection open between polls has not been measured.

Rules that keep relay mode as safe as the local bridge:

- A command is handed to the board **at most once**.
- **On has one expiry, 10 s from the tap, all the way to the board.** The server checks it when the command arrives, and again when the board collects it: an On past its 10 s is withdrawn (`outcome: rejected`, `reason: expired`) and never handed out. A phone clock that runs ahead cannot lengthen it. The command carries the time it has left (`ttlMs`) and how long the poll was held (`heldMs`), and the board checks once more ([firmware README](../firmware/leaf-heat/README.md#relay-mode)). Off has no expiry on the way.
- An On while the board's last report says heat is already requested is refused without contacting the board (`reason: already_requested`), unless the request says `"extend": true`. A plain On can therefore not restart Leafy's 15-minute timer.
- If the board has not collected a command within 4 s, it is withdrawn. The app gets `outcome: rejected` with `reason: device_not_connected`, and the command is never delivered later.
- A command the board collected but never answered within 6 s is `unknown` and is not retried.
- A board connection that closes while waiting is noticed, so a dropped poll cannot swallow the next command.
- The board authenticates with `LEAFY_DEVICE_KEY` (32+ characters), the app with `LEAFY_API_TOKEN`. Neither works in place of the other. Railway terminates TLS; the board checks the certificate against ESP-IDF's CA bundle.

Board routes, relay mode only:

| Request | Purpose |
| --- | --- |
| `POST /v1/device/poll` | Body: the board's `/api/v1/status` JSON. Reply `{command: null}` after up to 25 s, or `{command: {id, action, heldMs, ttlMs, extend}}`. `ttlMs` only for On, `extend` only when true |
| `POST /v1/device/commands/{id}/result` | Body: `{status, message, reason, device}`. `status`: 202 started, 403 locked, 409 refused with nothing sent, 500 the first frames could not be sent. `reason` is optional and passed on to the app |

Old and new versions together: firmware from before 12 December 2026 ignores `heldMs`, `ttlMs` and `extend`, so with it the expiry is enforced up to the hand-out only, and the already-requested guard still works because it is applied on the server. A server from before that date sends no `ttlMs`; firmware with these changes then refuses every relayed On (`reason: no_expiry`) and still accepts Off.

### Railway setup

The service is deployed from `server/` with `railway up` and configured by [railway.json](railway.json). [.railwayignore](.railwayignore) keeps `.env*` files, `data/` and tests out of the upload. Variables (values are private; keep a copy in a git-ignored file):

| Variable | Value |
| --- | --- |
| `LEAFY_MODE` | `relay` |
| `LEAFY_BEHIND_HTTPS_PROXY` | `true`: listen on `0.0.0.0` and Railway's `PORT`. Refused outside relay mode |
| `LEAFY_SINGLE_INSTANCE_PLATFORM` | `true`: take over a stale lock after a crash. Railway runs one replica, and a volume prevents overlapping deploys |
| `LEAFY_STATE_PATH` | `/data/commands.json`, on the Railway volume mounted at `/data`, so the command ledger survives redeploys |
| `LEAFY_DEVICE_KEY` | Same value as `LEAF_CONTROL_KEY` in the board's private `settings.hpp` |
| `LEAFY_API_TOKEN` | A separate `openssl rand -hex 32` token, entered once in the app |

Redeploy after a change: `cd server && railway up --ci`. Logs: `railway logs --deployment -n 50`. Running locally in relay mode for testing: `LEAFY_MODE=relay` with the two secrets and a local state path, then point a test board script at it.

The public URL is open to the internet, so every route requires a token. Rotate `LEAFY_API_TOKEN` with `railway variables --set` if a phone is lost; the app then needs the new token. Changing `LEAFY_DEVICE_KEY` also means reflashing the board.

## Start on this Mac

From Terminal:

```sh
cd /path/to/leafy
node --env-file=server/.env.local server/src/main.mjs
```

Private configuration is in `server/.env.local`. It is ignored by Git and contains:

- `LEAFY_DEVICE_URL`: the same IP address used for the board's existing web page. Reserve that address in the router if possible.
- `LEAFY_DEVICE_KEY`: the board's current control key.
- `LEAFY_API_TOKEN`: a separate random token for the app. Copy it into the app's setup screen and store it in the iOS Keychain. Never put it in source control, a URL, screenshots, or logs.
- `LEAFY_BIND`: the interface used by the API. The example defaults to `127.0.0.1` (this Mac only). The owner’s private configuration is set to the Mac’s home-Wi-Fi address for iPhone development.

To configure another installation, copy `.env.example` to `.env.local`, fill in the board address and key, and generate a distinct app token with `openssl rand -hex 32`. Launch from the repository root; the state path is relative to that directory. Protect the configuration file with owner-only permissions.

Do not launch a second instance if one is already listening. Stop with Ctrl+C. A lock prevents multiple processes using the same command ledger. After an abnormal shutdown, verify that the old process has stopped before deleting `server/data/commands.json.lock`. Keep `commands.json`: it prevents replay of previously attempted commands.

## Connect a physical iPhone

The owner’s local configuration is already enabled for the current home-Wi-Fi interface. For another installation, set the actual LAN interface address and enable access, then restart:

```dotenv
LEAFY_BIND=192.168.1.50
LEAFY_ALLOW_LAN_HTTP=true
```

Replace that example IP with the Mac’s actual address. Reserve it in the router or update the setting if it changes. Use `http://<Mac's LAN IP>:8787` as the app's server address; `localhost` on an iPhone refers to the phone. Both the device key and app token travel over HTTP on the LAN in this mode, so only use a trusted network. Do not add router port forwarding or a public tunnel. Allow Node through the Mac firewall if prompted, and keep the Mac awake.

For routine iPhone use or access away from home, put the loopback server behind authenticated/private networking with HTTPS, for example an always-on home host with a private VPN and an HTTPS proxy. The car still needs home Wi-Fi coverage. That deployment is not configured by this change. The API token remains required even behind a VPN.

Use a local-network permission description in the iOS app. iOS App Transport Security must allow the chosen endpoint; prefer HTTPS with a trusted certificate rather than a blanket `NSAllowsArbitraryLoads` exception. The [Xcode app](../ios/README.md) includes a local-network permission description, `NSAllowsLocalNetworking` and Keychain storage. It validates private addresses for plain HTTP; HTTPS remains required for other hosts.

## API

[OpenAPI specification](openapi.json) and [Swift client](../ios/LeafyClient.swift).

All routes require `Authorization: Bearer <LEAFY_API_TOKEN>`. No cookies or browser CORS access are provided. The device key stays on the server.

| Request | Purpose |
| --- | --- |
| `GET /v1/status` | Read protected supply voltage, command state, the age of that reading and main-battery SOC if available |
| `POST /v1/heater/commands` | Submit an explicit `on` or `off` request |
| `GET /v1/commands/{id}` | Look up a previously submitted command without sending it again |

Example command body:

```json
{"action":"on","issuedAt":"2026-11-16T12:00:00Z"}
```

Set `Content-Type: application/json` and `Idempotency-Key` to a newly generated UUID. Generate the timestamp at the user's button tap; the example timestamp above is intentionally not reusable. Commands older than 10 seconds or over 5 seconds in the future are rejected. Keep the phone's clock correct.

Add `"extend": true` to an On only when the user deliberately asks for a new 15 minutes while heat is already requested. Without it such an On is rejected with `reason: already_requested` and the timer is left alone. On the local bridge the board makes that decision (the server sends `X-Leaf-Only-If-Idle: 1` with a plain On); firmware from before 12 December 2026 ignores the header.

The app should save the UUID and command before sending. A duplicate ID returns its existing result; it is not forwarded again, including after a server restart. Do not generate a new ID to automatically retry a failed request. A fresh UUID is for a new, deliberate user action.

Command outcomes:

- `accepted` (HTTP 202): Leafy queued the request. This is **not confirmation that the heater is running or stopped**. Subsequent `lastCommandError` may reveal CAN failure, but no car climate-state decoder is implemented.
- `rejected`: nothing was sent to the car. `reason` says why when there is a specific cause: `device_not_connected`, `expired` (On older than 10 s at hand-out or on arrival at the board), `no_expiry` (the board got an On without an expiry), `already_requested`, `cancelled` (relay: Off was requested before the board collected this On, which was then withdrawn), `not_started` (low or unknown protected voltage, or a busy sequence). Without a reason: the board rejected the request, e.g. commissioning lock. From a Rev H.4 board also `usb_power` (the board runs on USB power only), `supply_unknown` (it cannot tell where its power comes from) and `bench_mode` (firmware built for the bench, CAN locked): heat on is refused in all three.
- `pending`: another request with this ID is still in progress. Poll its command-result URL.
- `unknown`: delivery may have happened but the response/result was lost, or the board could not send its first CAN frames (`reason: send_failed`). Check the car; never automatically resend On with a new ID.

Status from a Rev H.4 board also carries `supply.source` (`car`, `usb`, `unknown`, `bench`, `not_indicated`), `supply.batteryValid`, `uncertainAfterRestart` and `lte`. Older firmware leaves them out; the server then answers `null` (or `false` for `uncertainAfterRestart`). API version 1.2.0; `cancelled` came with 1.3.0.

A separate HTTP 409 `delivery_busy` error means another HTTP delivery is still in flight and this new request was **not sent**. Wait for the result, then explicitly request Off if needed. In relay mode an Off does not have to wait for an On that the board has not collected: the On is withdrawn (`reason: cancelled`) and only the Off goes out. An On the board already has cannot be withdrawn, and an Off then gets `delivery_busy`. Off can preempt a running heater sequence once the earlier HTTP delivery has finished. New On requests are rate limited to one per three seconds; Off is not subject to that interval.

The server sends no commands on startup/reconnect, has no offline command queue and does not retry board commands. It reserves each command in an owner-only, durable local ledger before contacting Leafy. At 10,000 recorded IDs it fails closed; archive/reset only while stopped, with all old clients retired and the app token rotated. Do not delete history as routine troubleshooting.

## Battery and heater meanings

`protectedSupplyVolts` is the measured supply **after the input diode**. It is neither the exact battery-terminal voltage nor the 12 V battery's charge percentage.

`tractionBattery.socPercent` is the main traction battery's BMS SOC decoded from EV-CAN `0x55B`, following the pinned OVMS implementation. It may differ from the dashboard percentage. It is not battery health/SOH or range.

Firmware listens without transmitting for 1.5 seconds each minute while idle, and also collects received frames during commanded CAN activity. A sleeping car may provide no new readings. Status reads never wake it. The default sampling schedule adds some power consumption; repeat parked-current checks before relying on long-term parking performance.

- `fresh`: sample age at most 120 seconds.
- `stale`: older sample; show the age alongside the value.
- `unavailable`: updated firmware has not received a valid SOC sample since boot.
- `unsupported`: installed firmware does not provide SOC yet, or telemetry is disabled.

Missing values are `null`, never a fabricated 0%. Do not show an old percentage as live. If the device cannot be read, the server returns 503 instead of a cached successful status. `heater.actualState` remains `unknown`; `heater.requested` is local request/timer state only.

Status fields added 12 December 2026 (clients must treat them as optional, because older servers do not send them):

| Field | Meaning |
| --- | --- |
| `observedAgeSeconds` | Seconds since `observedAt` on the server's clock. Judge the status by this, not by the time of the fetch |
| `staleAfterSeconds` | Do not start heat on a status older than this: 45 in relay mode, 15 on the local bridge. Off does not depend on it |
| `heater.autoOffSeconds` | Seconds until Leafy's own timer asks the car for Off. An attempt, not a confirmed stop. `0`: the timer has run out and heat is still requested. `null`: no request, or firmware that does not report it |

Show `heater.requested` as a request. With `lastCommandError` other than 0, or `autoOffSeconds` 0, the state is uncertain: say so and offer Off. `requestBusy` is only true of the moment in `observedAt`; a sequence lasts at most 3.3 s.

The prototype now has the 16 November dual-battery website firmware installed, including the JSON endpoint and passive SOC sampling. The bridge’s `tractionBattery.socPercent` remains the BMS value; the dashboard field has not been added to this API. The normal website received both signals from the car, but that does not establish end-to-end bridge/iOS validation. Older firmware remains supported with voltage-only status. No hardware or Mouser changes are required.

## iOS use

Open [the app project](../ios/Leafy.xcodeproj) to use the provided native UI. It already saves the token in Keychain, polls status while active, persists command intent and handles uncertain results. The example below is for other clients; preserve these same behaviors.

```swift
let client = try LeafyClient(baseURL: serverURL, apiToken: tokenFromKeychain)
let status = try await client.status()

// Only in response to a deliberate user tap:
let id = UUID()
let command = LeafyClient.Command(.on)
// Persist id and command here before sending; disable duplicate taps.
let result = try await client.send(command, id: id)
// Show result.message. Do not turn an "accepted" result into "heater running".
```

If `deliveryUnknown(id)` is thrown, query `commandResult(id:)` after connectivity recovers. A 404 does not justify an automatic fresh On: the original request may still be in transit. Let the user check the car and make an explicit decision. Preserve unresolved IDs across app restarts. Do not queue taps while offline.

## Validation

```sh
node --test server/test/*.test.mjs
```

The tests use temporary simulated boards, including a complete local HTTP chain. They cover authentication, stale/missing status, body limits, redirects, rejection, unknown outcomes, expiry, UUID casing, concurrent duplicates, delivery ordering and persistence across restart. The relay tests run on an injected clock and cover the On expiry at hand-out (including the review's case: accepted at 9.8 s, collected 3.5 s later), `ttlMs`/`heldMs`, Off without expiry, the already-requested guard, status age and countdown, the short holds, and connection reuse on the board's routes. No test sends vehicle commands.

The native app builds and has been tested interactively in the iOS simulator against a fake board through the real bridge. Seven host logic tests and 23 server tests pass. Physical iPhone/vehicle status and commands through this bridge still require device testing. Battery reception on the normal board-hosted website has been demonstrated separately. See [implementation and acceptance record](../docs/API-2026-11-16.md).

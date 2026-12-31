# Leafy for iPhone

A native SwiftUI app for Leafy’s home-Wi-Fi API, entirely in Norwegian. One big button starts or stops heating; below it a card shows the main battery’s **BMS percentage** and the protected 12 V supply. A home-screen widget shows the battery and, in the medium and large sizes, has the same heat button. The separate dashboard percentage remains available on the board’s website; the current API exposes BMS only.

## Signing

The developer team, signing certificate, provisioning profiles and upload script of the owner's own builds are not in this repository. In the published project `DEVELOPMENT_TEAM` is empty, signing is automatic, the bundle identifiers are placeholders (`no.leafy.app`, `no.leafy.app.widget`) and there is no app icon: set your own in [project.yml](project.yml) before building for a phone.

The app and widget share the server connection, the latest command and the widget snapshot through a keychain access group, `<team ID>.no.leafy.app.shared` (`keychain-access-groups`). This replaced the earlier App Group.

## Server

The app is built with a server address (`LeafyServerURL` in [project.yml](project.yml)), so setup only asks for the app key, `LEAFY_API_TOKEN` from the server's private configuration. The published address, `https://your-app.up.railway.app`, is a placeholder for your own deployment. With an HTTPS server the app works on mobile data, and the «Ikke hjemme» state is not used. A home-network server (`http://` on a private address) still works as before.

When the board is not connected to the server, the pill says «Bilen er ikke tilkoblet», and a command comes back as «Leafy er ikke koblet til serveren akkurat nå. Ingenting ble sendt.»

## Screens

The main screen has these states (the last three were added on 12 December 2026):

| State | Button | Below the button |
| --- | --- | --- |
| Av (idle) | White, «Start varme» | «Slår seg av automatisk etter 15 min» |
| Sender | Pale, spinning ring, «Starter …» / «Stopper …» | «Det kan ta noen sekunder å vekke bilen». While Leafy is busy with an On: a second button «Stopp varme» |
| Forespurt (requested) | Orange, «Stopp varme», ring shows time left | «Varme forespurt · 12 min igjen», «Leafy ber bilen slå av kl. 08:41», «Sendt til bilen · ikke bekreftet», and «Start 15 nye minutter» |
| Usikker (uncertain) | Yellow, «Stopp varme» | Yellow box: «Usikkert om varmen er på» with Leafy's error code, or «Usikkert om varmen er slått av» when the timer has run out. «Prøv å starte på nytt» |
| Gammel status (stale) | Grey, disabled | «Venter på ny status fra bilen» with the age of the last report, and a second button «Stopp varme» |
| Feilet | «Prøv igjen» | Red box explaining what failed. When connected: «Ikke nå» and a second button «Stopp varme» |
| Ikke hjemme | Grey, disabled | «Varmen kan styres når telefonen er på hjemme-Wi-Fi» and the last update time |

The app never says «Varmer» on the strength of a request. Leafy cannot read the heater's state back from the car (`heater.actualState` is always `unknown`), so an accepted On is shown as a request. The word «Varmer» is reserved for a future `actualState` of `on`. A request together with an error from the board (`lastCommandError` other than 0), or with a timer that has run out, is shown as uncertain, with Off as the big button.

The pill under the title says whether the app is connected, the home server is not answering, the server cannot reach the car, or the phone is not on Wi-Fi. It says «Gammel status» with the age when the server answers but the board's report is too old. «Ikke hjemme» is a guess from the phone’s network path (mobile data only, or no network); the app cannot read the Wi-Fi name.

The countdown comes from the board's own timer (`heater.autoOffSeconds`) when the firmware and server report it, and it is the time until Leafy **asks** the car for Off, not a confirmed stop. With older firmware or an older server it is worked out on the phone from the accepted On request plus Leafy’s fixed 15-minute timer, as before.

### How old is the status

Through the relay, `/v1/status` is the board's last report, which can be many seconds old even though the fetch just succeeded. The app therefore keeps two things apart:

- **The server answers** (`isOnline`): a successful fetch within the last 15 s. The app asks every 5 s. This is all Off needs, together with an unlocked board.
- **The report is fresh** (`statusFresh`): the report's age is within the server's `staleAfterSeconds` (45 s through the relay, which matches the board's 25 s poll with margin; 15 s on a home server). The age comes from the server's `observedAgeSeconds`; with an older server the app compares `observedAt` with the phone's clock. On needs a fresh report. A report that says «a sequence is running» is believed for 10 s only, because a sequence lasts at most 3.3 s.

«Stopp varme» is offered whenever the server answers and the board is unlocked: as the big button in the requested and uncertain states, and as a second button while Leafy is busy with an On, while the status is stale, and beside «Prøv igjen». It is not offered while the app's own request is still on its way, because the server takes one request at a time.

### Starting again while heat is requested

A plain «Start varme» is never sent while Leafy reports a heat request, and the server and the board refuse one too. A new On would restart Leafy's 15-minute timer, so it has its own button: «Start 15 nye minutter» (or «Prøv å starte på nytt» in the uncertain state). It sends the request with `extend: true` and needs a server from 12 December 2026 or later.

## Widget

`LeafyWidget` is a WidgetKit extension in small, medium and large sizes.

- **Small:** battery percentage, 12 V supply and update time; a heat icon while heat is requested.
- **Medium and large:** the same plus a heat button (iOS 17 interactive widget, `HeatIntent`). It sends the command from the widget without opening the app.
- The widget reads the server and app token from the same Keychain items as the app, through a shared keychain access group (`keychain-access-groups` in both entitlements files). The app moves items saved by older versions into that group at launch.
- A non-secret snapshot (percentage, voltage, heat state, end time) is kept in the same keychain group, readable after the first unlock, so the widget can draw while the server is unreachable or the phone is locked.
- The widget follows the app’s safety rules: it journals the command before sending, and never sends a new On while the last command’s outcome is uncertain. Problems show as a short red line for ten minutes.
- The widget's picture can be many minutes old, so a tap always reads the state again before anything is sent. «Start varme» is then held to the same rules as in the app (`OnBlock` in `Leafy/Model.swift`): not while a sequence runs, not on a stale report, and **not when heat is already requested**. In that last case nothing is sent; the widget redraws with the request and «Stopp varme». A tap on an old «Start varme» can therefore not restart the timer. Extending is done in the app. «Stopp varme» needs only an answering server and an unlocked board.
- The heat line says «Forespurt til 08:41» (a request, not a confirmed state) or «Usikker varmestatus». «Oppdatert» shows when the board made its report, not when the widget fetched it.
- WidgetKit decides how often the widget refreshes (about every 15 minutes, plus right after commands and when the app sees a change).

On a physical iPhone both targets need the shared keychain access group. It is set in their entitlements files and takes effect once a signing team is selected.

## Run in the simulator

Open [Leafy.xcodeproj](Leafy.xcodeproj), select **Leafy** and an installed iPhone simulator, then Run. No Apple Developer membership is needed for simulator use. The project is checked in; XcodeGen is only needed after changing [project.yml](project.yml).

For an isolated test connection, run from the repository root:

```sh
node ios/scripts/simulator-server.mjs
```

Enter these **test-only** settings in the app:

- Serveradresse: `http://127.0.0.1:18787`
- App-nøkkel: `leafy-simulator-token-not-for-real-cars`

The fixture binds only to loopback and uses the real API bridge with a fake board. It cannot contact a car and never reads private configuration. Its public token is not a real credential. Stop it with Ctrl+C. Ports 18787–18789 must be free. The simulator’s loopback reaches the Mac; on a physical iPhone, loopback refers to the phone.

## Connect to your actual Leafy

1. Start the [home API server](../server/README.md) on an awake Mac or other home host. It must be configured with the board’s URL and control key.
2. In the app enter the **server’s** LAN URL, such as `http://192.168.1.50:8787`. This is not the board’s website URL.
3. Enter `LEAFY_API_TOKEN` from your private `server/.env.local`. Do not use the board’s control key. The app token and server URL are saved together in this device’s Keychain, accessible while unlocked and not synchronized to other devices.
4. Allow Local Network access if iOS asks. Keep the iPhone, server and car on the reachable home network. If access was denied, change it under iOS Settings → Privacy & Security → Local Network.
5. Verify the readings first, then perform a supervised Heat On/Off check while parked. Simulator results are not a vehicle acceptance test.

To install on an iPhone, open the project in Xcode, select your signing team under Signing & Capabilities, select the phone and Run. This task did not configure signing, install on a phone, deploy a permanent server or publish to TestFlight/App Store.

HTTP is allowed only for private IPv4, loopback and `.local` addresses by app validation; other servers require HTTPS. Certificate checks are not bypassed, redirects are refused and no blanket ATS exception is used. Plain HTTP still exposes the token to the local network: use only trusted home Wi-Fi, with no port forwarding or public tunnel. The iOS deployment target is 17; simulator testing used iOS 26.1.

## Commands and readings

- One tap on «Start varme» or «Stopp varme» sends the request; there is no extra confirmation.
- “Accepted” means the board queued a request, **not** that physical heating or shutdown was confirmed.
- The app saves a UUID and command intent before sending, disables duplicate taps during delivery and never automatically resends a command. No offline command queue is used.
- A rejected or uncertain result shows the «Prøv igjen» state and survives app restart. For a rejection, «Prøv igjen» sends the same request again. For an uncertain result it first looks the request up; only if it is still uncertain does it ask «Sende på nytt?» before sending. «Ikke nå» clears the warning without sending anything. Explicit Off remains available when connected.
- The latest command record is retained when forgetting a connection and restored only for the same server URL. A later deliberate command replaces that record; the API server retains the complete command ledger.
- Status polls every five seconds while foregrounded, without overlapping requests. Backgrounding clears live status. Network waits are bounded by the client’s 10/12-second request/resource limits.
- Missing data appears as `—`; older battery data is labelled **Sist kjente**. Battery age advances locally between polls. A failed status read disables commands; the last reading stays on screen greyed out. No successful fetch for 15 seconds also disables commands. A board report older than the server's limit disables On only (see [How old is the status](#how-old-is-the-status)).
- An On that was too old when it reached the relay or the board comes back as «Forespørselen ble for gammel … Ingenting ble sendt». An On refused because heat was already requested is not shown as a failure: the screen shows the request that is already there.
- Protected supply is measured **after the input diode**, not exact battery-terminal voltage. The BMS percentage is traction-battery charge, not battery health or range.

## Testing

Host logic tests use the same model/client source as the app:

```sh
ios/scripts/test-logic.sh
node --test server/test/*.test.mjs
```

Build and optionally run Xcode tests with a destination available on your Mac:

```sh
xcodebuild -project ios/Leafy.xcodeproj -scheme Leafy \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.1' \
  -derivedDataPath ios/build build-for-testing
```

After starting the fixture, change `build-for-testing` to `test` to run the unit/UI test targets. The UI test suite expects the fixture above and never uses a real car connection. Do not point that fixture at real hardware.

**25 November 2026, redesign and widget:** 9 model tests pass (adds heating countdown, failure/away states and confirm-before-resend). The app and widget build for the iOS 26.3 simulator. The UI tests compile but were not run. Against the fake-car fixture, checked by hand: idle, heating with countdown, rejected command → «Prøv igjen» → resend, server unable to reach the car, the settings sheet, the medium widget starting heat on the fake car, the app picking that up, and the widget following an Off from the app. Not checked: the large widget on screen, the «Ikke hjemme» state (needs mobile data), dark mode, and a physical iPhone.

**12 December 2026, H.3 review points 10–12:** 23 model tests pass (`ios/scripts/test-logic.sh`), 14 of them new: status age from the server, the old «busy» report, stale reports, the older-server fallback, uncertain and elapsed-timer states, the extend rule, the shared On gate, the widget snapshot and decoding of older data. Before the change, a scratch copy of the committed model showed both faults the review describes: a 24 s old «busy» report gave the sending state with the only button disabled, and a request with error 259 gave «Varmer». The app and widget build for the iOS simulator (`xcodebuild`, scheme Leafy, Debug). **Not done:** the new states have not been looked at on screen, the UI tests were not run, nothing was installed on a phone or uploaded to TestFlight, and the widget's new behaviour has only been exercised through the shared model code, not in WidgetKit.

**28 December 2026, H.6 review 2, points 03 and 08:** 26 model tests pass, two of them new: the uncertain state after a restart of the board, with and without a heat request, and the texts for a command that met another delivery and for a withdrawn On. The app and widget build for the simulator. **Not done:** the changed screen and widget have not been looked at, and nothing was installed on a phone.

See [the dated verification report](verification/2026-11-16.md) for what actually ran, including the simulator automation limitation. Built apps, DerivedData and Xcode user state are ignored by Git. No private token is included in source or screenshots.

References: [Apple’s local-network ATS setting](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking), [device-only unlocked Keychain storage](https://developer.apple.com/documentation/security/ksecattraccessiblewhenunlockedthisdeviceonly).

import XCTest
@testable import Leafy

final class MemoryStore: LeafyStore {
    var config: Connection?
    var journal: CommandRecord?
    var failWrites = false
    func connection() throws -> Connection? { config }
    func save(connection: Connection) throws { if failWrites { throw URLError(.cannotWriteToFile) }; config = connection }
    func forgetConnection() throws { config = nil }
    func record() throws -> CommandRecord? { journal }
    func save(record: CommandRecord) throws { if failWrites { throw URLError(.cannotWriteToFile) }; journal = record }
}
final class FakeAPI: LeafyAPI {
    var offline = false
    var unknown = false
    var notConnected = false
    var posts = 0
    var gets = 0
    var ids: [UUID] = []
    var commands: [LeafyClient.Command] = []
    var rejectReason: String?
    var failure: Error?
    var onSend: (() -> Void)?
    /// The current server's shape: it says how old the board's report is and when it goes stale.
    var sample = FakeAPI.status()
    static func status(requested: Bool = false, busy: Bool = false, error: Int = 0, age: Double? = 0, staleAfter: Double? = 45,
                       autoOff: Int? = nil, observedAt: String = "2026-11-16T12:00:00Z", writable: Bool = true, actual: String = "unknown",
                       restarted: Bool? = nil) -> LeafyClient.Status {
        .init(apiVersion: 1, deviceReachable: true, observedAt: observedAt, observedAgeSeconds: age, staleAfterSeconds: staleAfter,
              protectedSupplyVolts: 13.7, canWriteEnabled: writable, requestBusy: busy, lastCommandError: error,
              heater: .init(requested: requested, actualState: actual, autoOffSeconds: autoOff),
              tractionBattery: .init(socPercent: 92.5, ageSeconds: 26, availability: "fresh", source: "ev_can_0x55b_bms"),
              uncertainAfterRestart: restarted)
    }
    func status() async throws -> LeafyClient.Status { gets += 1; if offline { throw URLError(.notConnectedToInternet) }; return sample }
    func send(_ command: LeafyClient.Command, id: UUID) async throws -> LeafyClient.CommandResult {
        posts += 1; ids.append(id); commands.append(command); onSend?()
        if let failure { throw failure }
        if unknown { throw LeafyClient.Failure.deliveryUnknown(id) }
        if let rejectReason { return .init(commandId: id.uuidString.lowercased(), action: command.action.rawValue, outcome: "rejected", actualHeaterState: "unknown", createdAt: command.issuedAt, message: "Nothing was sent", reason: rejectReason) }
        if notConnected { return .init(commandId: id.uuidString.lowercased(), action: command.action.rawValue, outcome: "rejected", actualHeaterState: "unknown", createdAt: command.issuedAt, message: "Leafy is not connected", reason: "device_not_connected") }
        return .init(commandId: id.uuidString.lowercased(), action: command.action.rawValue, outcome: "accepted", actualHeaterState: "unknown", createdAt: command.issuedAt, message: "Request accepted; verify in car")
    }
    func commandResult(id: UUID) async throws -> LeafyClient.CommandResult {
        .init(commandId: id.uuidString.lowercased(), action: "on", outcome: "unknown", actualHeaterState: "unknown", createdAt: "2026-11-16T12:00:00Z", message: "Check car")
    }
    func close() {}
}
extension LeafyClient.Status {
    func with(requested: Bool) -> LeafyClient.Status {
        .init(apiVersion: apiVersion, deviceReachable: deviceReachable, observedAt: observedAt, observedAgeSeconds: observedAgeSeconds, staleAfterSeconds: staleAfterSeconds, protectedSupplyVolts: protectedSupplyVolts, canWriteEnabled: canWriteEnabled, requestBusy: requestBusy, lastCommandError: lastCommandError, heater: .init(requested: requested, actualState: "unknown"), tractionBattery: tractionBattery)
    }
}
@MainActor final class LeafyTests: XCTestCase {
    let token = String(repeating: "a", count: 32)
    func testConnectionRejectsUnsafeAddressesAndShortToken() {
        for address in ["http://example.com", "http://user:pass@192.168.1.2", "http://192.168.1.2/path", "http://192.168.1.2?secret=x", "file:///tmp", "http://192.168.1.999"] {
            XCTAssertThrowsError(try Connection.validate(address: address, token: token), address)
        }
        XCTAssertThrowsError(try Connection.validate(address: "http://192.168.1.2:8787", token: "short"))
        for address in ["http://192.168.1.2:8787", "http://127.0.0.1:18787", "http://leafy.local:8787", "https://leafy.example.com"] {
            XCTAssertNoThrow(try Connection.validate(address: address, token: token))
        }
    }
    func testConnectOnlyReadsAndPersistsCredentials() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        XCTAssertNotNil(store.config); XCTAssertEqual(api.posts, 0)
        XCTAssertEqual(model.batteryText, "92 %")
        XCTAssertEqual(model.phase, .idle)
        XCTAssertTrue(model.canHeatOn)
    }
    func testFailedStatusClearsReadingsAndDisablesCommands() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        api.offline = true; await model.refresh(); await model.send(.on)
        XCTAssertNil(model.status); XCTAssertFalse(model.canHeatOn)
        XCTAssertFalse(model.canHeatOff); XCTAssertEqual(api.posts, 0)
        XCTAssertFalse(model.message.isEmpty)
        XCTAssertEqual(model.phase, .failed)
        XCTAssertEqual(model.batteryText, "92 %", "last reading stays visible, greyed out")
        model.onWiFi = false; await model.refresh()
        XCTAssertEqual(model.phase, .away)
    }
    func testHeatingShowsCountdownAndOffStopsIt() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        api.onSend = { api.sample = api.sample.with(requested: true) }
        await model.send(.on)
        guard case .requested(let end?) = model.phase else { return XCTFail("expected a heat request, got \(model.phase)") }
        XCTAssertEqual(end.timeIntervalSinceNow, heatDuration, accuracy: 5)
        api.onSend = { api.sample = api.sample.with(requested: false) }
        await model.send(.off)
        XCTAssertEqual(model.phase, .idle); XCTAssertEqual(api.posts, 2)
    }
    func testUncertainRetryNeedsConfirmationBeforeResending() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        api.unknown = true; await model.send(.on)
        XCTAssertEqual(model.phase, .failed)
        let outcome = await model.retry()
        XCTAssertEqual(outcome, .needsConfirmation); XCTAssertEqual(api.posts, 1)
        api.unknown = false; await model.resendUncertain()
        XCTAssertEqual(api.posts, 2); XCTAssertEqual(model.latestCommand?.outcome, "accepted")
    }
    func testRemoteServerExplainsMissingCarAndIgnoresHomeWiFi() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "https://leafy.example.com", token: token)
        XCTAssertTrue(model.isRemote)
        api.notConnected = true; await model.send(.on)
        XCTAssertEqual(model.phase, .failed)
        XCTAssertEqual(model.latestCommand?.reason, "device_not_connected")
        XCTAssertTrue(model.failure?.detail.contains("Ingenting ble sendt") == true)
        api.offline = true; model.onWiFi = false; await model.refresh()
        XCTAssertEqual(model.problem, .offline, "mobile data is fine for an internet server")
        XCTAssertEqual(model.phase, .failed)
    }
    func testIntentIsSavedBeforeSendingAndNotReplayedAfterRestart() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        api.onSend = { XCTAssertEqual(store.journal?.outcome, "pending") }
        await model.send(.on)
        XCTAssertEqual(api.posts, 1); XCTAssertEqual(store.journal?.outcome, "accepted")
        let restored = LeafyModel(store: store, makeClient: { _ in api })
        await restored.refresh()
        XCTAssertEqual(restored.latestCommand?.id, store.journal?.id); XCTAssertEqual(api.posts, 1)
    }
    func testUnknownBlocksNewOnButAllowsExplicitOffAndLookupNeverResends() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        api.unknown = true; await model.send(.on)
        XCTAssertEqual(model.latestCommand?.outcome, "unknown")
        XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canHeatOff)
        await model.send(.on); await model.checkCommand()
        XCTAssertEqual(api.posts, 1)
        let restored = LeafyModel(store: store, makeClient: { _ in api })
        await restored.refresh(); XCTAssertFalse(restored.canHeatOn)
        XCTAssertEqual(api.posts, 1)
        api.unknown = false; await restored.send(.off)
        XCTAssertEqual(api.posts, 2); XCTAssertEqual(restored.latestCommand?.action, "off")
    }
    func testJournalFailurePreventsCommandDelivery() async {
        let store = MemoryStore(), api = FakeAPI()
        let model = LeafyModel(store: store, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        store.failWrites = true; await model.send(.on)
        XCTAssertEqual(api.posts, 0); XCTAssertFalse(model.message.isEmpty)
    }
    func testReadingsAgeAndBackgroundDisablesCommands() async {
        let store = MemoryStore(), api = FakeAPI()
        var now = Date()
        let model = LeafyModel(store: store, now: { now }, makeClient: { _ in api })
        await model.connect(address: "http://127.0.0.1:18787", token: token)
        now.addTimeInterval(100)
        XCTAssertTrue(model.batteryDetail.contains("Sist kjente"))
        XCTAssertFalse(model.canHeatOn)
        model.suspend(); XCTAssertNil(model.status)
        await model.refresh(); XCTAssertTrue(model.canHeatOn)
        model.forget(); XCTAssertNil(store.config); XCTAssertNil(model.connection)
    }

    // ---- Review of 12 December 2026, points 10–12.

    private func connected(_ api: FakeAPI, store: MemoryStore = MemoryStore(), now: @escaping () -> Date = Date.init,
                           address: String = "https://leafy.example.com") async -> LeafyModel {
        let model = LeafyModel(store: store, now: now, makeClient: { _ in api })
        await model.connect(address: address, token: token)
        return model
    }
    /// Point 11, the review's sample: a 24 s old report taken 100 ms into an On sequence.
    func testOldBusyReportIsNotShownAsSendingAndOffStaysAvailable() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, busy: true, age: 24)
        let model = await connected(api)
        XCTAssertEqual(model.observedAge ?? -1, 24, accuracy: 2, "the age comes from the server, not from the fetch")
        XCTAssertEqual(model.phase, .stale, "a sequence lasts 3.3 s: a 24 s old «busy» says nothing about now")
        XCTAssertFalse(model.statusFresh); XCTAssertFalse(model.canHeatOn)
        XCTAssertTrue(model.canHeatOff); XCTAssertTrue(model.offersStop)
        await model.send(.on); XCTAssertEqual(api.posts, 0)
        await model.send(.off); XCTAssertEqual(api.posts, 1); XCTAssertEqual(api.commands.last?.action, .off)
    }
    func testFreshBusyReportShowsSendingWithOffAsSecondControl() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, busy: true, age: 0.4)
        let model = await connected(api)
        XCTAssertEqual(model.phase, .sending(.on))
        XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canHeatOff)
        XCTAssertTrue(model.offersStop, "the big button is busy, so Off is offered beside it")
        await model.send(.off); XCTAssertEqual(api.posts, 1)
    }
    func testReportOlderThanTheServersLimitBlocksOnButNotOff() async {
        var now = Date()
        let api = FakeAPI(); api.sample = FakeAPI.status(age: 40, staleAfter: 45)
        let model = await connected(api, now: { now })
        XCTAssertEqual(model.phase, .idle); XCTAssertTrue(model.canHeatOn, "40 s is inside the relay's 45 s limit: no flapping against a 25 s heartbeat")
        now.addTimeInterval(8)
        XCTAssertTrue(model.isOnline); XCTAssertEqual(model.phase, .stale)
        XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canHeatOff); XCTAssertTrue(model.offersStop)
        api.sample = FakeAPI.status(age: 2); await model.refresh()
        XCTAssertEqual(model.phase, .idle); XCTAssertTrue(model.canHeatOn); XCTAssertFalse(model.offersStop)
    }
    func testOlderServerWithoutAgeFallsBackToItsTimestamp() async {
        let now = Date()
        let precise = ISO8601DateFormatter(); precise.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let api = FakeAPI()
        api.sample = FakeAPI.status(age: nil, staleAfter: nil, observedAt: precise.string(from: now.addingTimeInterval(-30)))
        let model = await connected(api, now: { now })
        XCTAssertEqual(model.observedAge ?? -1, 30, accuracy: 1)
        XCTAssertTrue(model.canHeatOn, "30 s is inside the default 45 s limit")
        XCTAssertFalse(model.canExtend)
        api.sample = FakeAPI.status(age: nil, staleAfter: nil, observedAt: ISO8601DateFormatter().string(from: now.addingTimeInterval(-90)))
        await model.refresh()
        XCTAssertEqual(model.phase, .stale); XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canHeatOff)
        api.sample = FakeAPI.status(age: nil, staleAfter: nil, observedAt: ISO8601DateFormatter().string(from: now.addingTimeInterval(600)))
        await model.refresh()
        XCTAssertEqual(model.observedAge ?? -1, 0, accuracy: 1, "a server clock ahead of the phone counts as now, never as the future")
        api.sample = FakeAPI.status(age: nil, staleAfter: nil, observedAt: "not a time")
        await model.refresh()
        XCTAssertEqual(model.phase, .stale, "an unreadable time is treated as old: no On, Off still possible")
        XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canHeatOff)
    }
    /// Point 12, the review's case: requested=true, actualState=unknown, lastCommandError=259.
    func testRequestWithBoardErrorIsShownAsUncertainNotAsHeating() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, error: 259, autoOff: 880)
        let model = await connected(api)
        guard case .uncertain(let end?) = model.phase else { return XCTFail("expected uncertain, got \(model.phase)") }
        XCTAssertEqual(end.timeIntervalSinceNow, 880, accuracy: 5)
        XCTAssertTrue(model.uncertainty?.detail.contains("259") == true)
        XCTAssertFalse(model.heatConfirmed); XCTAssertTrue(model.canHeatOff)
        await model.send(.on); XCTAssertEqual(api.posts, 0, "a plain On is not sent while heat is requested")
        await model.send(.off); XCTAssertEqual(api.commands.last?.action, .off)
    }
    func testRequestIsNeverCalledConfirmedWhileTheStateIsUnknown() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, autoOff: 600)
        let model = await connected(api)
        guard case .requested(let end?) = model.phase else { return XCTFail("expected a request, got \(model.phase)") }
        XCTAssertEqual(end.timeIntervalSinceNow, 600, accuracy: 5, "the board's countdown, not 15 min from the command")
        XCTAssertFalse(model.heatConfirmed)
        api.sample = FakeAPI.status(requested: true, autoOff: 600, actual: "on"); await model.refresh()
        XCTAssertTrue(model.heatConfirmed)
    }
    func testElapsedTimerWithHeatStillRequestedIsUncertain() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, autoOff: 0)
        let model = await connected(api)
        XCTAssertEqual(model.phase, .uncertain(endsAt: nil))
        XCTAssertTrue(model.uncertainty?.title.contains("slått av") == true)
        XCTAssertTrue(model.canHeatOff)
    }
    /// H.6 review 2, finding 08: the board restarted while heat was requested.
    func testRestartUncertaintyIsShownWithAndWithoutARequest() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(restarted: true)
        let model = await connected(api)
        XCTAssertEqual(model.phase, .uncertain(endsAt: nil), "no request stands, but the heater may be running")
        XCTAssertTrue(model.uncertainty?.detail.contains("startet på nytt") == true)
        XCTAssertTrue(model.canHeatOff); XCTAssertTrue(model.canHeatOn, "a new On is one of the two ways out")
        api.sample = FakeAPI.status(requested: true, autoOff: 3, restarted: true); await model.refresh()
        guard case .uncertain = model.phase else { return XCTFail("the countdown to the board's own Off is not a normal request: \(model.phase)") }
        api.onSend = { api.sample = FakeAPI.status(restarted: false) }
        await model.send(.off)
        XCTAssertEqual(api.commands.last?.action, .off); XCTAssertEqual(model.phase, .idle)
        let now = Date()
        XCTAssertEqual(LeafySnapshot(status: FakeAPI.status(restarted: true), record: nil, now: now).heatUncertain, true)
        XCTAssertEqual(LeafySnapshot(status: FakeAPI.status(restarted: false), record: nil, now: now).heatUncertain, false)
        XCTAssertEqual(LeafySnapshot(status: FakeAPI.status(), record: nil, now: now).heatUncertain, false)
    }
    /// Finding 03: a refusal because another command was on its way is not the car refusing.
    func testBusyDeliveryAndAWithdrawnOnHaveTheirOwnText() async {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, autoOff: 600)
        let model = await connected(api)
        api.failure = LeafyClient.Failure.deliveryBusy; await model.send(.off)
        XCTAssertEqual(model.phase, .failed); XCTAssertEqual(model.latestCommand?.reason, "delivery_busy")
        XCTAssertEqual(model.failure?.title, "En annen forespørsel var på vei")
        XCTAssertTrue(model.failure?.detail.contains("Stopp varme") == true)
        XCTAssertFalse(model.latestCommand?.message.contains("12 V") == true)
        let other = FakeAPI(); let second = await connected(other)
        other.rejectReason = "cancelled"; await second.send(.on)
        XCTAssertEqual(second.phase, .idle, "the user asked for Off: nothing has failed")
        XCTAssertNil(second.latestCommand?.shortFailure)
    }
    func testExtendingNeedsADeliberateRequestAndAServerThatKnowsIt() async throws {
        let api = FakeAPI(); api.sample = FakeAPI.status(requested: true, autoOff: 300)
        let model = await connected(api)
        XCTAssertFalse(model.canHeatOn); XCTAssertTrue(model.canExtend)
        await model.send(.on); XCTAssertEqual(api.posts, 0)
        await model.send(.on, extend: true); XCTAssertEqual(api.posts, 1)
        let sent = try JSONSerialization.jsonObject(with: JSONEncoder().encode(api.commands[0])) as! [String: Any]
        XCTAssertEqual(sent["extend"] as? Bool, true); XCTAssertEqual(sent["action"] as? String, "on")
        // Older servers refuse unknown fields, so a plain command must not carry the key at all.
        for command in [LeafyClient.Command(.on), LeafyClient.Command(.off), LeafyClient.Command(.off, extend: true)] {
            let body = try JSONSerialization.jsonObject(with: JSONEncoder().encode(command)) as! [String: Any]
            XCTAssertEqual(Set(body.keys), ["action", "issuedAt"])
        }
        let old = FakeAPI(); old.sample = FakeAPI.status(requested: true, age: nil, staleAfter: nil, observedAt: ISO8601DateFormatter().string(from: Date()))
        let onOldServer = await connected(old)
        XCTAssertFalse(onOldServer.canExtend)
        await onOldServer.send(.on, extend: true); XCTAssertEqual(old.posts, 0)
    }
    func testOnRefusedBecauseHeatWasAlreadyRequestedIsNotAFailure() async {
        let api = FakeAPI()
        let model = await connected(api)
        api.rejectReason = "already_requested"
        api.onSend = { api.sample = FakeAPI.status(requested: true, autoOff: 420) }
        await model.send(.on)
        XCTAssertEqual(model.latestCommand?.reason, "already_requested")
        guard case .requested = model.phase else { return XCTFail("expected the existing request, got \(model.phase)") }
        XCTAssertNil(model.latestCommand?.shortFailure)
        XCTAssertTrue(model.latestCommand?.message.contains("ikke forlenget") == true)
    }
    func testExpiredOnSaysNothingWasSent() async {
        let api = FakeAPI()
        let model = await connected(api)
        api.rejectReason = "expired"; await model.send(.on)
        XCTAssertEqual(model.phase, .failed)
        XCTAssertEqual(model.failure?.title, "Forespørselen ble for gammel")
        XCTAssertTrue(model.failure?.detail.contains("Ingenting ble sendt") == true)
        XCTAssertEqual(model.latestCommand?.shortFailure, "Forespørselen ble for gammel")
        XCTAssertTrue(model.offersStop, "Off stays reachable beside «Prøv igjen»")
    }
    func testOnRefusedOnUSBPowerNamesTheCause() async {
        // Review of 12 December 2026, point 07: a Rev H.4 board says why it refused.
        for (reason, title) in [("usb_power", "Leafy går på USB-strøm"), ("supply_unknown", "Start varme er sperret"), ("bench_mode", "Start varme er sperret")] {
            let api = FakeAPI()
            let model = await connected(api)
            api.rejectReason = reason; await model.send(.on)
            XCTAssertEqual(model.phase, .failed)
            XCTAssertEqual(model.failure?.title, title)
            XCTAssertTrue(model.failure?.detail.contains("Ingenting ble sendt") == true)
            XCTAssertEqual(model.latestCommand?.shortFailure, title)
            XCTAssertTrue(model.latestCommand?.message.contains("Ingenting ble sendt") == true)
            XCTAssertFalse(model.latestCommand?.message.contains("12 V") == true, "not the generic battery text")
        }
    }
    func testOnGateIsTheSameForAppAndWidget() {
        func block(_ status: LeafyClient.Status, age: TimeInterval = 0, unresolved: Bool = false, extend: Bool = false) -> OnBlock? {
            StatusReading(status: status, age: age).onBlock(unresolved: unresolved, extend: extend)
        }
        XCTAssertNil(block(FakeAPI.status()))
        XCTAssertEqual(block(FakeAPI.status(), unresolved: true), .uncertain)
        XCTAssertEqual(block(FakeAPI.status(writable: false)), .locked)
        XCTAssertEqual(block(FakeAPI.status(busy: true), age: 1), .busy)
        XCTAssertEqual(block(FakeAPI.status(busy: true), age: 24), .stale)
        XCTAssertEqual(block(FakeAPI.status(), age: 46), .stale)
        XCTAssertEqual(block(FakeAPI.status(), age: .infinity), .stale)
        XCTAssertEqual(block(FakeAPI.status(staleAfter: 15), age: 20), .stale, "the local bridge's own limit")
        XCTAssertEqual(block(FakeAPI.status(requested: true)), .alreadyRequested, "a stale widget must not restart the timer")
        XCTAssertNil(block(FakeAPI.status(requested: true), extend: true))
        XCTAssertEqual(block(FakeAPI.status(requested: true), age: 60, extend: true), .stale)
        for item in [OnBlock.uncertain, .locked, .busy, .stale, .alreadyRequested] { XCTAssertFalse(item.text.isEmpty) }
    }
    func testWidgetSnapshotUsesTheReportTimeAndTheBoardCountdown() {
        let fetched = Date(timeIntervalSince1970: 1_800_000_000)
        var snapshot = LeafySnapshot(status: FakeAPI.status(requested: true, age: 20, autoOff: 500), record: nil, now: fetched)
        XCTAssertEqual(snapshot.updatedAt, fetched.addingTimeInterval(-20), "«Oppdatert» is when the board reported, not when the widget fetched")
        XCTAssertEqual(snapshot.heatEndsAt, fetched.addingTimeInterval(500))
        XCTAssertEqual(snapshot.heatUncertain, false); XCTAssertTrue(snapshot.heatRequested)
        snapshot = LeafySnapshot(status: FakeAPI.status(requested: true, error: 259, autoOff: 500), record: nil, now: fetched)
        XCTAssertEqual(snapshot.heatUncertain, true)
        snapshot = LeafySnapshot(status: FakeAPI.status(requested: true, autoOff: 0), record: nil, now: fetched)
        XCTAssertEqual(snapshot.heatUncertain, true); XCTAssertNil(snapshot.heatEndsAt)
        snapshot = LeafySnapshot(status: FakeAPI.status(requested: true, busy: true, age: 24), record: nil, now: fetched)
        XCTAssertTrue(snapshot.canControl, "an old «busy» does not lock the widget's button; the tap reads the state again")
        snapshot = LeafySnapshot(status: FakeAPI.status(busy: true, age: 1), record: nil, now: fetched)
        XCTAssertFalse(snapshot.canControl)
    }
    func testStatusAndStoredSnapshotFromBeforeTheChangeStillDecode() throws {
        let old = #"{"apiVersion":1,"deviceReachable":true,"observedAt":"2026-11-16T12:00:00.000Z","protectedSupplyVolts":13.7,"canWriteEnabled":true,"requestBusy":false,"lastCommandError":0,"heater":{"requested":true,"actualState":"unknown"},"tractionBattery":{"socPercent":92.5,"ageSeconds":26,"availability":"fresh","source":"ev_can_0x55b_bms"}}"#
        let status = try JSONDecoder().decode(LeafyClient.Status.self, from: Data(old.utf8))
        XCTAssertNil(status.observedAgeSeconds); XCTAssertNil(status.staleAfterSeconds); XCTAssertNil(status.heater.autoOffSeconds)
        XCTAssertNotNil(status.observedDate(receivedAt: Date()), "the server's timestamp has fractional seconds")
        let new = #"{"apiVersion":1,"deviceReachable":true,"observedAt":"2026-12-12T12:00:00.000Z","observedAgeSeconds":3.2,"staleAfterSeconds":45,"protectedSupplyVolts":13.7,"canWriteEnabled":true,"requestBusy":false,"lastCommandError":0,"uncertainAfterRestart":true,"supply":{"source":"usb","batteryValid":false},"heater":{"requested":true,"actualState":"unknown","autoOffSeconds":871},"tractionBattery":{"socPercent":null,"ageSeconds":null,"availability":"unavailable","source":null}}"#
        let current = try JSONDecoder().decode(LeafyClient.Status.self, from: Data(new.utf8))
        XCTAssertEqual(current.observedAgeSeconds, 3.2); XCTAssertEqual(current.staleAfterSeconds, 45); XCTAssertEqual(current.heater.autoOffSeconds, 871)
        XCTAssertEqual(current.uncertainAfterRestart, true); XCTAssertNil(status.uncertainAfterRestart)
        let stored = #"{"socPercent":92.5,"supplyVolts":13.7,"heatRequested":true,"canControl":true,"updatedAt":0}"#
        let snapshot = try JSONDecoder().decode(LeafySnapshot.self, from: Data(stored.utf8))
        XCTAssertNil(snapshot.heatUncertain); XCTAssertTrue(snapshot.heatRequested)
    }
}

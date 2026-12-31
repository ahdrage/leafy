import Foundation
import Combine

/// Leafy's own timer requests Off this long after an accepted On (firmware `control.hpp`).
let heatDuration: TimeInterval = 15 * 60

struct Connection: Codable, Equatable {
    let address: String
    let token: String
    static func validate(address: String, token: String) throws -> Connection {
        let address = address.trimmingCharacters(in: .whitespacesAndNewlines)
        let token = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: address), let host = url.host?.lowercased(),
              ["http", "https"].contains(url.scheme), url.user == nil, url.password == nil,
              url.query == nil, url.fragment == nil, url.path.isEmpty || url.path == "/",
              url.port == nil || (1...65535).contains(url.port!),
              token.count >= 32, token.count <= 512,
              token.unicodeScalars.allSatisfy({ $0.value >= 33 && $0.value <= 126 }) else {
            throw SetupError.invalid
        }
        if url.scheme == "http" {
            let parts = host.split(separator: ".", omittingEmptySubsequences: false)
            let octets = parts.compactMap { Int($0) }
            let ipv4 = parts.count == 4 && octets.count == 4 && octets.allSatisfy { (0...255).contains($0) }
            let localIP = ipv4 && (octets[0] == 10 || octets[0] == 127 ||
                (octets[0] == 192 && octets[1] == 168) ||
                (octets[0] == 172 && (16...31).contains(octets[1])))
            guard localIP || host == "localhost" || host.hasSuffix(".local") else { throw SetupError.localOnly }
        }
        return Connection(address: address.hasSuffix("/") ? String(address.dropLast()) : address, token: token)
    }
}
enum SetupError: LocalizedError {
    case invalid, localOnly
    var errorDescription: String? {
        switch self {
        case .invalid: return "Skriv inn serveradressen (uten sti) og app-nøkkelen på minst 32 tegn."
        case .localOnly: return "Bruk en privat adresse på hjemmenettet for HTTP, eller en klarert HTTPS-server."
        }
    }
}
struct CommandRecord: Codable {
    let id: UUID
    let action: String
    let issuedAt: String
    let server: String
    var outcome: String
    var message: String
    var reason: String? = nil
    var unresolved: Bool { outcome == "pending" || outcome == "unknown" }
    var failed: Bool { outcome == "rejected" || unresolved }

    /// Applies a server result that belongs to this record; anything else is treated as unreadable.
    mutating func apply(_ result: LeafyClient.CommandResult) throws {
        guard UUID(uuidString: result.commandId) == id, result.action == action,
              ["accepted", "rejected", "pending", "unknown"].contains(result.outcome) else { throw LeafyClient.Failure.unreadableResponse }
        outcome = result.outcome
        reason = result.reason
        let name = action == "on" ? "Start varme" : "Stopp varme"
        switch (result.outcome, result.reason) {
        case ("accepted", _): message = "\(name) er sendt til bilen."
        case ("rejected", "already_requested"): message = "Varme var allerede forespurt. Ingenting ble sendt, og tiden ble ikke forlenget."
        case ("rejected", "cancelled"): message = "«Start varme» ble trukket tilbake fordi du ba om «Stopp varme». Den ble ikke sendt til bilen."
        case ("rejected", "expired"), ("rejected", "no_expiry"): message = "«\(name)» ble for gammel på vei til bilen. Ingenting ble sendt."
        case ("rejected", "device_not_connected"): message = "Leafy er ikke koblet til serveren. Ingenting ble sendt."
        case ("rejected", "usb_power"): message = "Leafy går bare på USB-strøm. «Start varme» er sperret til bilen forsyner den. Ingenting ble sendt."
        case ("rejected", "supply_unknown"): message = "Leafy vet ikke hvor strømmen kommer fra. «Start varme» er sperret. Ingenting ble sendt."
        case ("rejected", "bench_mode"): message = "Leafy er i benkmodus, og CAN er sperret. Ingenting ble sendt."
        case ("rejected", _): message = "Bilen avviste «\(name)». Sjekk 12 V-spenningen, og om en annen forespørsel pågår."
        default: message = "Vet ikke om bilen fikk beskjed. Sjekk bilen. Ingenting sendes på nytt automatisk."
        }
    }
    /// One line for the widget when the command did not go through. nil when there is nothing to report.
    var shortFailure: String? {
        switch (outcome, reason) {
        case ("accepted", _), (_, "already_requested"), (_, "cancelled"): return nil
        case (_, "delivery_busy"): return "En annen forespørsel var på vei"
        case (_, "device_not_connected"): return "Bilen er ikke tilkoblet"
        case (_, "expired"), (_, "no_expiry"): return "Forespørselen ble for gammel"
        case (_, "usb_power"): return "Leafy går på USB-strøm"
        case (_, "supply_unknown"), (_, "bench_mode"): return "Start varme er sperret"
        case ("rejected", _): return "Bilen avviste forespørselen"
        default: return "Vet ikke om bilen fikk beskjed"
        }
    }
    /// Records a transport failure. A 4xx means the server refused; anything else may or may not have arrived.
    mutating func fail(_ error: Error) {
        if case LeafyClient.Failure.deliveryBusy = error {
            outcome = "rejected"; reason = "delivery_busy"
            message = "En annen forespørsel var på vei til bilen. «\(action == "on" ? "Start varme" : "Stopp varme")» ble ikke sendt. Prøv igjen."
        } else if case let LeafyClient.Failure.http(code, _) = error, (400..<500).contains(code) {
            outcome = "rejected"; message = "Forespørselen ble avvist (\(code)). Sjekk tilkoblingen og bilen før du prøver igjen."
        } else {
            outcome = "unknown"; message = "Vet ikke om bilen fikk beskjed. Sjekk bilen. Ingenting sendes på nytt automatisk."
        }
    }
    /// When Leafy's own 15-minute timer should request Off, if this record started heating.
    func heatEnd(now: Date) -> Date? {
        guard action == "on", outcome == "accepted" || unresolved,
              let issued = ISO8601DateFormatter().date(from: issuedAt) else { return nil }
        let end = issued.addingTimeInterval(heatDuration)
        return end > now ? end : nil
    }
}
extension LeafyClient.Status {
    /// When the board made this report, on the phone's clock. nil when that cannot be worked out.
    func observedDate(receivedAt: Date) -> Date? {
        // The server's own age figure needs no agreement between the phone's clock and the server's.
        if let age = observedAgeSeconds { return age.isFinite && age >= 0 ? receivedAt.addingTimeInterval(-age) : nil }
        // Older server: compare its timestamp with the phone's clock. A timestamp ahead of the phone counts as now.
        let precise = ISO8601DateFormatter(); precise.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        guard let date = precise.date(from: observedAt) ?? ISO8601DateFormatter().date(from: observedAt) else { return nil }
        return min(date, receivedAt)
    }
    /// When Leafy's own timer will ask the car for Off, from the board's countdown. The server has already
    /// taken off the time since the board's report, so the countdown runs from the moment of the fetch.
    /// nil when no countdown was sent (older firmware) or the timer has run out.
    func autoOffDate(receivedAt: Date) -> Date? {
        guard heater.requested, let seconds = heater.autoOffSeconds, seconds > 0 else { return nil }
        return receivedAt.addingTimeInterval(TimeInterval(seconds))
    }
}
/// Why a new On must not be sent right now. The app and the widget apply the same rules.
enum OnBlock: Equatable {
    case uncertain, locked, busy, stale, alreadyRequested
    var text: String {
        switch self {
        case .uncertain: return "Åpne appen og sjekk forrige forespørsel"
        case .locked: return "Varmestyring er låst"
        case .busy: return "Leafy sender allerede"
        case .stale: return "Venter på ny status fra bilen"
        case .alreadyRequested: return "Varme er allerede forespurt"
        }
    }
}
/// A status together with its age: what it still says about the car. A fetch that just succeeded
/// can carry a report that is many seconds old, so nothing here treats the fetch time as the truth.
struct StatusReading {
    let status: LeafyClient.Status
    /// Seconds since the board made the report. Infinite when unknown.
    let age: TimeInterval
    /// A sequence lasts at most 3.3 s, so an older "sequence running" report says nothing about now.
    static let busyBelievedFor: TimeInterval = 10
    /// Used when the server does not say: the relay's own limit for "the board is connected".
    static let defaultStaleAfter: TimeInterval = 45

    init(status: LeafyClient.Status, age: TimeInterval) { self.status = status; self.age = age }
    init(status: LeafyClient.Status, receivedAt: Date, now: Date) {
        let observed = status.observedDate(receivedAt: receivedAt)
        self.init(status: status, age: observed.map { max(0, now.timeIntervalSince($0)) } ?? .infinity)
    }
    var staleAfter: TimeInterval { min(max(status.staleAfterSeconds ?? Self.defaultStaleAfter, 15), 120) }
    var busy: Bool { status.requestBusy && age <= Self.busyBelievedFor }
    /// Recent enough to start heat on. Off never depends on this.
    var fresh: Bool { age <= staleAfter && !(status.requestBusy && age > Self.busyBelievedFor) }
    /// Heat is requested, but the board says its last command went wrong or its timer has run out. Or the board
    /// restarted while heat was requested: then the heater may be running with no request showing.
    var heatUncertain: Bool {
        status.uncertainAfterRestart == true ||
        status.heater.requested && (status.lastCommandError != 0 || status.heater.autoOffSeconds == 0)
    }
    /// Only a board that reads the heater state back can confirm it. Today the state is always "unknown".
    var heatConfirmed: Bool { status.heater.requested && status.heater.actualState == "on" }
    /// `extend`: the user deliberately asked to restart the timer while heat is already requested.
    func onBlock(unresolved: Bool, extend: Bool) -> OnBlock? {
        if unresolved { return .uncertain }
        if !status.canWriteEnabled { return .locked }
        if busy { return .busy }
        if !fresh { return .stale }
        if status.heater.requested && !extend { return .alreadyRequested }
        return nil
    }
}
/// Non-secret summary shared with the widget through the app group.
struct LeafySnapshot: Codable, Equatable {
    var socPercent: Double?
    var supplyVolts: Double?
    var heatRequested: Bool
    var heatEndsAt: Date?
    var canControl: Bool
    /// When the board made the report, not when the phone fetched it.
    var updatedAt: Date
    var message: String?
    var messageAt: Date?
    /// The board cannot say whether the heater is off: a failed command, an elapsed timer, or a restart while
    /// heat was requested. Can be true without `heatRequested`. nil in older snapshots.
    var heatUncertain: Bool?

    init(socPercent: Double? = nil, supplyVolts: Double? = nil, heatRequested: Bool = false, heatEndsAt: Date? = nil,
         canControl: Bool = false, updatedAt: Date, message: String? = nil, messageAt: Date? = nil) {
        self.socPercent = socPercent; self.supplyVolts = supplyVolts; self.heatRequested = heatRequested
        self.heatEndsAt = heatEndsAt; self.canControl = canControl; self.updatedAt = updatedAt
        self.message = message; self.messageAt = messageAt
    }
    /// `now` is the moment the status was fetched.
    init(status: LeafyClient.Status, record: CommandRecord?, now: Date) {
        let reading = StatusReading(status: status, receivedAt: now, now: now)
        // The board's own countdown when it sends one; otherwise the old estimate from the command's time.
        let end = status.heater.autoOffSeconds != nil ? status.autoOffDate(receivedAt: now) : record?.heatEnd(now: now)
        self.init(socPercent: status.tractionBattery.socPercent, supplyVolts: status.protectedSupplyVolts,
                  heatRequested: status.heater.requested,
                  heatEndsAt: status.heater.requested ? end : nil,
                  canControl: status.canWriteEnabled && !reading.busy,
                  updatedAt: status.observedDate(receivedAt: now) ?? now)
        heatUncertain = reading.heatUncertain
    }
}
/// Why the latest status read failed.
enum ConnectionProblem: Equatable {
    case notOnWiFi, offline, serverDown, carUnreachable, tokenRejected
}
/// What the big button shows.
enum HeatPhase: Equatable {
    case setup, loading, idle, sending(LeafyClient.Action)
    /// Leafy has asked the car for heat. Not a statement that the heater runs.
    case requested(endsAt: Date?)
    /// The heater may be running and the board cannot vouch for it (`heatUncertain`). The big button is Off.
    case uncertain(endsAt: Date?)
    /// The server answers, but the board's last report is too old to start heat on. Off stays available.
    case stale
    case failed, away, locked
}
struct FailureText: Equatable {
    let title: String
    let detail: String
}
enum RetryOutcome { case done, needsConfirmation }

protocol LeafyAPI: AnyObject {
    func status() async throws -> LeafyClient.Status
    func send(_ command: LeafyClient.Command, id: UUID) async throws -> LeafyClient.CommandResult
    func commandResult(id: UUID) async throws -> LeafyClient.CommandResult
    func close()
}
extension LeafyClient: LeafyAPI {}
protocol LeafyStore {
    func connection() throws -> Connection?
    func save(connection: Connection) throws
    func forgetConnection() throws
    func record() throws -> CommandRecord?
    func save(record: CommandRecord) throws
}
@MainActor final class LeafyModel: ObservableObject {
    @Published private(set) var connection: Connection?
    @Published private(set) var status: LeafyClient.Status?
    /// Last good reading, kept for display only. Commands always require a fresh `status`.
    @Published private(set) var lastKnown: LeafyClient.Status?
    @Published private(set) var lastUpdate: Date?
    @Published private(set) var problem: ConnectionProblem?
    @Published private(set) var latestCommand: CommandRecord?
    @Published private(set) var message = ""
    @Published private(set) var connecting = false
    @Published private(set) var refreshing = false
    @Published private(set) var sending = false
    @Published private(set) var checkingCommand = false
    /// False when the phone has no Wi-Fi/wired path (for example on mobile data only).
    @Published var onWiFi = true
    /// An HTTPS server on the internet (relay mode) rather than a server on the home network.
    var isRemote: Bool { connection?.address.lowercased().hasPrefix("https://") == true }
    /// Called after every good reading so the widget can show the same data.
    var publish: ((LeafySnapshot) -> Void)?
    private let store: LeafyStore
    private let now: () -> Date
    private let makeClient: (Connection) throws -> LeafyAPI
    private var client: LeafyAPI?
    private var receivedAt: Date?
    /// The last successful fetch, kept after `status` is cleared so shown ages keep counting from it.
    private var lastFetch: Date?
    /// When the board made the report in `status`, on this phone's clock.
    private var observedAt: Date?
    private var generation = 0
    private var persistenceFailed = false
    /// The server answered within the last 15 s (the app asks every 5 s). Says nothing about the report's age.
    var isOnline: Bool { status != nil && receivedAt.map { now().timeIntervalSince($0) < 15 } == true }
    /// Seconds since the board made the report now shown.
    var observedAge: TimeInterval? { observedAt.map { max(0, now().timeIntervalSince($0)) } }
    private var reading: StatusReading? {
        status.map { StatusReading(status: $0, age: observedAge ?? .infinity) }
    }
    /// The board's report is recent enough to start heat on (the server's limit, 45 s through the relay).
    var statusFresh: Bool { isOnline && reading?.fresh == true }
    /// Off needs only a working path to the server and an unlocked board: not a fresh or idle status.
    var canHeatOff: Bool { isOnline && status?.canWriteEnabled == true && !sending && !connecting && !persistenceFailed }
    var canHeatOn: Bool {
        guard canHeatOff, let reading else { return false }
        return reading.onBlock(unresolved: latestCommand?.unresolved == true, extend: false) == nil
    }
    /// A deliberate new On while heat is already requested. Needs a server that knows `extend`.
    var canExtend: Bool {
        guard canHeatOff, let reading, reading.status.heater.requested, reading.status.observedAgeSeconds != nil else { return false }
        return reading.onBlock(unresolved: latestCommand?.unresolved == true, extend: true) == nil
    }
    var heatConfirmed: Bool { reading?.heatConfirmed == true }
    /// Off as a second control while the big button shows something else.
    var offersStop: Bool {
        guard canHeatOff else { return false }
        switch phase {
        case .sending(let action): return action == .on
        case .stale, .failed: return true
        default: return false
        }
    }
    var display: LeafyClient.Status? { status ?? lastKnown }
    var batteryText: String {
        guard let value = display?.tractionBattery.socPercent else { return "—" }
        return "\(Int(value)) %"
    }
    var supplyText: String {
        guard let volts = display?.protectedSupplyVolts else { return "—" }
        return volts.formatted(.number.precision(.fractionLength(1)).locale(Locale(identifier: "nb_NO"))) + " V"
    }
    var batteryStale: Bool {
        guard let battery = display?.tractionBattery, let seconds = battery.ageSeconds else { return false }
        return !isOnline || battery.availability == "stale" || seconds + elapsed > 120
    }
    var batteryDetail: String {
        guard let battery = display?.tractionBattery else { return "Koble til for å lese batteriet" }
        guard let seconds = battery.ageSeconds, battery.socPercent != nil else {
            return battery.availability == "unsupported" ? "Denne fastvaren sender ikke batteriprosent" : "Venter på en måling fra bilen"
        }
        let age = seconds + elapsed
        return (batteryStale ? "Sist kjente · " : "Oppdatert · ") + Self.ago(age)
    }
    private var elapsed: Int { max(0, Int(now().timeIntervalSince(receivedAt ?? lastFetch ?? now()))) }
    static func ago(_ seconds: Int) -> String {
        if seconds < 10 { return "nå nettopp" }
        if seconds < 60 { return "\(seconds) s siden" }
        if seconds < 3600 { return "\(seconds / 60) min siden" }
        return "\(seconds / 3600) t siden"
    }
    /// When Leafy's own timer will ask the car for Off: an attempt, not a confirmed stop.
    var heatEndsAt: Date? {
        guard let status, status.heater.requested else { return nil }
        // The board's own countdown when it sends one; otherwise the old estimate from the command's time.
        guard status.heater.autoOffSeconds != nil else { return latestCommand?.heatEnd(now: now()) }
        guard let receivedAt, let end = status.autoOffDate(receivedAt: receivedAt), end > now() else { return nil }
        return end
    }
    private var latestAction: LeafyClient.Action { LeafyClient.Action(rawValue: latestCommand?.action ?? "on") ?? .on }
    /// A command that did not go through and does not match what the car now reports.
    private var commandFailed: Bool {
        guard let record = latestCommand, record.failed else { return false }
        // Nothing was sent and heat was already requested: the screen shows that request instead.
        // A withdrawn On is what the user asked for with Off.
        if record.reason == "already_requested" || record.reason == "cancelled" { return false }
        if record.unresolved, let requested = status?.heater.requested { return requested != (record.action == "on") }
        return true
    }
    var phase: HeatPhase {
        guard connection != nil else { return .setup }
        if sending { return .sending(latestAction) }
        if let status, let reading, isOnline {
            if reading.busy { return .sending(latestAction) }
            if commandFailed { return .failed }
            if !status.canWriteEnabled { return .locked }
            if !reading.fresh { return .stale }
            if reading.heatUncertain { return .uncertain(endsAt: heatEndsAt) }
            return status.heater.requested ? .requested(endsAt: heatEndsAt) : .idle
        }
        switch problem {
        case .notOnWiFi: return .away
        case .some: return .failed
        case nil: return .loading
        }
    }
    var failure: FailureText? {
        guard phase == .failed else { return nil }
        if let problem, !isOnline {
            switch problem {
            case .serverDown, .notOnWiFi:
                return .init(title: "Fikk ikke kontakt med bilen", detail: isRemote ?
                    "Serveren svarer ikke. Prøv igjen om litt." : "Sjekk at hjemmeserveren kjører, og prøv igjen.")
            case .offline:
                return .init(title: "Ingen internett", detail: "Sjekk at telefonen er på nett, og prøv igjen.")
            case .carUnreachable:
                return .init(title: "Fikk ikke kontakt med bilen", detail: isRemote ?
                    "Leafy er ikke koblet til serveren. Sjekk at bilen har strøm og Wi-Fi." :
                    "Hjemmeserveren når ikke Leafy. Sjekk at bilen har strøm og Wi-Fi.")
            case .tokenRejected:
                return .init(title: "App-nøkkelen ble ikke godtatt", detail: "Åpne innstillinger og koble til på nytt.")
            }
        }
        guard let record = latestCommand else { return nil }
        if record.reason == "device_not_connected" {
            return .init(title: "Fikk ikke kontakt med bilen", detail: "Leafy er ikke koblet til serveren akkurat nå. Ingenting ble sendt.")
        }
        if record.reason == "expired" {
            return .init(title: "Forespørselen ble for gammel", detail: "Den brukte for lang tid på vei til bilen. Ingenting ble sendt. Prøv igjen.")
        }
        if record.reason == "no_expiry" {
            return .init(title: "Serveren må oppdateres", detail: "Leafy tar ikke imot «Start varme» fra denne serverversjonen. Ingenting ble sendt.")
        }
        if record.reason == "usb_power" {
            return .init(title: "Leafy går på USB-strøm", detail: "«Start varme» er sperret til bilen forsyner Leafy. Ingenting ble sendt.")
        }
        if record.reason == "supply_unknown" {
            return .init(title: "Start varme er sperret", detail: "Leafy vet ikke hvor strømmen kommer fra. Ingenting ble sendt.")
        }
        if record.reason == "bench_mode" {
            return .init(title: "Start varme er sperret", detail: "Leafy er i benkmodus, og CAN er sperret. Ingenting ble sendt.")
        }
        if record.reason == "delivery_busy" {
            return .init(title: "En annen forespørsel var på vei", detail: "«\(record.action == "on" ? "Start varme" : "Stopp varme")» ble ikke sendt til bilen. Prøv igjen.")
        }
        if record.reason == "send_failed" {
            return .init(title: "Leafy fikk ikke sendt til bilen", detail: "Sjekk bilen, eller prøv igjen.")
        }
        if record.outcome == "rejected" {
            return .init(title: "Bilen avviste forespørselen", detail: "Sjekk 12 V-spenningen i bilen, og prøv igjen.")
        }
        return .init(title: "Vet ikke om bilen fikk beskjed", detail: "Sjekk bilen, eller prøv igjen.")
    }
    /// What to say when the board cannot vouch for the heater.
    var uncertainty: FailureText? {
        guard case .uncertain = phase, let status else { return nil }
        if status.uncertainAfterRestart == true {
            return .init(title: "Usikkert om varmen er på",
                         detail: "Leafy startet på nytt mens varme var forespurt. Trykk Stopp varme, eller sjekk bilen.")
        }
        if status.heater.autoOffSeconds == 0 {
            return .init(title: "Usikkert om varmen er slått av",
                         detail: "Tiden er ute, men Leafy har ikke fått slått av. Trykk Stopp varme, eller sjekk bilen.")
        }
        return .init(title: "Usikkert om varmen er på",
                     detail: "Leafy meldte en feil da forespørselen ble sendt (kode \(status.lastCommandError)). Sjekk bilen, eller trykk Stopp varme.")
    }
    init(store: LeafyStore, now: @escaping () -> Date = Date.init,
         makeClient: @escaping (Connection) throws -> LeafyAPI) {
        self.store = store; self.now = now; self.makeClient = makeClient
        do {
            if let saved = try store.connection() {
                let valid = try Connection.validate(address: saved.address, token: saved.token)
                connection = valid; client = try makeClient(valid)
                let record = try store.record()
                latestCommand = record?.server == valid.address ? record : nil
            }
        } catch { message = "Fant ikke den lagrede tilkoblingen. Lås opp telefonen og koble til på nytt." }
    }
    func connect(address: String, token: String) async {
        guard !connecting && !sending else { return }
        connecting = true; defer { connecting = false }
        var candidate: LeafyAPI?
        do {
            let valid = try Connection.validate(address: address, token: token)
            candidate = try makeClient(valid)
            let sample = try await candidate!.status()
            try validate(sample)
            let record = try store.record()
            try store.save(connection: valid)
            generation += 1; client?.close(); client = candidate; connection = valid
            latestCommand = record?.server == valid.address ? record : nil
            persistenceFailed = false; message = ""
            received(sample)
        } catch { candidate?.close(); message = describe(error) }
    }
    func refresh() async {
        guard !refreshing, !connecting, let client else { return }
        let version = generation
        refreshing = true; defer { refreshing = false }
        do {
            let sample = try await client.status(); try validate(sample)
            guard version == generation, !Task.isCancelled else { return }
            reloadRecord()
            received(sample)
            if !persistenceFailed { message = "" }
        } catch {
            guard version == generation else { return }
            status = nil; receivedAt = nil; observedAt = nil; problem = classify(error); message = describe(error)
        }
    }
    /// `extend`: a deliberate On while heat is already requested, which restarts Leafy's 15-minute timer.
    func send(_ action: LeafyClient.Action, extend: Bool = false) async {
        let extend = extend && action == .on
        guard action == .on ? (extend ? canExtend : canHeatOn) : canHeatOff, let connection, let client else { return }
        let intent = LeafyClient.Command(action, extend: extend)
        var record = CommandRecord(id: UUID(), action: action.rawValue, issuedAt: intent.issuedAt,
            server: connection.address, outcome: "pending", message: "Sender forespørsel …")
        do { try store.save(record: record) }
        catch { persistenceFailed = true; message = "Klarte ikke å lagre forespørselen trygt. Ingenting ble sendt. Koble til på nytt for å prøve igjen."; return }
        latestCommand = record; sending = true; defer { sending = false }
        do {
            let result = try await client.send(intent, id: record.id)
            try record.apply(result)
        } catch { record.fail(error) }
        persistResult(record)
        await refresh()
    }
    func checkCommand() async {
        guard !sending, !checkingCommand, var record = latestCommand, record.unresolved, let client else { return }
        checkingCommand = true; defer { checkingCommand = false }
        let version = generation
        do {
            let result = try await client.commandResult(id: record.id)
            guard version == generation else { return }
            try record.apply(result); persistResult(record)
        } catch {
            guard version == generation else { return }
            message = "Fikk ikke bekreftet forespørselen. Sjekk bilen; ingenting ble sendt på nytt."
        }
    }
    /// The big button's "Prøv igjen". Never resends an uncertain command without the user's confirmation.
    func retry() async -> RetryOutcome {
        guard isOnline else { await refresh(); return .done }
        guard let record = latestCommand, record.failed,
              let action = LeafyClient.Action(rawValue: record.action) else { return .done }
        if record.unresolved {
            await checkCommand()
            if latestCommand?.unresolved == true { return .needsConfirmation }
            if latestCommand?.outcome == "accepted" { await refresh(); return .done }
        }
        await send(action)
        return .done
    }
    /// After the user confirms they want to send again despite an uncertain result.
    func resendUncertain() async {
        guard let record = latestCommand, record.unresolved,
              let action = LeafyClient.Action(rawValue: record.action) else { return }
        acknowledgeOutcome()
        await send(action)
    }
    func acknowledgeOutcome() {
        guard !sending, !checkingCommand, var record = latestCommand, record.failed else { return }
        record.outcome = "reviewed"; record.message = "Du har markert utfallet som sjekket. Ingen ny forespørsel ble sendt."
        persistResult(record)
    }
    func suspend() { generation += 1; status = nil; receivedAt = nil; observedAt = nil }
    func forget() {
        guard !sending, !connecting, !checkingCommand else { return }
        do {
            try store.forgetConnection(); generation += 1; client?.close(); client = nil
            connection = nil; status = nil; lastKnown = nil; lastUpdate = nil; lastFetch = nil; problem = nil
            receivedAt = nil; observedAt = nil; latestCommand = nil; message = ""
        } catch { message = "Klarte ikke å fjerne den lagrede tilkoblingen. Prøv igjen." }
    }
    private func received(_ sample: LeafyClient.Status) {
        let at = now()
        status = sample; lastKnown = sample; receivedAt = at; lastFetch = at; problem = nil
        // The report can be older than the fetch (the relay hands out the board's last report).
        observedAt = sample.observedDate(receivedAt: at)
        lastUpdate = observedAt ?? at
        publish?(LeafySnapshot(status: sample, record: latestCommand, now: at))
    }
    /// Picks up a command the widget sent while the app was in the background.
    private func reloadRecord() {
        guard !sending, !checkingCommand, let connection,
              let saved = try? store.record(), saved.server == connection.address,
              saved.id != latestCommand?.id || saved.outcome != latestCommand?.outcome else { return }
        latestCommand = saved
    }
    private func persistResult(_ record: CommandRecord) {
        latestCommand = record
        do { try store.save(record: record) }
        catch { persistenceFailed = true; message = "Klarte ikke å lagre resultatet. Sjekk bilen før du kobler til på nytt." }
    }
    private func validate(_ sample: LeafyClient.Status) throws {
        let battery = sample.tractionBattery
        guard sample.apiVersion == 1, sample.deviceReachable,
              ["fresh", "stale", "unavailable", "unsupported"].contains(battery.availability),
              battery.socPercent.map({ $0.isFinite && (0...100).contains($0) }) ?? true,
              battery.ageSeconds.map({ $0 >= 0 && $0 < 315360000 }) ?? true,
              (battery.socPercent == nil) == (battery.ageSeconds == nil),
              sample.protectedSupplyVolts.map({ $0.isFinite && (0...100).contains($0) }) ?? true else {
            throw LeafyClient.Failure.unreadableResponse
        }
    }
    private func classify(_ error: Error) -> ConnectionProblem {
        if case LeafyClient.Failure.http(401, _) = error { return .tokenRejected }
        // Any 5xx means the server answered but could not read the board (503 unreachable, 502 bad reply).
        if case let LeafyClient.Failure.http(code, _) = error, code >= 500 { return .carUnreachable }
        if let error = error as? URLError {
            if !isRemote, !onWiFi { return .notOnWiFi }
            if [.notConnectedToInternet, .dataNotAllowed, .internationalRoamingOff].contains(error.code) { return .offline }
        }
        return .serverDown
    }
    private func describe(_ error: Error) -> String {
        if let error = error as? SetupError { return error.localizedDescription }
        if case LeafyClient.Failure.http(401, _) = error { return "App-nøkkelen ble ikke godtatt. Sjekk app-nøkkelen på serveren." }
        if case let LeafyClient.Failure.http(code, _) = error, code >= 500 { return "Serveren når ikke Leafy. Sjekk at bilen har strøm og Wi-Fi." }
        return "Fikk ikke kontakt. Sjekk serveradressen og nettet. For en server hjemme: hjemme-Wi-Fi og tilgang til lokalt nettverk."
    }
}

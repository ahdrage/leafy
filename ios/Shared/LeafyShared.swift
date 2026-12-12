import SwiftUI
import WidgetKit

/// Colours and formatting shared by the app and the widget.
enum Theme {
    static let green = Color(red: 0.12, green: 0.42, blue: 0.27)
    static let leaf = Color(red: 0.12, green: 0.36, blue: 0.24)
    static let orange = Color(red: 0.93, green: 0.40, blue: 0.16)
    static let orangeLight = Color(red: 0.98, green: 0.60, blue: 0.36)
    static let peach = Color(red: 1.0, green: 0.95, blue: 0.92)
    static let warn = Color(red: 0.72, green: 0.42, blue: 0.0)
    static let warnBackground = Color(red: 1.0, green: 0.93, blue: 0.78)
    static let error = Color(red: 0.75, green: 0.16, blue: 0.10)
    static let errorBackground = Color(red: 0.99, green: 0.91, blue: 0.89)
    static let background = Color(uiColor: .systemGroupedBackground)
    static let card = Color(uiColor: .secondarySystemGroupedBackground)
    static let locale = Locale(identifier: "nb_NO")

    static func clock(_ date: Date) -> String {
        date.formatted(Date.FormatStyle(date: .omitted, time: .shortened).locale(locale))
    }
    static func volts(_ value: Double?) -> String {
        guard let value else { return "—" }
        return value.formatted(.number.precision(.fractionLength(1)).locale(locale)) + " V"
    }
    static func percent(_ value: Double?) -> String {
        value.map { "\(Int($0))" } ?? "—"
    }
}

/// Thin battery-level bar under the car icon.
struct BatteryBar: View {
    let fraction: Double
    let color: Color
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(color.opacity(0.18))
                Capsule().fill(color).frame(width: geo.size.width * max(0, min(1, fraction)))
            }
        }
    }
}

/// Last known status for the widget. Holds no credentials; kept in the shared keychain group.
enum SnapshotStore {
    static func load() -> LeafySnapshot? { KeychainStore().snapshot() }
    /// Saves and asks WidgetKit to redraw when something the widget shows has changed.
    static func save(_ snapshot: LeafySnapshot) {
        let previous = load()
        KeychainStore().save(snapshot: snapshot)
        let changed = previous.map {
            $0.socPercent.map(Int.init) != snapshot.socPercent.map(Int.init) || $0.heatRequested != snapshot.heatRequested ||
            endMoved($0.heatEndsAt, snapshot.heatEndsAt) || $0.canControl != snapshot.canControl ||
            ($0.heatUncertain ?? false) != (snapshot.heatUncertain ?? false) ||
            $0.message != snapshot.message || snapshot.updatedAt.timeIntervalSince($0.updatedAt) > 600
        } ?? true
        if changed { WidgetCenter.shared.reloadAllTimelines() }
    }
    /// The end time now comes from the board's countdown and moves a second or two between readings.
    /// Only a real change is worth a widget redraw.
    private static func endMoved(_ old: Date?, _ new: Date?) -> Bool {
        guard let old, let new else { return (old == nil) != (new == nil) }
        return abs(old.timeIntervalSince(new)) > 20
    }
}

/// Reads status and sends commands from the widget, using the same Keychain connection as the app.
enum WidgetLink {
    enum Problem: Error {
        case notConnected, locked, blocked(OnBlock)
        var text: String {
            switch self {
            case .notConnected: return "Åpne appen og koble til"
            case .locked: return OnBlock.locked.text
            case .blocked(let block): return block.text
            }
        }
    }
    private static func client() throws -> (Connection, LeafyClient) {
        guard let saved = try KeychainStore().connection() else { throw Problem.notConnected }
        let connection = try Connection.validate(address: saved.address, token: saved.token)
        guard let url = URL(string: connection.address) else { throw Problem.notConnected }
        return (connection, try LeafyClient(baseURL: url, apiToken: connection.token))
    }
    /// A fresh reading when the server answers, otherwise the last saved one.
    static func current() async -> (snapshot: LeafySnapshot?, live: Bool) {
        do {
            let (connection, client) = try client()
            defer { client.close() }
            let status = try await client.status()
            let record = try? KeychainStore().record()
            var snapshot = LeafySnapshot(status: status, record: record?.server == connection.address ? record : nil, now: Date())
            if let old = SnapshotStore.load(), let at = old.messageAt, Date().timeIntervalSince(at) < 600 {
                snapshot.message = old.message; snapshot.messageAt = at
            }
            SnapshotStore.save(snapshot)
            return (snapshot, true)
        } catch {
            return (SnapshotStore.load(), false)
        }
    }
    /// Same safety rules as the app: journal before sending, never resend an uncertain command.
    /// The widget's own picture can be many minutes old, so the state is always read again first.
    /// On is refused when heat is already requested: a tap on an old "Start varme" must not restart
    /// Leafy's 15-minute timer. Extending a session is done in the app. Off needs only an unlocked board.
    static func send(_ action: LeafyClient.Action) async {
        let store = KeychainStore()
        var snapshot = SnapshotStore.load() ?? LeafySnapshot(updatedAt: Date())
        do {
            let (connection, client) = try client()
            defer { client.close() }
            let saved = try store.record()
            let last = saved?.server == connection.address ? saved : nil
            if action == .on, last?.unresolved == true { throw Problem.blocked(.uncertain) }
            let status = try await client.status()
            let fetched = Date()
            if action == .on, let block = StatusReading(status: status, receivedAt: fetched, now: fetched)
                .onBlock(unresolved: false, extend: false) {
                // Show what is true now. With heat already requested that is the request and its Stop button.
                snapshot = LeafySnapshot(status: status, record: last, now: fetched)
                if block == .alreadyRequested { SnapshotStore.save(snapshot); return }
                throw Problem.blocked(block)
            }
            guard status.canWriteEnabled else { throw Problem.locked }
            let intent = LeafyClient.Command(action)
            var record = CommandRecord(id: UUID(), action: action.rawValue, issuedAt: intent.issuedAt,
                                       server: connection.address, outcome: "pending", message: "Sender forespørsel …")
            try store.save(record: record)
            do { try record.apply(try await client.send(intent, id: record.id)) } catch { record.fail(error) }
            try? store.save(record: record)
            snapshot = LeafySnapshot(status: status, record: record, now: Date())
            if record.outcome == "accepted" {
                snapshot.heatRequested = action == .on
                snapshot.heatEndsAt = action == .on ? record.heatEnd(now: Date()) : nil
                snapshot.heatUncertain = false
                snapshot.message = nil
            } else if record.reason == "already_requested" {
                // The server refused because heat was requested in the meantime. Nothing was sent.
                snapshot.heatRequested = true; snapshot.message = nil
            } else {
                snapshot.message = record.shortFailure; snapshot.messageAt = Date()
            }
        } catch let problem as Problem {
            snapshot.message = problem.text; snapshot.messageAt = Date()
        } catch {
            snapshot.message = "Fikk ikke kontakt med bilen"; snapshot.messageAt = Date()
        }
        SnapshotStore.save(snapshot)
    }
}

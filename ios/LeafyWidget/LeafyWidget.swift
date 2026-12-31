import SwiftUI
import WidgetKit

@main struct LeafyWidgetBundle: WidgetBundle {
    var body: some Widget { LeafyWidget() }
}

struct LeafyWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "LeafyWidget", provider: Provider()) { entry in
            LeafyWidgetView(entry: entry)
                .containerBackground(Theme.card, for: .widget)
                .environment(\.locale, Theme.locale)
        }
        .configurationDisplayName("Leafy")
        .description("Batteriet i bilen. Større størrelser kan også starte og stoppe varmen.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
    }
}

struct Entry: TimelineEntry {
    let date: Date
    let snapshot: LeafySnapshot?
    let live: Bool

    /// Leafy has asked the car for heat and its timer has not run out. Not a statement that the heater runs.
    var heating: Bool {
        guard let snapshot, snapshot.heatRequested else { return false }
        return snapshot.heatEndsAt.map { $0 > date } ?? true
    }
    /// The board cannot say whether the heater is off, for example after a restart. May be true with no request.
    var uncertain: Bool { snapshot?.heatUncertain == true }
    /// The button sends Off.
    var stops: Bool { heating || uncertain }
    /// A widget message is only worth showing for ten minutes.
    var message: String? {
        guard let snapshot, let text = snapshot.message, let at = snapshot.messageAt,
              date.timeIntervalSince(at) < 600 else { return nil }
        return text
    }
    static let preview = Entry(date: .now, snapshot: LeafySnapshot(socPercent: 92.5, supplyVolts: 13.7, canControl: true, updatedAt: .now), live: true)
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> Entry { .preview }
    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        if context.isPreview { completion(.preview); return }
        completion(Entry(date: .now, snapshot: SnapshotStore.load(), live: false))
    }
    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        Task {
            let (snapshot, live) = await WidgetLink.current()
            let now = Date()
            var entries = [Entry(date: now, snapshot: snapshot, live: live)]
            // Redraw when Leafy's timer ends, so the widget stops showing the request.
            if let end = snapshot?.heatEndsAt, end > now {
                entries.append(Entry(date: end, snapshot: snapshot, live: live))
            }
            let next = min(now.addingTimeInterval(15 * 60), snapshot?.heatEndsAt.map { $0.addingTimeInterval(30) } ?? .distantFuture)
            completion(Timeline(entries: entries, policy: .after(next)))
        }
    }
}

struct LeafyWidgetView: View {
    let entry: Entry
    @Environment(\.widgetFamily) private var family

    var body: some View {
        switch family {
        case .systemSmall: small
        case .systemLarge: large
        default: medium
        }
    }

    private var soc: Double? { entry.snapshot?.socPercent }
    private var updated: String {
        guard let at = entry.snapshot?.updatedAt else { return "Ingen data ennå" }
        return "Oppdatert \(Theme.clock(at))"
    }

    private var brand: some View {
        HStack(spacing: 4) {
            Image(systemName: "leaf.fill").foregroundStyle(Theme.leaf)
            Text("Leafy").fontWeight(.bold)
        }
        .font(.caption)
    }

    private func percent(size: CGFloat) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 1) {
            Text(Theme.percent(soc)).font(.system(size: size, weight: .semibold, design: .rounded))
                .minimumScaleFactor(0.6)
            if soc != nil { Text("%").font(.system(size: size * 0.45, weight: .semibold)).foregroundStyle(.secondary) }
        }
    }

    private var car: some View {
        VStack(alignment: .leading, spacing: 5) {
            Image(systemName: "car.side.fill").font(.system(size: 24)).foregroundStyle(Theme.green)
            BatteryBar(fraction: (soc ?? 0) / 100, color: Theme.green).frame(width: 44, height: 4)
        }
    }

    @ViewBuilder private var heatLine: some View {
        if let message = entry.message {
            Label(message, systemImage: "exclamationmark.triangle.fill")
                .font(.caption2.weight(.medium)).foregroundStyle(Theme.error).lineLimit(2)
        } else if entry.uncertain {
            Label("Usikker varmestatus", systemImage: "questionmark.circle.fill")
                .font(.caption2.weight(.semibold)).foregroundStyle(Theme.warn).lineLimit(2)
        } else if entry.heating {
            // A request, not a confirmed state: the board cannot read the heater back.
            Label(entry.snapshot?.heatEndsAt.map { "Forespurt til \(Theme.clock($0))" } ?? "Varme forespurt", systemImage: "heat.waves")
                .font(.caption2.weight(.semibold)).foregroundStyle(Theme.orange)
        } else {
            Text(updated).font(.caption2).foregroundStyle(.secondary)
        }
    }

    private var small: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack { brand; Spacer(); if entry.heating { Image(systemName: "heat.waves").font(.caption).foregroundStyle(Theme.orange) } }
            Spacer(minLength: 4)
            percent(size: 38)
            (Text("12 V ").foregroundStyle(.secondary) + Text(Theme.volts(entry.snapshot?.supplyVolts)).bold())
                .font(.caption2)
            Spacer(minLength: 6)
            HStack(alignment: .bottom) {
                car
                Spacer()
            }
            heatLine.padding(.top, 6)
        }
    }

    private var medium: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 0) {
                brand
                Spacer(minLength: 4)
                percent(size: 36)
                (Text("12 V-batteri ").foregroundStyle(.secondary) + Text(Theme.volts(entry.snapshot?.supplyVolts)).bold())
                    .font(.caption2)
                Spacer(minLength: 4)
                heatLine
            }
            Spacer(minLength: 0)
            HeatCircle(entry: entry, size: 112)
        }
    }

    private var large: some View {
        VStack(alignment: .leading, spacing: 0) {
            brand
            HStack(alignment: .bottom) {
                VStack(alignment: .leading, spacing: 2) {
                    percent(size: 48)
                    (Text("12 V-batteri ").foregroundStyle(.secondary) + Text(Theme.volts(entry.snapshot?.supplyVolts)).bold())
                        .font(.caption)
                }
                Spacer()
                car
            }
            .padding(.top, 10)
            Spacer(minLength: 8)
            HStack { Spacer(); HeatCircle(entry: entry, size: 150); Spacer() }
            Spacer(minLength: 8)
            HStack { Spacer(); heatLine; Spacer() }
        }
    }
}

/// The interactive heat button. Runs `HeatIntent` in the widget without opening the app.
private struct HeatCircle: View {
    let entry: Entry
    let size: CGFloat
    private var enabled: Bool { entry.snapshot != nil && (entry.stops || entry.snapshot?.canControl == true) }

    var body: some View {
        Button(intent: HeatIntent(turnOn: !entry.stops)) {
            ZStack {
                if entry.heating {
                    Circle().stroke(Theme.orange.opacity(0.25), lineWidth: 4).frame(width: size + 14, height: size + 14)
                    Circle().fill(LinearGradient(colors: [Theme.orangeLight, Theme.orange], startPoint: .topLeading, endPoint: .bottomTrailing))
                } else if entry.uncertain {
                    Circle().fill(Theme.warnBackground)
                } else {
                    Circle().fill(enabled ? Theme.background : Color.secondary.opacity(0.1))
                }
                VStack(spacing: size > 130 ? 8 : 5) {
                    Image(systemName: entry.stops ? "stop.fill" : "heat.waves")
                        .font(.system(size: size > 130 ? 24 : 18, weight: .semibold))
                        .foregroundStyle(entry.stops ? Color(white: 0.1) : enabled ? Theme.orange : .secondary)
                    Text(entry.stops ? "Stopp varme" : "Start varme")
                        .font(size > 130 ? .headline : .caption.weight(.semibold))
                        .foregroundStyle(entry.stops ? Color(white: 0.1) : enabled ? .primary : .secondary)
                }
            }
            .frame(width: size, height: size)
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
    }
}

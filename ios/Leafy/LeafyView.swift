import SwiftUI

struct LeafyView: View {
    @ObservedObject var model: LeafyModel
    @Environment(\.scenePhase) private var scenePhase
    @State private var settings = false
    @State private var confirmResend = false

    var body: some View {
        Group {
            if model.connection == nil { ConnectionView(model: model) }
            else { home }
        }
        .background(Theme.background.ignoresSafeArea())
        .environment(\.locale, Theme.locale)
        .task(id: scenePhase) {
            guard scenePhase == .active, model.connection != nil else { return }
            while !Task.isCancelled {
                await model.refresh()
                do { try await Task.sleep(for: .seconds(5)) } catch { break }
            }
        }
        .onChange(of: scenePhase) { _, value in if value != .active { model.suspend() } }
    }

    private var home: some View {
        TimelineView(.periodic(from: .now, by: 1)) { context in
            VStack(spacing: 0) {
                header
                Spacer(minLength: 24)
                HeatButton(phase: model.phase, now: context.date) { tapped() }
                below(now: context.date)
                    .frame(minHeight: 120, alignment: .top)
                    .padding(.top, 28)
                Spacer(minLength: 24)
                BatteryCard(model: model)
            }
            .padding(.horizontal, 20).padding(.top, 8).padding(.bottom, 12)
            .frame(maxWidth: 520).frame(maxWidth: .infinity)
        }
        .sheet(isPresented: $settings) { SettingsView(model: model, close: { settings = false }) }
        .alert("Sende på nytt?", isPresented: $confirmResend) {
            Button("Avbryt", role: .cancel) {}
            Button("Send på nytt") { Task { await model.resendUncertain() } }
        } message: { Text("Vi vet ikke om forrige forespørsel kom fram til bilen. Sjekk gjerne bilen først.") }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 6) {
                Image(systemName: "leaf.fill").foregroundStyle(Theme.leaf).font(.title3)
                Text("Leafy").font(.title2.weight(.bold))
                Spacer()
                Button { settings = true } label: {
                    Image(systemName: "gearshape").font(.body.weight(.medium))
                        .frame(width: 38, height: 38).background(Theme.card, in: Circle())
                }
                .tint(.primary).accessibilityLabel("Innstillinger").accessibilityIdentifier("settings")
            }
            StatusPill(model: model)
        }
    }

    /// The text under the big button, and Off as a second control whenever the big button cannot send it.
    private func below(now: Date) -> some View {
        VStack(spacing: 14) {
            info(now: now)
            if model.offersStop {
                Button { Task { await model.send(.off) } } label: {
                    Label("Stopp varme", systemImage: "stop.fill").font(.footnote.weight(.semibold))
                        .padding(.horizontal, 16).padding(.vertical, 9)
                        .background(Theme.card, in: Capsule())
                }
                .tint(.primary).accessibilityIdentifier("stopHeat")
            }
        }
    }

    private func notice(_ text: FailureText, extra: String? = nil, color: Color, background: Color, id: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle").font(.footnote.weight(.semibold))
            VStack(alignment: .leading, spacing: 2) {
                Text(text.title).font(.footnote.weight(.semibold))
                Text(text.detail).font(.footnote)
                if let extra { Text(extra).font(.footnote) }
            }
            Spacer(minLength: 0)
        }
        .foregroundStyle(color)
        .padding(12).frame(maxWidth: 320)
        .background(background, in: RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .combine).accessibilityIdentifier(id)
    }

    @ViewBuilder private func info(now: Date) -> some View {
        switch model.phase {
        case .idle:
            (Text("Slår seg av automatisk etter ") + Text("15 min").bold())
                .font(.footnote).foregroundStyle(.secondary)
        case .sending:
            Text("Det kan ta noen sekunder å vekke bilen")
                .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
        case .requested(let endsAt):
            // Leafy has asked for heat. Only a state read back from the car may be called "Varmer".
            let label = model.heatConfirmed ? "Varmer" : "Varme forespurt"
            VStack(spacing: 10) {
                VStack(spacing: 6) {
                    if let endsAt {
                        let minutes = max(1, Int(ceil(endsAt.timeIntervalSince(now) / 60)))
                        Text("\(label) · \(minutes) min igjen").font(.subheadline.weight(.semibold))
                        Text("Leafy ber bilen slå av kl. \(Theme.clock(endsAt))").font(.footnote).foregroundStyle(.secondary)
                    } else {
                        Text(label).font(.subheadline.weight(.semibold))
                        Text("Leafy ber bilen slå av etter 15 min").font(.footnote).foregroundStyle(.secondary)
                    }
                    Label(model.heatConfirmed ? "Bekreftet av bilen" : "Sendt til bilen · ikke bekreftet", systemImage: "paperplane.fill")
                        .font(.caption2.weight(.medium)).foregroundStyle(.secondary)
                        .padding(.horizontal, 10).padding(.vertical, 5)
                        .background(Color.secondary.opacity(0.12), in: Capsule())
                        .padding(.top, 4)
                }
                .accessibilityElement(children: .combine).accessibilityIdentifier("heatingInfo")
                if model.canExtend {
                    Button("Start 15 nye minutter") { Task { await model.send(.on, extend: true) } }
                        .font(.footnote).tint(.secondary).accessibilityIdentifier("extendHeat")
                }
            }
        case .uncertain(let endsAt):
            if let text = model.uncertainty {
                VStack(spacing: 10) {
                    notice(text, extra: endsAt.map { "Leafy ber bilen slå av kl. \(Theme.clock($0))." },
                           color: Theme.warn, background: Theme.warnBackground, id: "uncertain")
                    // After a restart the board may show no request. A plain On is then the right one.
                    if model.canExtend || model.canHeatOn {
                        Button("Prøv å starte på nytt") { Task { await model.send(.on, extend: model.canExtend) } }
                            .font(.footnote).tint(.secondary).accessibilityIdentifier("extendHeat")
                    }
                }
            }
        case .stale:
            VStack(spacing: 4) {
                Text("Venter på ny status fra bilen").font(.footnote.weight(.semibold))
                if let age = model.observedAge, age.isFinite {
                    Text("Siste status er fra \(LeafyModel.ago(Int(age))). Start varme blir tilgjengelig når bilen har meldt seg igjen.")
                }
            }
            .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
            .frame(maxWidth: 280).accessibilityElement(children: .combine).accessibilityIdentifier("staleInfo")
        case .failed:
            if let failure = model.failure {
                VStack(spacing: 10) {
                    notice(failure, color: Theme.error, background: Theme.errorBackground, id: "failure")
                    if model.isOnline {
                        Button("Ikke nå") { model.acknowledgeOutcome() }
                            .font(.footnote).tint(.secondary)
                    }
                }
            }
        case .away:
            VStack(spacing: 2) {
                Text("Varmen kan styres når telefonen er på hjemme-Wi-Fi.")
                if let last = model.lastUpdate { Text("Sist oppdatert \(Theme.clock(last)).") }
            }
            .font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
            .frame(maxWidth: 260)
        case .locked:
            Text("Varmestyring er slått av i Leafy.")
                .font(.footnote).foregroundStyle(.secondary)
        case .loading:
            ProgressView().controlSize(.small)
        case .setup:
            EmptyView()
        }
    }

    private func tapped() {
        switch model.phase {
        case .idle: Task { await model.send(.on) }
        case .requested, .uncertain: Task { await model.send(.off) }
        case .failed:
            Task { if await model.retry() == .needsConfirmation { confirmResend = true } }
        default: break
        }
    }
}

private struct StatusPill: View {
    @ObservedObject var model: LeafyModel
    var body: some View {
        let (text, icon, fg, bg) = content
        HStack(spacing: 5) {
            Image(systemName: icon).font(.system(size: 9, weight: .bold))
            Text(text).font(.caption.weight(.medium))
        }
        .foregroundStyle(fg)
        .padding(.horizontal, 9).padding(.vertical, 5)
        .background(bg, in: Capsule())
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("connectionStatus")
    }
    private var content: (String, String, Color, Color) {
        if model.isOnline, !model.statusFresh, let age = model.observedAge, age.isFinite {
            return ("Gammel status · \(LeafyModel.ago(Int(age)))", "clock.fill", Theme.warn, Theme.warnBackground)
        }
        if model.isOnline {
            let age = model.display?.tractionBattery.ageSeconds.map(LeafyModel.ago) ?? "nå nettopp"
            return ("Tilkoblet bilen · \(age)", "circle.fill", Theme.green, Theme.green.opacity(0.12))
        }
        switch model.problem {
        case .notOnWiFi: return ("Ikke på hjemme-Wi-Fi", "wifi.slash", .secondary, Color.secondary.opacity(0.12))
        case .offline: return ("Ingen internett", "wifi.slash", .secondary, Color.secondary.opacity(0.12))
        case .serverDown: return (model.isRemote ? "Serveren svarer ikke" : "Hjemmeserveren svarer ikke", "exclamationmark.triangle.fill", Theme.warn, Theme.warnBackground)
        case .carUnreachable: return ("Bilen er ikke tilkoblet", "exclamationmark.triangle.fill", Theme.warn, Theme.warnBackground)
        case .tokenRejected: return ("App-nøkkelen ble ikke godtatt", "exclamationmark.triangle.fill", Theme.warn, Theme.warnBackground)
        case nil: return ("Kobler til …", "circle.dotted", .secondary, Color.secondary.opacity(0.12))
        }
    }
}

private struct HeatButton: View {
    let phase: HeatPhase
    let now: Date
    let action: () -> Void
    private let size: CGFloat = 196
    @State private var spin = false

    var body: some View {
        Button(action: action) {
            ZStack {
                ring
                Circle().fill(fill).frame(width: size, height: size)
                    .shadow(color: shadow, radius: 22, y: 10)
                VStack(spacing: 10) {
                    Image(systemName: icon).font(.system(size: iconSize, weight: .semibold))
                        .foregroundStyle(iconColor)
                    VStack(spacing: 3) {
                        Text(title).font(.headline).foregroundStyle(titleColor)
                        if case .sending = phase {
                            Text("Sender til bilen").font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
            }
            .frame(width: size + 40, height: size + 40)
            .contentShape(Circle())
        }
        .buttonStyle(PressStyle())
        .disabled(!enabled)
        .accessibilityIdentifier("heatButton")
        .accessibilityLabel(title)
        .animation(.easeInOut(duration: 0.3), value: phase)
    }

    @ViewBuilder private var ring: some View {
        switch phase {
        case .sending:
            Circle().stroke(Theme.orange.opacity(0.12), lineWidth: 6).frame(width: size + 28, height: size + 28)
            Circle().trim(from: 0, to: 0.28)
                .stroke(Theme.orange, style: StrokeStyle(lineWidth: 6, lineCap: .round))
                .frame(width: size + 28, height: size + 28)
                .rotationEffect(.degrees(spin ? 360 : 0))
                .onAppear { withAnimation(.linear(duration: 1.2).repeatForever(autoreverses: false)) { spin = true } }
                .onDisappear { spin = false }
        case .requested(let endsAt):
            let left = endsAt.map { max(0, min(1, $0.timeIntervalSince(now) / heatDuration)) } ?? 1
            Circle().stroke(Theme.orange.opacity(0.15), lineWidth: 6).frame(width: size + 28, height: size + 28)
            Circle().trim(from: 0, to: left)
                .stroke(Theme.orange, style: StrokeStyle(lineWidth: 6, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .frame(width: size + 28, height: size + 28)
        default:
            EmptyView()
        }
    }
    private var enabled: Bool {
        switch phase { case .idle, .requested, .uncertain, .failed: return true; default: return false }
    }
    private var title: String {
        switch phase {
        case .sending(let action): return action == .on ? "Starter …" : "Stopper …"
        case .requested, .uncertain: return "Stopp varme"
        case .failed: return "Prøv igjen"
        default: return "Start varme"
        }
    }
    private var icon: String {
        switch phase {
        case .requested, .uncertain: return "stop.fill"
        case .failed: return "arrow.clockwise"
        default: return "heat.waves"
        }
    }
    private var iconSize: CGFloat {
        switch phase { case .requested, .uncertain: return 20; default: return 26 }
    }
    private var fill: AnyShapeStyle {
        switch phase {
        case .requested:
            return AnyShapeStyle(LinearGradient(colors: [Theme.orangeLight, Theme.orange], startPoint: .topLeading, endPoint: .bottomTrailing))
        case .sending: return AnyShapeStyle(Theme.peach)
        case .uncertain: return AnyShapeStyle(Theme.warnBackground)
        case .idle, .failed: return AnyShapeStyle(Theme.card)
        default: return AnyShapeStyle(Color.secondary.opacity(0.1))
        }
    }
    private var shadow: Color {
        switch phase {
        case .requested: return Theme.orange.opacity(0.35)
        case .idle, .failed, .uncertain: return .black.opacity(0.08)
        default: return .clear
        }
    }
    private var iconColor: Color {
        switch phase {
        case .requested, .uncertain: return Color(white: 0.1)
        case .idle, .failed: return Theme.orange
        case .sending: return Theme.orange.opacity(0.6)
        default: return Color.secondary.opacity(0.5)
        }
    }
    private var titleColor: Color {
        switch phase {
        case .requested, .uncertain: return Color(white: 0.1)
        case .idle, .failed, .sending: return .primary
        default: return Color.secondary.opacity(0.7)
        }
    }
}

private struct PressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.96 : 1)
            .animation(.spring(duration: 0.2), value: configuration.isPressed)
    }
}

private struct BatteryCard: View {
    @ObservedObject var model: LeafyModel
    var body: some View {
        let soc = model.display?.tractionBattery.socPercent
        let dim = !model.isOnline
        HStack(alignment: .center) {
            VStack(alignment: .leading, spacing: 2) {
                HStack(alignment: .firstTextBaseline, spacing: 1) {
                    Text(Theme.percent(soc)).font(.system(size: 30, weight: .semibold, design: .rounded))
                        .accessibilityIdentifier("batteryValue")
                    if soc != nil { Text("%").font(.subheadline.weight(.semibold)).foregroundStyle(.secondary) }
                }
                (Text("12 V-batteri ").foregroundStyle(.secondary) + Text(model.supplyText).bold())
                    .font(.caption)
                if model.batteryStale, model.isOnline {
                    Text(model.batteryDetail).font(.caption2).foregroundStyle(.secondary)
                        .accessibilityIdentifier("batteryAge")
                }
            }
            Spacer()
            VStack(spacing: 6) {
                Image(systemName: "car.side.fill").font(.system(size: 34))
                    .foregroundStyle(dim ? Color.secondary.opacity(0.6) : Theme.green)
                BatteryBar(fraction: (soc ?? 0) / 100, color: dim ? .secondary : Theme.green)
                    .frame(width: 58, height: 4)
            }
        }
        .padding(.horizontal, 18).padding(.vertical, 14)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 18))
        .opacity(dim ? 0.75 : 1)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("batteryCard")
    }
}

private struct SettingsView: View {
    @ObservedObject var model: LeafyModel
    let close: () -> Void
    @State private var confirmForget = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Bil") {
                    row("Batteri (BMS)", model.batteryText)
                    row("12 V-batteri", model.supplyText)
                    if let last = model.lastUpdate { row("Sist oppdatert", Theme.clock(last)) }
                }
                if let command = model.latestCommand {
                    Section("Siste forespørsel") {
                        Text(command.message).font(.subheadline).accessibilityIdentifier("commandMessage")
                        if command.unresolved {
                            Button("Sjekk resultatet") { Task { await model.checkCommand() } }
                                .disabled(model.checkingCommand || model.sending)
                        }
                    }
                }
                Section {
                    Text(model.connection?.address ?? "").textSelection(.enabled)
                } header: { Text(model.isRemote ? "Server" : "Hjemmeserver") } footer: {
                    Text("App-nøkkelen er lagret i nøkkelringen på denne enheten.")
                }
                Section {
                    Text("Batteriprosenten kommer fra bilens batteristyring (BMS) og kan avvike litt fra dashbordet. 12 V-spenningen måles etter Leafys inngangsdiode.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section {
                    Button("Glem tilkoblingen", role: .destructive) { confirmForget = true }
                        .disabled(model.sending || model.checkingCommand)
                } footer: { Text("Fjerner serveradressen og app-nøkkelen fra telefonen.") }
            }
            .navigationTitle("Innstillinger").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Ferdig", action: close) } }
            .confirmationDialog("Glemme tilkoblingen?", isPresented: $confirmForget, titleVisibility: .visible) {
                Button("Glem tilkoblingen", role: .destructive) { model.forget(); if model.connection == nil { close() } }
                Button("Avbryt", role: .cancel) {}
            }
        }
        .environment(\.locale, Theme.locale)
    }
    private func row(_ label: String, _ value: String) -> some View {
        HStack { Text(label); Spacer(); Text(value).foregroundStyle(.secondary).monospacedDigit() }
    }
}

private struct ConnectionView: View {
    @ObservedObject var model: LeafyModel
    /// Built-in server address (Info.plist LeafyServerURL), so setup only needs the app key.
    @State private var address = Bundle.main.object(forInfoDictionaryKey: "LeafyServerURL") as? String ?? ""
    @State private var token = ""
    @FocusState private var focused: Bool
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                HStack(spacing: 6) {
                    Image(systemName: "leaf.fill").foregroundStyle(Theme.leaf).font(.title3)
                    Text("Leafy").font(.title2.weight(.bold))
                }
                VStack(alignment: .leading, spacing: 8) {
                    Text("Koble til Leafy").font(.largeTitle.bold())
                    Text("Varm bil før du går ut.").font(.title3).foregroundStyle(.secondary)
                }
                .padding(.top, 24)
                VStack(alignment: .leading, spacing: 12) {
                    TextField("Serveradresse", text: $address)
                        .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled().focused($focused)
                        .padding(16).background(Theme.card, in: RoundedRectangle(cornerRadius: 14))
                        .accessibilityIdentifier("serverAddress")
                    if !address.lowercased().hasPrefix("https://") {
                        Text("For eksempel http://192.168.1.50:8787").font(.caption).foregroundStyle(.secondary)
                    }
                    SecureField("App-nøkkel", text: $token).textInputAutocapitalization(.never).autocorrectionDisabled().focused($focused)
                        .padding(16).background(Theme.card, in: RoundedRectangle(cornerRadius: 14))
                        .accessibilityIdentifier("appToken")
                    Text("Bruk app-nøkkelen fra serveren (LEAFY_API_TOKEN), ikke styringsnøkkelen til kortet. Den lagres trygt på denne telefonen.")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Button {
                    focused = false
                    Task { await model.connect(address: address, token: token); if model.connection != nil { token = "" } }
                } label: {
                    HStack { if model.connecting { ProgressView().tint(.white) }; Text(model.connecting ? "Kobler til …" : "Koble til") }
                        .font(.headline).frame(maxWidth: .infinity).padding(.vertical, 16)
                }
                .buttonStyle(.plain).foregroundStyle(.white)
                .background(Theme.leaf.opacity(address.isEmpty || token.isEmpty ? 0.4 : 1), in: RoundedRectangle(cornerRadius: 16))
                .disabled(model.connecting || address.isEmpty || token.isEmpty)
                .accessibilityIdentifier("connect")
                if !model.message.isEmpty {
                    Text(model.message).font(.subheadline).foregroundStyle(Theme.error).accessibilityIdentifier("setupError")
                }
                if !address.lowercased().hasPrefix("https://") {
                    Label("Telefonen må være på hjemme-Wi-Fi, og hjemmeserveren må kjøre.", systemImage: "wifi")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
            .padding(24).frame(maxWidth: 520).frame(maxWidth: .infinity)
        }
        .scrollDismissesKeyboard(.interactively)
    }
}

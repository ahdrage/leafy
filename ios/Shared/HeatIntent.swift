import AppIntents
import WidgetKit

/// The widget's heat button. Runs without opening the app.
struct HeatIntent: AppIntent {
    static var title: LocalizedStringResource = "Start eller stopp varme"
    static var description = IntentDescription("Ber Leafy starte eller stoppe varmen i bilen.")
    static var openAppWhenRun = false
    static var isDiscoverable = false

    @Parameter(title: "Start varme") var turnOn: Bool

    init() {}
    init(turnOn: Bool) { self.turnOn = turnOn }

    func perform() async throws -> some IntentResult {
        await WidgetLink.send(turnOn ? .on : .off)
        WidgetCenter.shared.reloadAllTimelines()
        return .result()
    }
}

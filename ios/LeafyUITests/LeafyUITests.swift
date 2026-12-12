import XCTest

// Start scripts/simulator-server.mjs before this suite. All commands target its fake car.
@MainActor final class LeafyUITests: XCTestCase {
    private let app = XCUIApplication()
    private let token = "leafy-simulator-token-not-for-real-cars"
    override func setUpWithError() throws {
        continueAfterFailure = false
        app.launch()
        if app.buttons["settings"].waitForExistence(timeout: 2) {
            app.buttons["settings"].tap()
            app.buttons["Glem tilkoblingen"].firstMatch.tap()
            app.sheets.buttons["Glem tilkoblingen"].firstMatch.tap()
        }
        XCTAssertTrue(app.staticTexts["Koble til Leafy"].waitForExistence(timeout: 5))
    }
    private func connect() {
        let address = app.textFields["serverAddress"]
        address.tap(); address.typeText("http://127.0.0.1:18787")
        let key = app.secureTextFields["appToken"]
        key.tap(); key.typeText(token)
        app.buttons["connect"].tap()
        waitLabel("connectionStatus", contains: "Tilkoblet bilen")
    }
    private func scenario(_ name: String) async throws -> Int {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:18789/scenario?name=\(name)")!)
        request.httpMethod = "POST"
        let (data, _) = try await URLSession.shared.data(for: request)
        let body = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        return (body["calls"] as! [String]).count
    }
    private func waitLabel(_ identifier: String, contains text: String) {
        let element = app.descendants(matching: .any)[identifier]
        let predicate = NSPredicate(format: "label CONTAINS %@", text)
        expectation(for: predicate, evaluatedWith: element)
        waitForExpectations(timeout: 15)
    }
    func testSetupIsRequiredBeforeControllingCar() {
        XCTAssertTrue(app.textFields["serverAddress"].exists)
        XCTAssertTrue(app.secureTextFields["appToken"].exists)
        XCTAssertFalse(app.buttons["heatButton"].exists)
        XCTAssertFalse(app.buttons["connect"].isEnabled)
    }
    func testBatteryCommandsOfflineAndRelaunch() async throws {
        _ = try await scenario("fresh&reset")
        connect()
        waitLabel("batteryValue", contains: "92")
        let heat = app.buttons["heatButton"]
        waitLabel("heatButton", contains: "Start varme")
        heat.tap()
        waitLabel("heatButton", contains: "Stopp varme")
        let afterOn = try await scenario("fresh"); XCTAssertEqual(afterOn, 1)
        heat.tap()
        waitLabel("heatButton", contains: "Start varme")
        let afterOff = try await scenario("fresh"); XCTAssertEqual(afterOff, 2)
        _ = try await scenario("rejected")
        heat.tap()
        waitLabel("heatButton", contains: "Prøv igjen")
        XCTAssertTrue(app.descendants(matching: .any)["failure"].exists)
        _ = try await scenario("offline")
        waitLabel("connectionStatus", contains: "Bilen er ikke tilkoblet")
        _ = try await scenario("fresh")
        waitLabel("connectionStatus", contains: "Tilkoblet bilen")
        let beforeRestart = try await scenario("fresh")
        app.terminate(); app.launch()
        waitLabel("connectionStatus", contains: "Tilkoblet bilen")
        let afterRestart = try await scenario("fresh")
        XCTAssertEqual(beforeRestart, afterRestart, "relaunch must not resend")
    }
}

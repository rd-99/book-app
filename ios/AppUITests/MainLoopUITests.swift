import XCTest

/// The app's main loop, on the mock services: open a book, capture a page, confirm the place.
final class MainLoopUITests: XCTestCase {
    @MainActor func testCapturingAPageLeadsToItsMoment() {
        continueAfterFailure = false
        let app = XCUIApplication()
        // Opens on the Library, whatever book was used last on this Simulator.
        app.launchArguments = ["-mockInstant", "-lastCapturedBook", ""]
        app.launch()

        tap(app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Dracula'")).firstMatch)
        tap(app.buttons["Capture page"])
        // The Simulator has no camera; this page goes through the real text recognition.
        tap(app.buttons["Inject test page"])
        tap(app.buttons["Paper page"])

        XCTAssert(app.staticTexts["V. Letters, Lucy and Mina · p. 19"].waitForExistence(timeout: Self.patience))
        tap(app.buttons["Confirm"])
        XCTAssert(app.navigationBars["Moment"].waitForExistence(timeout: Self.patience))
    }

    @MainActor private func tap(_ element: XCUIElement, line: UInt = #line) {
        XCTAssert(element.waitForExistence(timeout: Self.patience), "\(element) didn't appear", line: line)
        element.tap()
    }

    /// Long, because the first text recognition after the Simulator starts is slow.
    private static let patience: TimeInterval = 30
}

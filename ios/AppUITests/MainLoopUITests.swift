import XCTest

/// The app's main loop, on the mock services: open a book, capture a page, confirm the place, watch
/// the image being drawn, then change it. It finds controls by identifier, so rewording one doesn't
/// break it.
final class MainLoopUITests: XCTestCase {
    @MainActor func testCapturingAPageLeadsToItsImageAndATweakChangesIt() {
        continueAfterFailure = false
        let app = XCUIApplication()
        // Opens on the Library, whatever book was used last on this Simulator. Not `-mockInstant`,
        // which skips the steps.
        app.launchArguments = ["-lastCapturedBook", "", "-mockOnline"]
        app.launch()

        // Dracula.
        tap(app.buttons["book-bk_zb2n3t2erk"])
        tap(app.buttons["capture-page"])
        // The Simulator has no camera; this page goes through the real text recognition.
        tap(app.buttons["inject-test-page"])
        tap(app.buttons["Paper page"])
        XCTAssert(app.staticTexts["V. Letters, Lucy and Mina · p. 19"].waitForExistence(timeout: Self.patience))
        tap(app.buttons["confirm-place"])

        let steps = app.descendants(matching: .any)["drawing-steps"].firstMatch
        XCTAssert(steps.waitForExistence(timeout: Self.patience), "the steps of the first image didn't show")
        assertShows(image(1, of: 1, in: app), in: app)

        let night = app.buttons["tweak-night"]
        XCTAssert(night.wait(for: \.isEnabled, toEqual: true, timeout: Self.patience))
        night.tap()
        XCTAssert(steps.waitForExistence(timeout: Self.patience), "the steps of the changed image didn't show")
        assertShows(image(2, of: 2, in: app), in: app)
        XCTAssert(night.isSelected, "the new image isn't the one with the change")
    }

    /// An image that's finished. With more than one, its label says which it is.
    @MainActor private func image(_ number: Int, of count: Int, in app: XCUIApplication) -> XCUIElement {
        let label = count == 1 ? "Illustration of" : "Illustration \(number) of"
        return app.images.matching(identifier: "moment-image")
            .matching(NSPredicate(format: "label BEGINSWITH %@", label)).firstMatch
    }

    /// The images sit side by side, so one can exist without being the one on screen.
    @MainActor private func assertShows(_ image: XCUIElement, in app: XCUIApplication, line: UInt = #line) {
        XCTAssert(image.waitForExistence(timeout: Self.patience), "\(image) didn't appear", line: line)
        let screen = app.frame
        let deadline = Date.now.addingTimeInterval(Self.patience)
        while Date.now < deadline {
            let frame = image.frame
            if frame.minX >= screen.minX && frame.maxX <= screen.maxX { return }
        }
        XCTFail("\(image) isn't the one on screen", line: line)
    }

    @MainActor private func tap(_ element: XCUIElement, line: UInt = #line) {
        XCTAssert(element.waitForExistence(timeout: Self.patience), "\(element) didn't appear", line: line)
        element.tap()
    }

    /// Long, because the first text recognition after the Simulator starts is slow.
    private static let patience: TimeInterval = 30
}

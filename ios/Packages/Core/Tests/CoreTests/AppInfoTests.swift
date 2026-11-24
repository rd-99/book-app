import Testing
@testable import Core

struct AppInfoTests {
    @Test func hasAName() {
        #expect(AppInfo.name == "Book App")
        #expect(!AppInfo.buildStage.isEmpty)
    }
}

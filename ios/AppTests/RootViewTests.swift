import Core
import Testing
@testable import BookApp

@MainActor
struct RootViewTests {
    @Test func rootViewBuildsWithCoreLinked() {
        _ = RootView().body
        #expect(AppInfo.name == "Book App")
    }
}

import Core
import Foundation
import MockBackend
import SwiftUI

@main
struct BookApp: App {
    /// The services every screen uses. The mock in every build until the live services exist
    /// (build slice 8); `-mockInstant` and `-mockFirstRun` change how it behaves.
    private let backend = MockBackend(
        configuration: MockConfiguration(launchArguments: ProcessInfo.processInfo.arguments)
    )

    var body: some Scene {
        WindowGroup {
            RootView()
                .mockBackend(backend)
        }
    }
}

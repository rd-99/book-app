// swift-tools-version: 6.2
import PackageDescription

// MockBackend: an in-memory stand-in for the server, so the app, its previews and its tests run
// with no backend (CLAUDE.md "Mocks and fakes by default"). It also holds the SwiftUI environment
// values that hand the services to screens; debug builds get the mock from them by default.
let package = Package(
    name: "MockBackend",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "MockBackend", targets: ["MockBackend"])
    ],
    dependencies: [
        .package(path: "../Core"),
        .package(path: "../APIClient"),
    ],
    targets: [
        .target(
            name: "MockBackend",
            dependencies: ["Core", .product(name: "Fixtures", package: "APIClient")],
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        ),
        .testTarget(
            name: "MockBackendTests",
            dependencies: ["MockBackend", "Core", .product(name: "Fixtures", package: "APIClient")]
        ),
    ]
)

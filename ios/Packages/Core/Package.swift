// swift-tools-version: 6.2
import PackageDescription

// Core: domain models, IDs and utilities (PRODUCT.md §11 "Project layout").
// Foundation only and nonisolated by default, so it can be used from any actor and
// tested on the Mac with `swift test`.
let package = Package(
    name: "Core",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "Core", targets: ["Core"]),
    ],
    targets: [
        .target(
            name: "Core",
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        ),
        .testTarget(name: "CoreTests", dependencies: ["Core"]),
    ]
)

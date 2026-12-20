// swift-tools-version: 6.2
import PackageDescription

// WhileAway: what happens to an image being drawn once the reader has gone back to their book
// (PRODUCT.md §11 "Decisions": While away). It follows the drawing, shows it in a Live Activity, and
// notifies the reader when the image is ready.
let package = Package(
    name: "WhileAway",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "WhileAway", targets: ["WhileAway"])
    ],
    dependencies: [
        .package(path: "../Core"),
        .package(path: "../ImageLoading"),
        .package(path: "../SharedWithWidgets"),
        .package(path: "../Store"),
    ],
    targets: [
        .target(
            name: "WhileAway",
            dependencies: ["Core", "ImageLoading", "SharedWithWidgets", "Store"],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

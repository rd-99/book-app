// swift-tools-version: 6.2
import PackageDescription

// CaptureFlow: the reader shows the app where they are (PRODUCT.md §11 "Screens": Capture and
// Confirm). The camera and text recognition are in the Capture package.
let package = Package(
    name: "CaptureFlow",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "CaptureFlow", targets: ["CaptureFlow"])
    ],
    dependencies: [
        .package(path: "../../APIClient"),
        .package(path: "../../Capture"),
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
    ],
    targets: [
        .target(
            name: "CaptureFlow",
            dependencies: [
                "Capture", "Core", "DesignSystem", "MockBackend", "Store",
                .product(name: "Fixtures", package: "APIClient"),
            ],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

// swift-tools-version: 6.2
import PackageDescription

// Capture: turns a picture of a page into text the server can match (PRODUCT.md §11 "Capture
// details"). Everything here runs on the device: pictures are never stored or sent. Services are
// nonisolated, so they also build and test on the Mac with `swift test`.
let package = Package(
    name: "Capture",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "Capture", targets: ["Capture"])
    ],
    dependencies: [
        .package(path: "../Core"),
        .package(path: "../APIClient"),
    ],
    targets: [
        .target(
            name: "Capture",
            dependencies: ["Core"],
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        ),
        .testTarget(
            name: "CaptureTests",
            dependencies: ["Capture", "Core", .product(name: "Fixtures", package: "APIClient")],
            resources: [.process("Resources")]
        ),
    ]
)

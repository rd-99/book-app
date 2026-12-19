// swift-tools-version: 6.2
import PackageDescription

// ImageLoading: fetches render images and decodes them off the main thread, at the size they're
// shown (docs/ios-guide.md §6 "Images"), and the view that shows one. The service is nonisolated.
let package = Package(
    name: "ImageLoading",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "ImageLoading", targets: ["ImageLoading"])
    ],
    dependencies: [
        .package(path: "../Core"),
        .package(path: "../APIClient"),
        .package(path: "../DesignSystem"),
    ],
    targets: [
        .target(
            name: "ImageLoading",
            dependencies: ["Core", "DesignSystem", .product(name: "Fixtures", package: "APIClient")],
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

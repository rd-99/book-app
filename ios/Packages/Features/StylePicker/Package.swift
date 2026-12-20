// swift-tools-version: 6.2
import PackageDescription

// StylePicker: choosing the default style, once the reader has a book (PRODUCT.md §6 "First run").
let package = Package(
    name: "StylePicker",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "StylePicker", targets: ["StylePicker"])
    ],
    dependencies: [
        .package(path: "../../APIClient"),
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../ImageLoading"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
    ],
    targets: [
        .target(
            name: "StylePicker",
            dependencies: [
                "Core", "DesignSystem", "ImageLoading", "MockBackend", "Store",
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

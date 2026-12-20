// swift-tools-version: 6.2
import PackageDescription

// Moment: the image of where the reader is, from the first step of drawing it (PRODUCT.md §11
// "Screens": Moment). Images are fetched and decoded by the ImageLoading package.
let package = Package(
    name: "Moment",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "Moment", targets: ["Moment"])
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
            name: "Moment",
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

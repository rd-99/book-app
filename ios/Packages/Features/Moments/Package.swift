// swift-tools-version: 6.2
import PackageDescription

// Moments: the images the reader has made of one book, in the order of the story (PRODUCT.md §11
// "Screens": Moments). They're read from the Store, so they're there without a connection.
let package = Package(
    name: "Moments",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "Moments", targets: ["Moments"])
    ],
    dependencies: [
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../ImageLoading"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
    ],
    targets: [
        .target(
            name: "Moments",
            dependencies: ["Core", "DesignSystem", "ImageLoading", "MockBackend", "Store"],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

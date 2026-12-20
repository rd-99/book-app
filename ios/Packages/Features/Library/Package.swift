// swift-tools-version: 6.2
import PackageDescription

// Library: the reader's books (PRODUCT.md §11 "Screens"). The app's root screen.
let package = Package(
    name: "Library",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "Library", targets: ["Library"])
    ],
    dependencies: [
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
    ],
    targets: [
        .target(
            name: "Library",
            dependencies: ["Core", "DesignSystem", "MockBackend", "Store"],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

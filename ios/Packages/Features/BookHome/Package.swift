// swift-tools-version: 6.2
import PackageDescription

// BookHome: one book's own screen (PRODUCT.md §11 "Screens").
let package = Package(
    name: "BookHome",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "BookHome", targets: ["BookHome"])
    ],
    dependencies: [
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
    ],
    targets: [
        .target(
            name: "BookHome",
            dependencies: ["Core", "DesignSystem", "MockBackend", "Store"],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

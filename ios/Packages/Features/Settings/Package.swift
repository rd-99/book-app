// swift-tools-version: 6.2
import PackageDescription

// Settings: the reader's choices for the whole app, and for one book (PRODUCT.md §11 "Screens":
// Settings). The sheet for changing a style comes from StylePicker.
let package = Package(
    name: "Settings",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "Settings", targets: ["Settings"])
    ],
    dependencies: [
        .package(path: "../../Core"),
        .package(path: "../../DesignSystem"),
        .package(path: "../../MockBackend"),
        .package(path: "../../Store"),
        .package(path: "../StylePicker"),
    ],
    targets: [
        .target(
            name: "Settings",
            dependencies: ["Core", "DesignSystem", "MockBackend", "Store", "StylePicker"],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

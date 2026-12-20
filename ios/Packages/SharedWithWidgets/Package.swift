// swift-tools-version: 6.2
import PackageDescription

// SharedWithWidgets: what both the app and its Widgets extension need (PRODUCT.md §11 "Project
// layout"): the "Capture page" intent, what a Live Activity shows, and the pictures in it. Kept
// small, because the extension has little memory. Nonisolated, as the system calls it from anywhere.
let package = Package(
    name: "SharedWithWidgets",
    platforms: [.iOS(.v26)],
    products: [
        .library(name: "SharedWithWidgets", targets: ["SharedWithWidgets"])
    ],
    dependencies: [
        .package(path: "../Core")
    ],
    targets: [
        .target(
            name: "SharedWithWidgets",
            dependencies: ["Core"],
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

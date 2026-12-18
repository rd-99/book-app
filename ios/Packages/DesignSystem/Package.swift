// swift-tools-version: 6.2
import PackageDescription

// DesignSystem: the shared look (PRODUCT.md §11 "Look and feel"): spacing, radii, motion, type and
// colour tokens, and the components built from them. A UI package, so it runs on the main actor
// unless something opts out (CLAUDE.md "Concurrency").
let package = Package(
    name: "DesignSystem",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "DesignSystem", targets: ["DesignSystem"])
    ],
    targets: [
        .target(
            name: "DesignSystem",
            resources: [.process("Colors.xcassets")],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        ),
        .testTarget(name: "DesignSystemTests", dependencies: ["DesignSystem"]),
    ]
)

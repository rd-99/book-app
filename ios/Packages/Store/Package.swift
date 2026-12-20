// swift-tools-version: 6.2
import PackageDescription

// Store: what the reader has already seen, kept on the phone in SwiftData so it shows at once and
// without a connection (PRODUCT.md §11 "Offline behavior"). Only labels and image URLs are kept:
// the app never has a book's text. Screens read lists with `@Query` and write through `LocalStore`.
let package = Package(
    name: "Store",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "Store", targets: ["Store"])
    ],
    dependencies: [
        .package(path: "../Core")
    ],
    targets: [
        .target(
            name: "Store",
            dependencies: ["Core"],
            swiftSettings: [
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        )
    ]
)

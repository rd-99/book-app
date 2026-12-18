// swift-tools-version: 6.2
import PackageDescription

// APIClient: the only package that talks to the backend (PRODUCT.md §11 "Project layout").
// Sources/APIClient/Generated comes from api/openapi.yaml: run ios/scripts/generate-api.sh, never
// edit it. Those types stay internal; the rest of the app only sees Core's.
let upcomingFeatures: [SwiftSetting] = [
    .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
    .enableUpcomingFeature("InferIsolatedConformances"),
]

let package = Package(
    name: "APIClient",
    platforms: [.iOS(.v26), .macOS(.v26)],
    products: [
        .library(name: "APIClient", targets: ["APIClient"]),
    ],
    dependencies: [
        .package(path: "../Core"),
        // Exact, so an update is always a deliberate change. No other outside packages.
        .package(url: "https://github.com/apple/swift-openapi-runtime", exact: "1.13.4"),
        .package(url: "https://github.com/apple/swift-http-types", exact: "1.8.0"),
    ],
    targets: [
        .target(
            name: "APIClient",
            dependencies: [
                "Core",
                .product(name: "OpenAPIRuntime", package: "swift-openapi-runtime"),
                .product(name: "HTTPTypes", package: "swift-http-types"),
            ],
            swiftSettings: upcomingFeatures
        ),
        .testTarget(
            name: "APIClientTests",
            dependencies: [
                "APIClient",
                "Core",
                .product(name: "OpenAPIRuntime", package: "swift-openapi-runtime"),
                .product(name: "HTTPTypes", package: "swift-http-types"),
            ]
        ),
    ]
)

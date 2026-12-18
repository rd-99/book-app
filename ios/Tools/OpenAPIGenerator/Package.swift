// swift-tools-version: 6.2
import PackageDescription

// Pins the generator that scripts/generate-api.sh runs. Not part of the app: kept out of
// Packages/ so the app never resolves or builds it.
let package = Package(
    name: "OpenAPIGenerator",
    platforms: [.macOS(.v26)],
    dependencies: [
        .package(url: "https://github.com/apple/swift-openapi-generator", exact: "1.14.4")
    ],
    targets: [
        .target(name: "Placeholder")  // SwiftPM needs a target of our own
    ]
)

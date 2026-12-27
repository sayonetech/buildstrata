// swift-tools-version: 6.0
// The app's code that is not UI: the backend client and its settings. A Swift package, so `swift build` and
// `swift test` run it without Xcode (on Linux too); the app target in project.yml links it.
import PackageDescription

let package = Package(
    name: "AppCore",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "AppCore", targets: ["AppCore"])
    ],
    targets: [
        .target(name: "AppCore"),
        .testTarget(name: "AppCoreTests", dependencies: ["AppCore"]),
    ]
)

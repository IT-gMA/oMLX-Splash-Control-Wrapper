// swift-tools-version: 6.0

import PackageDescription

let package = Package(
    name: "SplashControl",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "SplashControl", targets: ["SplashControl"]),
    ],
    targets: [
        .executableTarget(name: "SplashControl"),
        .testTarget(name: "SplashControlTests", dependencies: ["SplashControl"]),
    ]
)

// swift-tools-version: 5.9
//
// Here for the generator only: with the SDK as a dependency,
// `swift run localaze-generate` works from this folder. The app itself is
// built from project.yml, which depends on the same release.

import PackageDescription

let package = Package(
    name: "CoffeeShop",
    platforms: [.macOS(.v13)],
    dependencies: [
        .package(url: "https://github.com/localaze/localaze-swift.git", exact: "0.4.0"),
    ],
    targets: []
)

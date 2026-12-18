// swift-tools-version:5.7
// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

// Gobbo STAMP for Swift. Sources live in swift/; this manifest is at the
// repository root so the package can be added by the repository URL.
import PackageDescription

let package = Package(
    name: "Gobbo",
    products: [
        .library(name: "Gobbo", targets: ["Gobbo"]),
    ],
    targets: [
        .target(name: "Gobbo", path: "swift/Sources/Gobbo"),
        .testTarget(name: "GobboTests", dependencies: ["Gobbo"], path: "swift/Tests/GobboTests"),
    ]
)

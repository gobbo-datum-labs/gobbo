// swift-tools-version:5.7
// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import PackageDescription

let package = Package(
    name: "Gobbo",
    products: [
        .library(name: "Gobbo", targets: ["Gobbo"]),
    ],
    targets: [
        .target(name: "Gobbo"),
        .testTarget(name: "GobboTests", dependencies: ["Gobbo"]),
    ]
)

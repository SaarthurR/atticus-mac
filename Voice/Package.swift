// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "Parakeet", platforms: [.macOS(.v15)],
    dependencies: [
        .package(url: "https://github.com/FluidInference/FluidAudio.git",
                 revision: "7c22cc6131a618302283e6c13f92e7d66e432ddc", traits: [])
    ],
    targets: [.executableTarget(name: "Parakeet", dependencies: ["FluidAudio"])]
)

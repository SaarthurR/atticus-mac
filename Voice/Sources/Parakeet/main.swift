import Foundation
import FluidAudio

// One process per warm session. EOF also releases Core ML if Atticus quits unexpectedly.
let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
func reply(_ line: String) {
    FileHandle.standardOutput.write(Data((line + "\n").utf8))
}
do {
    if CommandLine.arguments.last == "--download" {
        try await AsrModels.download(to: directory, version: .v3) { progress in
            reply(String(progress.fractionCompleted))
        }
    }
    let models = try AsrModels.loadLocal(from: directory, version: .v3)
    let manager = AsrManager()
    try await manager.loadModels(models)
    if CommandLine.arguments.last == "--download" { exit(0) }
    reply("ready")
    while let line = readLine() {
        guard let data = Data(base64Encoded: line), data.count.isMultiple(of: 4) else { exit(2) }
        let samples = data.withUnsafeBytes { Array($0.bindMemory(to: Float.self)) }
        // Each preview includes the segment so far. Never carry tokens into its replacement.
        var state = try TdtDecoderState(decoderLayers: AsrModelVersion.v3.decoderLayers)
        let result = try await manager.transcribe(samples, decoderState: &state)
        reply(Data(result.text.utf8).base64EncodedString())
    }
} catch {
    exit(1)
}

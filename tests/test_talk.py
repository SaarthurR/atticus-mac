"""Exercise the Talk controller with a fake mic and playback, without opening devices."""
from pathlib import Path
import unittest
from tests import run_swift


class TalkTests(unittest.TestCase):
    def test_replies_interrupt_exit_and_late_callbacks(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        session = source[source.index('    var talkMuted ='):source.index('    var quietFollowUp =')]
        follow = source[source.index('    func followUpSoon()'):source.index('    func cue(_ k:')]
        run_swift(self, '''import Foundation
enum Prefs { static func bool(_ key:String)->Bool { false }; static func str(_ key:String)->String { "whisper" } }
final class Whisper {
    static let shared = Whisper()
    var held = false
    func keepForTalk(_ on:Bool) { held = on }
}
final class Device {
    let arguments = ["answer"]
    var running = false, isRunning = false, isPlaying = false, voice: Device?
    func clear() { voice = nil }
    func makeKey() {}
    func makeFirstResponder(_ view:Int) {}
}
let meeting = Device()
final class Box {
    let panel = Device(), engine = Device(), drawing = Device(), web = 0
    func stopOverlap() {}
    func watchSpeech(_ words: String) {}
    var handsFree = false, followUp = false, busy = false, voicePermissionPending = false
    var wakeSuspended = false, dictating = false, cueEnds = Date.distantPast
    var voice: Device?, cueSound: Device?, speechQueue = [String]()
    var starts = 0, composer = false
    func stopWake() {}
    func wakeTick() { resumeTalk() }
    func clickMicrophone() { starts += 1; engine.isRunning = true }
    func shush() -> Bool { defer { voice = nil; speechQueue.removeAll() }; return voice != nil }
    func hush(keepReply: Bool = false) { voicePermissionPending = false; engine.isRunning = false; busy = false; if !keepReply { talkActive = false; talkWaiting = false } }
    func js(_ call:String, _ arg:Any) { if call == "compose" { composer = true } }
''' + session + follow + '''
}
let b = Box()
b.enterTalk()
precondition(b.starts == 1 && Whisper.shared.held)
for turn in 1...3 {
    b.engine.isRunning = false; b.busy = true; b.resumeTalk()
    b.busy = false; b.voice = Device(); b.followUpSoon()
    precondition(b.starts == turn && !b.engine.isRunning)
    b.voice = nil; b.speechQueue = ["another sentence"]; b.resumeTalk()
    b.speechQueue = []; b.cueEnds = .distantFuture; b.resumeTalk()
    precondition(b.starts == turn)
    b.cueEnds = .distantPast; b.resumeTalk(); b.resumeTalk()
    precondition(b.starts == turn + 1 && b.engine.isRunning)
}
b.engine.isRunning = false; b.busy = true; b.endTalk(interrupt:true)
precondition(b.starts == 5 && !b.busy)
b.engine.isRunning = false; b.voice = Device(); b.followUpSoon(); b.endTalk()
b.resumeTalk()
precondition(b.starts == 5 && b.composer && !Whisper.shared.held && b.voice == nil)
b.enterTalk(); precondition(b.starts == 6)
b.toggleTalkMic(); b.resumeTalk()
precondition(!b.engine.isRunning && b.talkActive && b.talkMuted && b.starts == 6)
b.toggleTalkMic(); precondition(b.engine.isRunning && b.starts == 7)
b.engine.isRunning = false; b.voice = Device(); b.toggleTalkMic(); b.followUpSoon()
precondition(b.voice != nil && !b.engine.isRunning && b.talkMuted)
b.voice = nil; b.resumeTalk(); precondition(b.starts == 7)
b.toggleTalkMic(); precondition(b.starts == 8)
b.engine.isRunning = false; b.voicePermissionPending = true; b.toggleTalkMic()
precondition(b.talkMuted && !b.voicePermissionPending)
b.endTalk(); b.resumeTalk(); precondition(!b.engine.isRunning && !b.talkActive)
''')

    def test_interrupt_needs_new_speech(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        gate = source[source.index('        static func words(', source.index('    final class Overlap {')):source.index('        let audio: AVAudioEngine', source.index('    final class Overlap {'))]
        run_swift(self, '''import Foundation
enum Gate {
''' + gate + '''}
let reply = "The nearest train leaves at six."
func accepts(_ words: String, after old: String = "") -> Bool {
    Gate.distinct(words, from: reply, previous: old)
}
precondition(!accepts("...") && !accepts("6", after:"6"))
precondition(!accepts("train leaves AT six") && !accepts("train", after:"train"))
precondition(!accepts("the nearest train leaves at 6"))
precondition(!accepts("noise") && !accepts("hold on"))
precondition(accepts("stop", after:"Stop!") && accepts("hold on", after:"hold"))
precondition(accepts("what about tomorrow"))
''')

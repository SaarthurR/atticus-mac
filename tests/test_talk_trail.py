"""Native trail measurements; every executable runs only in the Tart VM."""
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from tests import run_swift, swift_motion


class TalkTrailTests(unittest.TestCase):
    def test_real_rate_circle(self):
        self.measure_circle()

    def measure_circle(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        pen = source[source.index('final class TalkPen:'):source.index('func boxWidth(')]
        pen = pen.replace('guard let p = CGEvent(source:nil)?.location else { return }', 'let p = inputLock.withLock { inputPoint }')
        hook = 'func draw(_ now: Double, stroke: Stroke?, snap: Snap? = nil) {'
        self.assertIn(hook, pen)
        pen = pen.replace('v.needsDisplay = true', 'v.needsDisplay = true; v.displayIfNeeded()')
        pen = pen.replace(hook, hook + '''
        let began = ProcessInfo.processInfo.systemUptime
        defer { frameTimes.append(began); workTimes.append(ProcessInfo.processInfo.systemUptime-began) }
''')
        pen = pen.replace('func sample() {', 'func sample() {\nlet tickBegan = ProcessInfo.processInfo.systemUptime\ndefer { tickTimes.append(ProcessInfo.processInfo.systemUptime-tickBegan) }')
        hook = 'points = Self.simplify(points,budget:96)'
        self.assertIn(hook, pen)   # a silent miss would leave geometryCounts empty and the bound below vacuous
        pen = pen.replace(hook, hook + '; geometryCounts.append(points.count)')
        result = run_swift(self, 'import AppKit\nfunc applySharing(_ w: NSWindow) {}\n' + swift_motion(source) +
                           source[source.index('final class DrawingPanel:'):source.index('struct DrawingShape:')] + '''
var geometryCounts: [Int] = []
let inputLock = NSLock()
var inputPoint = CGPoint(x:680,y:400)
var frameTimes: [Double] = [], workTimes: [Double] = [], inputTimes: [Double] = [], tickTimes: [Double] = []
''' + pen + '''
_ = NSApplication.shared
let pen = TalkPen(), began = ProcessInfo.processInfo.systemUptime
let driver = DispatchSource.makeTimerSource(flags:.strict,queue:DispatchQueue(label:"syntheticCursor",qos:.userInteractive))
driver.schedule(deadline:.now(),repeating:.nanoseconds(8_333_333),leeway:.nanoseconds(0))
driver.setEventHandler {
    let t = ProcessInfo.processInfo.systemUptime-began
    inputLock.withLock {
        inputTimes.append(t)
        inputPoint = CGPoint(x:500+180*cos(t*2*Double.pi),y:400+180*sin(t*2*Double.pi))
    }
}
driver.resume()
pen.start()
RunLoop.current.run(until:Date().addingTimeInterval(3))
driver.cancel(); pen.stop()
let inputCount = inputLock.withLock { inputTimes.count }
let gaps = zip(frameTimes,frameTimes.dropFirst()).map { ($1-$0)*1000 }.sorted()
let work = workTimes.map { $0*1000 }.sorted()
let ticks = tickTimes.map { $0*1000 }.sorted()
precondition(frameTimes.count >= 90 && inputCount >= 150,"trail missed its real-rate input")
precondition(!geometryCounts.isEmpty && geometryCounts.max()! <= 194,"unbounded stroke geometry")
let samples = pen.samples
var angles: [Double] = []
for i in 2..<samples.count {
    let a = samples[i-2], b = samples[i-1], c = samples[i]
    let u = CGPoint(x:b[1]-a[1],y:b[2]-a[2]), v = CGPoint(x:c[1]-b[1],y:c[2]-b[2])
    let lengths = hypot(u.x,u.y)*hypot(v.x,v.y)
    if lengths > 0 { angles.append(acos(Double(min(1,max(-1,(u.x*v.x+u.y*v.y)/lengths))))*180/Double.pi) }
}
let metrics: [String:Double] = [
    "path_points_max":Double(geometryCounts.max() ?? 0),"screen_hz":Double(NSScreen.main!.maximumFramesPerSecond),"input_hz":Double(inputCount)/3,"samples":Double(samples.count),"frames":Double(frameTimes.count),
    "frame_gap_p95_ms":gaps[Int(Double(gaps.count-1)*0.95)],"frame_gap_max_ms":gaps.last!,
    "sample_work_p95_ms":ticks[Int(Double(ticks.count-1)*0.95)],"sample_work_max_ms":ticks.last!,
    "work_p95_ms":work[Int(Double(work.count-1)*0.95)],"work_max_ms":work.last!,
    "sample_segment_angle_max_deg":angles.max() ?? 0
]
let data = try! JSONSerialization.data(withJSONObject:metrics,options:[.sortedKeys])
print("TRAIL_METRICS " + String(data:data,encoding:.utf8)!)
''', timeout=15)
        print(result, flush=True)

    def test_hold_claims_its_clicks(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        claims = source[source.index('    static func claims('):source.index('    func claimClicks()')]
        run_swift(self, 'import AppKit\nenum Pen {\n' + claims + '''}
var held = Set<Int64>()
precondition(Pen.claims(.leftMouseDown, button:0, holding:true, ours:false, claimed:&held),"a click while held kept the shortcut's ⌃ (a context menu)")
precondition(Pen.claims(.leftMouseDragged, button:0, holding:false, ours:false, claimed:&held),"a circle drag kept ⌃")
precondition(Pen.claims(.leftMouseUp, button:0, holding:false, ours:false, claimed:&held) && held.isEmpty,"the click's release kept ⌃")
precondition(!Pen.claims(.leftMouseDown, button:0, holding:false, ours:false, claimed:&held),"a click after release lost its own ⌃")
precondition(!Pen.claims(.leftMouseUp, button:0, holding:true, ours:false, claimed:&held),"a release of a click from before the hold was changed")
precondition(!Pen.claims(.leftMouseDown, button:0, holding:true, ours:true, claimed:&held) && held.isEmpty,"Atticus's own mark click was changed")
precondition(Pen.claims(.rightMouseDown, button:1, holding:true, ours:false, claimed:&held) && !Pen.claims(.leftMouseUp, button:0, holding:true, ours:false, claimed:&held))
''')

    def test_plip_smoothing_and_persistent_layers(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        pen = source[source.index('final class TalkPen:'):source.index('func boxWidth(')]
        pen = pen.replace('NSWorkspace.shared.accessibilityDisplayShouldReduceMotion', 'reduceMotion')
        run_swift(self, 'import AppKit\nfunc applySharing(_ w: NSWindow) {}\n' + swift_motion(source) +
                  source[source.index('final class DrawingPanel:'):source.index('struct DrawingShape:')] + 'var reduceMotion = false\n' + pen + '''
_ = NSApplication.shared
let samples = (0..<121).map { i -> [Double] in
    let t = Double(i)/120
    return [t,200+80*cos(t*2*Double.pi)+sin(Double(i)*2)*3,200+80*sin(t*2*Double.pi)]
}
let smoothed = TalkPen.smooth(samples)
for (i,s) in samples.enumerated() {
    let near = samples.filter { $0[0] >= s[0]-0.025 && $0[0] <= s[0]+0.025 }
    let x = near.map { $0[1] }.reduce(0,+)/Double(near.count)
    let y = near.map { $0[2] }.reduce(0,+)/Double(near.count)
    precondition(hypot(smoothed[i].x-x,smoothed[i].y-y) < 1e-8)
}
precondition(TalkPen.smooth([]).isEmpty)
precondition(TalkPen.smooth([[0,2,3]]) == [CGPoint(x:2,y:3)])
precondition(TalkPen.smooth([[0,2,3],[1,5,6]]) == [CGPoint(x:2,y:3),CGPoint(x:5,y:6)])
let points = TalkPen.resample(smoothed,step:3)
precondition(points.first == smoothed.first && points.last == smoothed.last)
for (a,b) in zip(points,points.dropFirst()) { precondition(hypot(a.x-b.x,a.y-b.y) <= 3.000001) }
let pen = TalkPen(); pen.start()
let display = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.main!
precondition(pen.timer?.preferredFrameRateRange.preferred == Float(min(120,max(60,display.maximumFramesPerSecond))),"trail ticks off another display's clock")
let fast: [[Double]] = (0..<240).map { i -> [Double] in [Double(i)/120,Double(i),0] }
let thinned: [[Double]] = TalkPen.thin(fast)
let spaced: Bool = zip(thinned,thinned.dropFirst().dropLast()).allSatisfy { (a: [Double], b: [Double]) -> Bool in b[0]-a[0] >= 1.0/60-0.002 }
precondition(spaced && thinned.count <= 121,"gesture capture exceeded its sample budget")
let ends: Bool = thinned.first! == fast.first! && thinned.last! == fast.last!
precondition(ends,"thinning lost the press or release point")
precondition(pen.windows.isEmpty,"stationary press drew a mark")
let p = CGEvent(source:nil)!.location, now = ProcessInfo.processInfo.systemUptime
pen.samples = [[now-0.1,p.x-10,p.y]]; pen.sample()
precondition(pen.windows.isEmpty,"trackpad jitter drew a mark")
pen.samples = [[now-0.5,p.x-100,p.y-100]]; pen.sample()
let view = pen.windows.first!.contentView as! TalkPen
let layers = view.layer!.sublayers!.count
precondition(view.inkFill.mask === view.ink && view.edgeFill.mask === view.edge && view.inkFill.superlayer === view.layer)
view.render(now+0.01)
precondition(view.layer!.sublayers!.count == layers,"each frame added layers")
precondition(view.layer!.animationKeys() == nil,"implicit frame animations")
for line in [view.ink, view.edge, view.inkFill, view.edgeFill] { precondition(line.animationKeys() == nil) }
// the trail's smoothing ends on the cursor itself and keeps a fast circle's radius (no hook, no notch at the head)
let circle: [[Double]] = (0...108).map { i -> [Double] in let t = Double(i)/120, a = t*4 * .pi; return [t,200+70*cos(a),200+70*sin(a)] }
let headed = TalkPen.smoothToHead(circle)
precondition(headed.last! == CGPoint(x:circle.last![1],y:circle.last![2]),"trail head left the cursor")
let drift = headed.dropFirst(8).map { abs(hypot($0.x-200,$0.y-200)-70) }.max()!   // the first 60 ms lack context; stroke() cuts there
precondition(drift < 0.6,"smoothing pulled the circle inward")   // one plain average: 1.2 px on this 880 px/s circle
// points go where the stroke turns, within budget: a sharp zigzag keeps its corners round
let zig = TalkPen.curve((0...40).map { i -> CGPoint in CGPoint(x:Double(i)*12,y:i % 2 == 0 ? 0 : 60) })
let kept = TalkPen.simplify(zig,budget:96)
precondition(kept.count <= 194 && kept.first == zig.first && kept.last == zig.last,"simplify broke its budget or lost an end")
precondition(TalkPen.simplify(Array(repeating:zig,count:20).flatMap { $0 },budget:96).count <= 194,"a long curly stroke broke the budget")
// both ends of the taper reach nothing: no stub at the tail
let taper = TalkPen.ribbon([CGPoint(x:0,y:0),CGPoint(x:100,y:0)],head:3,grow:0.9)
precondition(!taper.contains(CGPoint(x:0.5,y:1.5),using:.winding) && taper.contains(CGPoint(x:99,y:3.5),using:.winding),"tail stub or thin head")
// the fade runs along the stroke: nothing at the tail, full over the newest 35%
precondition(TalkPen.fade(0) == 0 && TalkPen.fade(0.65) == 1 && TalkPen.fade(1) == 1 && TalkPen.fade(0.3) < TalkPen.fade(0.5),"fade not along the stroke")
// the fade image runs top-down from the stroke's top-left, like the stroke and the layer it fills
let line = (0...46).map { CGPoint(x:4+Double($0)*2,y:4) }, lineTaper = TalkPen.taper(line,head:3,grow:0.9)
let fadeImage = TalkPen.field(line,along:lineTaper.along,radii:lineTaper.radii,size:CGSize(width:100,height:60))!.ink
var px = [UInt8](repeating:0,count:50*30*4)
CGContext(data:&px,width:50,height:30,bitsPerComponent:8,bytesPerRow:200,space:CGColorSpaceCreateDeviceRGB(),
          bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!.draw(fadeImage,in:CGRect(x:0,y:0,width:50,height:30))
precondition(fadeImage.width == 50 && fadeImage.height == 30 && px[(1*50+45)*4+3] > 200 && px[(28*50+45)*4+3] == 0,"fade image upside down")
precondition(px[(1*50+2)*4+3] < 40,"the tail end of the fade is not faint")
// a loop the reader would call a circle snaps; a there-and-back line, a small loop, an earlier or smaller one don't
func at60(_ pts: [CGPoint]) -> [[Double]] { pts.enumerated().map { [Double($0.offset)/60,Double($0.element.x),Double($0.element.y)] } }
let round = at60((0...60).map {   // one turn: the first close, as live, before the hand runs over its start
    i in let a = Double(i)/60*2 * .pi; return CGPoint(x:300+80*cos(a),y:200+60*sin(a)) }), roundEnd = round.last![0]+0.05
let snapLoop = TalkPen.closedLoop(round,now:roundEnd,from:0,than:0)
precondition(snapLoop != nil,"a drawn circle did not snap")
let back = at60((0...60).map { (i: Int) -> CGPoint in let out: Int = i < 30 ? i : 60-i; return CGPoint(x:300+Double(out)*8,y:200+Double(i%2)) })
precondition(TalkPen.closedLoop(back,now:back.last![0]+0.05,from:0,than:0) == nil,"a there-and-back line snapped")
let small = at60((0...66).map { i in let a = Double(i)/60*2 * .pi; return CGPoint(x:300+15*cos(a),y:200+15*sin(a)) })
precondition(TalkPen.closedLoop(small,now:small.last![0]+0.05,from:0,than:0) == nil,"a loop under MIN_LOOP_AREA snapped")
precondition(TalkPen.closedLoop(round,now:roundEnd,from:0,than:1e9) == nil,"a smaller loop replaced a bigger ring")
precondition(TalkPen.closedLoop(round,now:roundEnd,from:roundEnd-0.3,than:0) == nil,"a loop from before the ring snapped again")
// the ellipse keeps the loop's place and size, and both shapes match point for point for the morph
let shapes = TalkPen.snapShapes(snapLoop!)!
var ellipse: [CGPoint] = [], drawn = 0
shapes.to.applyWithBlock { e in if e.pointee.type != .closeSubpath { ellipse.append(e.pointee.points[0]) } }
shapes.from.applyWithBlock { e in if e.pointee.type != .closeSubpath { drawn += 1 } }
precondition(ellipse.count == 72 && drawn == 72,"morph shapes differ in count")
precondition(ellipse.allSatisfy { abs(pow(($0.x-300)/80,2)+pow(($0.y-200)/60,2)-1) < 0.12 },"the ellipse left the loop")
// after a snap the trail draws only what came after it, not the loop the ring replaced
let after = TalkPen.stroke(round,round.last![0],after:round.last![0]-0.05), whole = TalkPen.stroke(round,round.last![0])!
precondition(whole.box.width > 150 && (after == nil || after!.box.width < 60),"the trail redrew the loop the ring replaced")
// a stroke that crosses itself fills as one shape: no holes where it overlaps
let loop = TalkPen.curve((0...40).map { i in let t = Double(i)/40*2 * .pi; return CGPoint(x:200+120*sin(t),y:200+60*sin(2*t)) })
let ribbon = TalkPen.ribbon(loop,head:3,grow:0)
precondition(loop.dropFirst(loop.count/4).allSatisfy { ribbon.contains($0,using:.winding) },"crossing stroke left holes")
precondition(![CGPoint(x:100,y:200),CGPoint(x:300,y:200),CGPoint(x:200,y:150),CGPoint(x:200,y:250)].contains { ribbon.contains($0,using:.winding) },
             "the stroke filled the space around it")
// a snap shows once on the view, easing from the loop as drawn, under the live trail; Reduce Motion only fades it in
let held = TalkPen.Snap(id:1,from:shapes.from,to:shapes.to,area:1)
view.draw(now,stroke:nil,snap:held)
precondition(view.ringInk.path != nil && view.ringInk.opacity == 1 && view.ringInk.animation(forKey:"snap") != nil,"snap did not show")
precondition(view.layer!.sublayers!.firstIndex(of:view.ringInk)! < view.layer!.sublayers!.firstIndex(of:view.inkFill)!,"the ring covers the trail")
view.ringInk.removeAllAnimations(); view.draw(now+0.01,stroke:nil,snap:held)
precondition(view.ringInk.animation(forKey:"snap") == nil,"the same snap played twice")
reduceMotion = true
view.draw(now+0.02,stroke:nil,snap:TalkPen.Snap(id:2,from:shapes.from,to:shapes.to,area:1))
let still = view.ringInk.animation(forKey:"snap") as! CAAnimationGroup
precondition((still.animations!.first as! CABasicAnimation).fromValue as! CGPath == view.ringInk.path!,"Reduce Motion still morphed the ring")
reduceMotion = false
view.samples = [[now-1,p.x-100,p.y-100]] + (0..<60).map { [now-0.5+Double($0)/120,p.x,p.y] }
view.render(now)
precondition(view.ink.path == nil && view.edge.path == nil,"stopped tail did not draw back")
precondition(view.resting && view.glow.opacity == 1)
precondition(view.glow.animation(forKey:"grow") != nil && view.ripple.animation(forKey:"ripple") != nil)
view.render(now+0.01)
precondition(view.ripple.animationKeys()?.count ?? 0 <= 1,"rest added repeated ripples")
reduceMotion = true
view.resting = false; view.glow.removeAllAnimations(); view.ripple.removeAllAnimations()
view.render(now+0.02)
precondition(view.glow.opacity == 1 && view.glow.animation(forKey:"bloom") != nil)
precondition(view.glow.animation(forKey:"grow") == nil && view.ripple.animation(forKey:"ripple") == nil,
             "Reduce Motion still scaled or rippled")
pen.stop()
precondition(pen.timer == nil && pen.windows.isEmpty)
let stoppedCount = pen.samples.count
RunLoop.current.run(until:Date().addingTimeInterval(0.05))
precondition(pen.samples.count == stoppedCount,"sampling continued after release")
''')

    def test_trail_follows_sharing_preference(self):
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        prefs = source[source.index('enum Prefs'):source.index('func profileName(')]
        live = next(line for line in source.splitlines() if 'if k == "hideWhenSharing"' in line)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, ATTICUS_DIR=root):
            run_swift(self, 'import AppKit\nlet controlKey = 1, optionKey = 2\n' + prefs + swift_motion(source) +
                      source[source.index('final class DrawingPanel:'):source.index('struct DrawingShape:')] +
                      source[source.index('final class TalkPen:'):source.index('func boxWidth(')] + '''
_ = NSApplication.shared
let k = "hideWhenSharing"
func trail() -> [NSWindow] {
    let pen = TalkPen(), p = CGEvent(source:nil)!.location, now = ProcessInfo.processInfo.systemUptime
    pen.samples = [[now-0.5,p.x-100,p.y-100]]; pen.sample()
    precondition(!pen.windows.isEmpty)
    return pen.windows
}
precondition(trail().allSatisfy { $0.sharingType == .none },"trail ignored the default")
let shown = trail()
for enabled in [false, true, false] {
    Prefs.set(k, enabled)
''' + live + '''
    precondition(shown.allSatisfy { $0.sharingType == (enabled ? .none : .readOnly) },"live change missed the trail")
    precondition(trail().allSatisfy { $0.sharingType == (enabled ? .none : .readOnly) },"new trail missed the preference")
}
''')

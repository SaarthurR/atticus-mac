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
        hook = 'func draw(_ now: Double, stroke: Stroke?, ring: RingFrame? = nil) {'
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
let shapes = TalkPen.snapShapes(snapLoop!.points)!, ellipse = shapes.to
precondition(ellipse.count == 73 && shapes.from.count == 73 && ellipse.first == ellipse.last,"morph shapes differ in count, or the ring is open")
precondition(ellipse.allSatisfy { abs(pow(($0.x-300)/80,2)+pow(($0.y-200)/60,2)-1) < 0.12 },"the ellipse left the loop")
// matched: the ring starts where the loop starts, runs the way the hand went, its points evenly along it (none slides round)
precondition(hypot(ellipse[0].x-shapes.from[0].x,ellipse[0].y-shapes.from[0].y) < 12,"the ring starts away from where the loop starts")
precondition((TalkPen.signedArea(Array(ellipse.dropLast())) > 0) == (TalkPen.signedArea(shapes.from) > 0),"the ring runs against the hand")
let spacing = zip(ellipse,ellipse.dropFirst()).map { hypot($1.x-$0.x,$1.y-$0.y) }
precondition(spacing.max()!/spacing.min()! < 1.05,"ring points bunch where the ellipse is tight")
// the morph starts as the trail drew the loop: its points under the trail's ink, the part already let go at nothing
let held = TalkPen.snap(round,now:roundEnd,loop:snapLoop!,after:0,until:roundEnd-0.05,id:1)!, live = TalkPen.Ring(held,prior:nil)
let drawnTrail = TalkPen.stroke(round,roundEnd)!
precondition(held.level.first! == 0 && held.ink.first! == 0 && held.level.last! > 0.9 && held.ink.last! > 2.5,"the morph's ends do not match the trail's tail and head")
precondition(zip(held.from,held.level).filter { $0.1 > 0.5 }.allSatisfy { drawnTrail.ink.contains(CGPoint(x:$0.0.x-drawnTrail.box.minX,y:$0.0.y-drawnTrail.box.minY),using:.winding) },
             "the morph does not start where the trail is drawn")
let first = TalkPen.morph(held,into:live.shown,held.at,still:false)!, head = held.from.last!
precondition(first.ink.contains(CGPoint(x:head.x-first.box.minX,y:head.y-first.box.minY),using:.winding),"the morph lost the trail's head")
// a spring from rest, no pop: no visible overshoot, and no jump where it hands over to the held ring
let curve = stride(from:0.0,through:TalkPen.morphTime+0.05,by:1.0/120).map { TalkPen.morphed($0,still:false) }
precondition(curve[0] == 0 && curve[1] < 0.03 && curve.max()! < 1.03 && zip(curve,curve.dropFirst()).allSatisfy { abs($1-$0) < 0.09 },"the morph pops: \\(curve)")
// it lands on the live ring: dim, and as thin as the ring is while the hand circles
precondition(live.level == TalkPen.liveInk && live.radius == TalkPen.liveRadius,"a new ring does not start dim")
let last = TalkPen.morph(held,into:live.shown,held.at+TalkPen.morphTime-0.001,still:false)!
precondition(held.to.allSatisfy { last.ink.contains(CGPoint(x:$0.x-last.box.minX,y:$0.y-last.box.minY),using:.winding) },"the morph does not end on the ring")
precondition(!last.ink.contains(CGPoint(x:300+80+3.5-last.box.minX,y:200-last.box.minY),using:.winding),"the morph ends wider than the live ring")
// the exact spring step matches the morph's closed form, at 60 Hz or 120 Hz alike
var x = -1.0, v = 0.0
for _ in 0..<36 { (x,v) = TalkPen.spring(x,v,1.0/120) }
precondition(abs(1+x-TalkPen.morphed(0.3,still:false)) < 1e-9,"the spring step drifts from the morph's spring")
var y = -1.0, w = 0.0
for _ in 0..<60 { (y,w) = TalkPen.spring(y,w,1.0/60,damping:1) }
precondition(y < 0 && y > -0.01 && w > 0,"the critically damped step passed its target")
// after a snap the trail draws only what came after it, not the loop the ring replaced
let after = TalkPen.stroke(round,round.last![0],after:round.last![0]-0.05), whole = TalkPen.stroke(round,round.last![0])!
precondition(whole.box.width > 150 && (after == nil || after!.box.width < 60),"the trail redrew the loop the ring replaced")
// a stroke that crosses itself fills as one shape: no holes where it overlaps
let loop = TalkPen.curve((0...40).map { i in let t = Double(i)/40*2 * .pi; return CGPoint(x:200+120*sin(t),y:200+60*sin(2*t)) })
let ribbon = TalkPen.ribbon(loop,head:3,grow:0)
precondition(loop.dropFirst(loop.count/4).allSatisfy { ribbon.contains($0,using:.winding) },"crossing stroke left holes")
precondition(![CGPoint(x:100,y:200),CGPoint(x:300,y:200),CGPoint(x:200,y:150),CGPoint(x:200,y:250)].contains { ribbon.contains($0,using:.winding) },
             "the stroke filled the space around it")
// on the view: the morph draws under the live trail, then the ring takes over at the morph's end; a replaced ring fades under it
view.draw(held.at,stroke:nil,ring:live.frame(held.at,still:false))
precondition(view.morphInk.path != nil && view.ringInk.opacity == 0,"the morph did not start, or the ring showed over it")
let order = view.layer!.sublayers!
precondition(order.firstIndex(of:view.fadeInk)! < order.firstIndex(of:view.ringInk)! && order.firstIndex(of:view.ringInk)! < order.firstIndex(of:view.morphInkFill)! &&
             order.firstIndex(of:view.morphInkFill)! < order.firstIndex(of:view.inkFill)!,"the ring or morph covers the trail")
view.draw(held.at+0.3,stroke:nil,ring:live.frame(held.at+0.3,still:false))
precondition(view.morphInk.path != nil && view.ringInk.opacity == 0,"the morph ended early")
view.draw(held.at+TalkPen.morphTime+1/120,stroke:nil,ring:live.frame(held.at+TalkPen.morphTime+1/120,still:false))
precondition(view.ringInk.path != nil && abs(Double(view.ringInk.opacity)-TalkPen.liveInk) < 1e-6 && view.ringInk.lineWidth == 2*TalkPen.liveRadius && view.morphInk.path == nil,
             "the dim ring did not take over")
precondition([view.ringInk, view.ringEdge, view.morphInk, view.morphInkFill].allSatisfy { $0.animationKeys() == nil },"implicit snap animations")
var bright = live; bright.lit = 1
var next = held; next.id = 2; next.at += 2
let replacing = TalkPen.Ring(next,prior:bright.shown)
view.draw(next.at+0.1,stroke:nil,ring:replacing.frame(next.at+0.1,still:false))
precondition(view.fadeInk.opacity > 0.05 && view.fadeInk.opacity < 0.95 && view.ringInk.opacity == 0 && view.fadeInk.lineWidth == 4,"the replaced ring did not fade as the new one formed")
// pen up: the windows fade and the ring eases to full ink and width, not at once
view.draw(held.at+1,stroke:nil,ring:live.frame(held.at+1,still:false))
view.whiten()
let up = view.ringInk.animation(forKey:"opacity") as! CABasicAnimation
precondition(view.ringInk.opacity == 1 && view.ringInk.lineWidth == 4 && abs((up.fromValue as! Float)-Float(TalkPen.liveInk)) < 1e-6 && up.duration == Motion.slow,"pen up did not ease the ring to full")
view.ringInk.removeAllAnimations(); view.ringEdge.removeAllAnimations()
reduceMotion = true
view.draw(next.at+0.1,stroke:nil,ring:TalkPen.Ring(next,prior:nil).frame(next.at+0.1,still:true))
precondition(view.ringInk.opacity > 0.05 && view.ringInk.opacity < 0.35 && view.morphInk.path != nil,"Reduce Motion did not crossfade")
let fixed = TalkPen.Ring(next,prior:nil).shown
precondition(TalkPen.morph(next,into:fixed,next.at+0.1,still:true)!.box == TalkPen.morph(next,into:fixed,next.at,still:true)!.box,"Reduce Motion still moved the loop")
view.draw(next.at+Motion.base+1/120,stroke:nil,ring:TalkPen.Ring(next,prior:nil).frame(next.at+Motion.base+1/120,still:true))
precondition(abs(Double(view.ringInk.opacity)-TalkPen.liveInk) < 1e-6 && view.morphInk.path == nil,"Reduce Motion ring did not settle")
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

    def test_live_ring_follows_the_circling_hand(self):
        # A hand at 120 Hz: three turns while it drifts and grows, a pause, then round again near the ring. The ring
        # should follow its latest turn, stay dim while it circles, light after the pause, dim again on the resume,
        # and never pop, jitter, spin or turn over.
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        pen = source[source.index('final class TalkPen:'):source.index('func boxWidth(')]
        out = run_swift(self, 'import AppKit\nfunc applySharing(_ w: NSWindow) {}\n' + swift_motion(source) +
                        source[source.index('final class DrawingPanel:'):source.index('struct DrawingShape:')] + pen + '''
let hz = 120.0, turns = 3.0, pause = 0.8, again = 1.5
func centre(_ t: Double) -> CGPoint { CGPoint(x:400+20*min(t,turns),y:300+8*min(t,turns)) }   // drifts 20 pt and grows 12 pt a turn
func size(_ t: Double) -> Double { 70+12*min(t,turns) }
func hand(_ t: Double, _ i: Int, noisy: Bool) -> CGPoint {
    let a = 2*Double.pi*(t < turns ? t : t < turns+pause ? turns : t-pause), c = centre(t), r = size(t)
    func jitter(_ k: Double) -> Double { noisy ? 1.5*(2*abs((sin(Double(i)*12.9898+k)*43758.5453).truncatingRemainder(dividingBy:1))-1) : 0 }
    return CGPoint(x:c.x+r*cos(a)+jitter(0),y:c.y+0.8*r*sin(a)+jitter(7))
}
struct Tick { var t: Double, ring: TalkPen.Ring, frame: TalkPen.RingFrame }
func run(noisy: Bool, still: Bool) -> [Tick] {
    var samples: [[Double]] = [], ring: TalkPen.Ring? = nil, from = 0.0, ticks: [Tick] = []
    for i in 0...Int((turns+pause+again)*hz) {
        let t = Double(i)/hz, p = hand(t,i,noisy:noisy)
        samples.append([t,Double(p.x),Double(p.y)])
        TalkPen.advance(&ring,samples,now:t,trailFrom:&from,still:still)
        if let ring { ticks.append(Tick(t:t,ring:ring,frame:ring.frame(t,still:still))) }
    }
    return ticks
}
func middle(_ p: [CGPoint]) -> (c: CGPoint, r: Double) {
    let q = p.dropLast(), c = CGPoint(x:q.map(\\.x).reduce(0,+)/CGFloat(q.count),y:q.map(\\.y).reduce(0,+)/CGFloat(q.count))
    return (c,Double(q.map { hypot($0.x-c.x,$0.y-c.y) }.reduce(0,+))/Double(q.count))
}
func turn(_ end: Double) -> (c: CGPoint, r: Double) {   // the ellipse of the clean hand's turn up to `end`
    let e = TalkPen.ellipse((0...120).map { hand(end-1+Double($0)/120,0,noisy:false) })!
    return middle(TalkPen.ellipsePoints(e,nearest:(0...72).map { _ in CGPoint(x:e.cx,y:e.cy) },turns:[1]))
}
let ticks = run(noisy:true,still:false), clean = run(noisy:false,still:false), at = { (t: Double) in ticks.last { $0.t <= t+1e-9 }! }
let born = ticks[0].t, settled = ticks.filter { $0.frame.ring != nil }
precondition(born < 1.2 && ticks.allSatisfy { $0.ring.snap.id == 1 },"no ring, or circling round it snapped a second one")
// it follows the latest turn, not the first one or the whole history
for t in [1.95, 2.5, 2.95] {
    let ring = middle(at(t).ring.points), want = turn(t)
    precondition(hypot(ring.c.x-want.c.x,ring.c.y-want.c.y) < 8 && abs(ring.r/want.r-1) < 0.06,"the ring lags the hand's latest turn at \\(t): \\(ring) vs \\(want)")
}
// a turn's fit sways a few points with where it starts on a drifting loop; the spring trails it by about 0.1 s
let resting = at(turns+pause-0.05).ring, rest = middle(resting.points), lastTurn = turn(turns), firstTurn = turn(1)
precondition(zip(resting.points,resting.target).allSatisfy { hypot($1.x-$0.x,$1.y-$0.y) < 0.5 },"the ring did not settle on its fit in the pause")
precondition(hypot(rest.c.x-lastTurn.c.x,rest.c.y-lastTurn.c.y) < 6 && abs(rest.r/lastTurn.r-1) < 0.04,"the ring did not settle on the last turn: \\(rest) vs \\(lastTurn)")
precondition(hypot(rest.c.x-firstTurn.c.x,rest.c.y-firstTurn.c.y) > 30,"the ring stayed with the first turn")
// dim and thin while it circles; it lights, smoothly and only after a beat, once the hand stops; dims again on the resume
let circling = settled.filter { $0.t > born+0.8 && $0.t < turns }
precondition(!circling.isEmpty && circling.allSatisfy { $0.frame.ring!.level < TalkPen.liveInk+0.02 && $0.frame.ring!.radius < TalkPen.liveRadius+0.05 },"the ring is not dim while the hand circles")
let rise = settled.filter { $0.t >= turns && $0.t < turns+pause }.map { $0.frame.ring!.level }
precondition(at(turns+0.1).frame.ring!.level < TalkPen.liveInk+0.02,"the ring lit before the hand had stopped for a beat")
precondition(rise.last! > 0.98 && at(turns+pause-0.01).frame.ring!.radius > 1.98 && zip(rise,rise.dropFirst()).allSatisfy { $1 >= $0-1e-9 },"the ring did not light smoothly after the pause")
precondition(at(turns+0.55).frame.ring!.level > 0.9,"the ring lit too slowly")
let resumed = settled.filter { $0.t > turns+pause+0.5 }
precondition(!resumed.isEmpty && resumed.allSatisfy { $0.frame.ring!.level < TalkPen.liveInk+0.03 },"the ring did not dim again when the hand circled once more")
// no pop at 120 Hz: points, ink and width change a little each frame, from the morph's end on, across the pause and resume
var step = 0.0, ink = 0.0, width = 0.0, bend = 0.0, spin = 0.0, angle: [Double] = []
for (a,b) in zip(settled,settled.dropFirst()) {
    step = max(step,zip(a.ring.points,b.ring.points).map { Double(hypot($1.x-$0.x,$1.y-$0.y)) }.max()!)
    ink = max(ink,abs(b.frame.ring!.level-a.frame.ring!.level)); width = max(width,Double(abs(b.frame.ring!.radius-a.frame.ring!.radius)))
}
for (a,(b,c)) in zip(settled,zip(settled.dropFirst(),settled.dropFirst(2))) {
    bend = max(bend,zip(a.ring.points,zip(b.ring.points,c.ring.points)).map { Double(hypot($1.1.x-2*$1.0.x+$0.x,$1.1.y-2*$1.0.y+$0.y)) }.max()!)
}
for s in settled { let m = middle(s.ring.points).c, p = s.ring.points[0]; angle.append(Double(atan2(p.y-m.y,p.x-m.x))) }
for (a,b) in zip(angle,angle.dropFirst()) { spin = max(spin,abs(remainder(b-a,2*Double.pi))*180/Double.pi) }
let net = abs(remainder(angle.last!-angle.first!,2*Double.pi))*180/Double.pi
let sides = Set(ticks.map { TalkPen.signedArea(Array($0.ring.points.dropLast())) > 0 })
func off(_ p: CGPoint, _ line: [CGPoint]) -> Double {   // how far a point is from a ring's outline
    zip(line,line.dropFirst()).map { a, b -> Double in
        let d = CGPoint(x:b.x-a.x,y:b.y-a.y), u = max(0,min(1,((p.x-a.x)*d.x+(p.y-a.y)*d.y)/max(d.x*d.x+d.y*d.y,1e-9)))
        return Double(hypot(p.x-a.x-u*d.x,p.y-a.y-u*d.y))
    }.min()!
}
let noise = zip(ticks,clean).filter { $0.0.frame.ring != nil }.map { pair in pair.0.ring.points.map { off($0,pair.1.ring.points) }.max()! }.max()!
print("RING_METRICS step_px=\\(step) bend_px=\\(bend) ink=\\(ink) width_px=\\(width) spin_deg=\\(spin) net_deg=\\(net) noisy_vs_clean_px=\\(noise) born=\\(born)")
precondition(step < 1.5 && ink < 0.04 && width < 0.04,"the ring pops: step \\(step) px, ink \\(ink), width \\(width) a frame")
precondition(bend < 0.3,"the ring jitters: \\(bend) px a frame²")
precondition(sides.count == 1 && spin < 1 && net < 15,"the ring turned over or spun: \\(sides), \\(spin)° a frame, \\(net)° in all")
precondition(noise < 3,"a shaky hand moves the ring: \\(noise) px off the clean hand's")
// the morph hands over to the ring at its very end: its last frame is the ring's points, ink and width to 0.2%
let handover = ticks.last { $0.frame.ring == nil }!
precondition(TalkPen.morphed(handover.t-handover.ring.snap.at,still:false) > 0.998 && handover.frame.morph != nil,"the morph hands over before it reaches the ring")
// circling somewhere clearly new: a second ring forms there and the first fades as it does, no cut
var far: [[Double]] = [], farRing: TalkPen.Ring? = nil, farFrom = 0.0, replaced: TalkPen.RingFrame? = nil
for i in 0...Int(2.8*hz) {
    let t = Double(i)/hz, a = 2*Double.pi*t, c = t < 1.3 ? CGPoint(x:300,y:300) : CGPoint(x:700,y:300)
    far.append([t,Double(c.x)+80*cos(a),Double(c.y)+80*sin(a)])
    TalkPen.advance(&farRing,far,now:t,trailFrom:&farFrom,still:false)
    if let r = farRing, r.snap.id == 2, replaced == nil { replaced = r.frame(t+0.1,still:false) }
}
precondition(farRing?.snap.id == 2 && (replaced?.fading?.level ?? 0) > 0.05 && middle(replaced!.fading!.points).c.x < 400,"a loop somewhere new did not replace the ring, or the old one cut out")
// Reduce Motion: no motion; each new fit crossfades over the last, and dim and full are short crossfades
let still = run(noisy:true,still:true).filter { $0.t >= $0.ring.snap.at+Motion.base }
var fits = 0, stillInk = 0.0
for (a,b) in zip(still,still.dropFirst()) {
    if a.ring.points != b.ring.points { fits += 1; precondition(b.ring.fitAt == b.t && b.frame.fading != nil,"Reduce Motion moved the ring without a crossfade") }
    if let f = b.frame.fading { precondition(abs(f.level+b.frame.ring!.level-b.ring.level) < 1e-9 && f.points == b.ring.before!,"the crossfade does not add up") }
    stillInk = max(stillInk,abs(b.ring.level-a.ring.level))
}
precondition(fits >= 3 && stillInk < 0.08,"Reduce Motion: \\(fits) fits, ink \\(stillInk) a frame")
precondition(still.last!.ring.level < TalkPen.liveInk+0.03 && still.contains { $0.ring.level > 0.98 },"Reduce Motion did not dim and light")
''', timeout=120)
        print(out, flush=True)

    def test_circle_preview_setting(self):
        # Settings > Circle preview off: the trail still draws, a closed loop never forms a ring.
        source = (Path(__file__).parents[1] / 'Atticus.swift').read_text()
        self.assertIn('talkPen.ringOn = Prefs.bool("circlePreview"); talkPen.start()', source)
        self.assertIn('"circlePreview": true', source)
        run_swift(self, 'import AppKit\nfunc applySharing(_ w: NSWindow) {}\n' + swift_motion(source) +
                  source[source.index('final class DrawingPanel:'):source.index('struct DrawingShape:')] +
                  source[source.index('final class TalkPen:'):source.index('func boxWidth(')] + '''
_ = NSApplication.shared
func ring(_ on: Bool) -> Bool {
    let pen = TalkPen(), p = CGEvent(source:nil)!.location, now = ProcessInfo.processInfo.systemUptime
    pen.ringOn = on
    pen.samples = (0..<120).map { i in let a = 2*Double.pi*Double(i)/120
        return [now-1+Double(i)/120,p.x-80+80*cos(a),p.y+60*sin(a)] }   // one turn that ends where the cursor is
    pen.sample(); defer { pen.stop() }
    precondition(!pen.windows.isEmpty,"trail did not draw")
    return pen.ring != nil
}
precondition(ring(true),"loop did not form a ring")
precondition(!ring(false),"Circle preview off still formed a ring")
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

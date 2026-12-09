"""Headless tests of the production image matcher and layer offset math."""
from pathlib import Path
import unittest
from tests import run_swift

ROOT = Path(__file__).resolve().parents[1]

class DrawingFollowTests(unittest.TestCase):
    def test_translation_loss_return_and_window_delta(self):
        source = (ROOT / 'Atticus.swift').read_text()
        patch = source[source.index('struct DrawingPatch {'):source.index('final class DrawingFollow:')]
        movement = source[source.index('    static func movement(from'):source.index('    func linkFollowing()', source.index('    static func movement(from'))]
        view = source[source.index('    var origin = CGPoint.zero', source.index('final class DrawingView:')):source.index('    var visibleArea:', source.index('final class DrawingView:'))]
        run_swift(self, 'import Cocoa\nimport CoreVideo\n' + patch + '\nenum Geometry {\n' + movement + '}\nfinal class View: NSView {\n' + view + '\nvar hits: [(area: CGPath, step: Int, shape: Int)] = []\n}\n' + r'''
let w = 240, h = 180
var original = [UInt8](repeating:0,count:w*h)
// Smooth deterministic texture: unlike white noise, it survives the coarse search grid.
for y in 0..<h { for x in 0..<w {
    original[y*w+x] = UInt8((sin(Double(x)*0.13)*45 + cos(Double(y)*0.17)*45 + sin(Double(x+y)*0.09)*35 + 128).rounded())
} }
func shifted(_ dx: Int, _ dy: Int) -> [UInt8] {
    var result = [UInt8](repeating:0,count:w*h)
    for y in 0..<h { for x in 0..<w where x-dx >= 0 && x-dx < w && y-dy >= 0 && y-dy < h {
        result[y*w+x] = original[(y-dy)*w+x-dx]
    } }
    return result
}
var patch = DrawingPatch(original,width:w,height:h,at:CGPoint(x:100,y:90))!
precondition(patch.locate(original,width:w,height:h,wide:false) == .zero)
precondition(patch.locate(shifted(17,-23),width:w,height:h,wide:false) == CGPoint(x:17,y:-23))
precondition(patch.locate(shifted(-31,19),width:w,height:h,wide:true) == CGPoint(x:-31,y:19))
precondition(patch.locate([UInt8](repeating:0,count:w*h),width:w,height:h,wide:true) == nil)
precondition(patch.locate(original,width:w,height:h,wide:true) == .zero)
precondition(DrawingPatch([UInt8](repeating:100,count:w*h),width:w,height:h,at:CGPoint(x:100,y:90)) == nil)
var panes = original
let moved = shifted(17,-23)
for y in 0..<h { for x in 0..<120 { panes[y*w+x] = moved[y*w+x] } }
var sidebar = DrawingPatch(original,width:w,height:h,at:CGPoint(x:60,y:90))!
var mainPane = DrawingPatch(original,width:w,height:h,at:CGPoint(x:180,y:90))!
precondition(sidebar.locate(panes,width:w,height:h,wide:false) == CGPoint(x:17,y:-23))
precondition(mainPane.locate(panes,width:w,height:h,wide:false) == .zero)
precondition(DrawingPatch(original,width:w,height:h,at:CGPoint(x:2,y:2)) != nil)
// The real capture layout: luma in plane zero, with padded rows, never a packed width stride.
var buffer: CVPixelBuffer?
precondition(CVPixelBufferCreate(nil,w,h,kCVPixelFormatType_420YpCbCr8BiPlanarFullRange,
    [kCVPixelBufferBytesPerRowAlignmentKey:512] as CFDictionary,&buffer) == kCVReturnSuccess)
let b = buffer!
CVPixelBufferLockBaseAddress(b,[])
let bytes = CVPixelBufferGetBytesPerRowOfPlane(b,0)
precondition(bytes > w)
let base = CVPixelBufferGetBaseAddressOfPlane(b,0)!.assumingMemoryBound(to:UInt8.self)
let plane = UnsafeBufferPointer(start:base,count:bytes*h)
func fill(_ image: [UInt8]) {
    for y in 0..<h { for x in 0..<bytes { base[y*bytes+x] = x < w ? image[y*w+x] : 255 } }
}
fill(original)
var planar = DrawingPatch(plane,width:w,height:h,rowBytes:bytes,at:CGPoint(x:100,y:90))!
for hz in [60,120] {
    for frame in 0..<hz {
        let dy = Int((35*sin(Double(frame)/Double(hz)*2*Double.pi)).rounded())
        fill(shifted(0,dy))
        precondition(planar.locate(plane,width:w,height:h,rowBytes:bytes,wide:frame == 0) == CGPoint(x:0,y:dy))
    }
}
// Sudden motion beyond the small steady-scroll search retries locally on the same frame.
fill(shifted(0,35))
precondition(planar.locate(plane,width:w,height:h,rowBytes:bytes,wide:false) == CGPoint(x:0,y:35))
fill(original)
precondition(planar.locate(plane,width:w,height:h,rowBytes:bytes,wide:false) == .zero)
fill(shifted(0,60))
precondition(planar.locate(plane,width:w,height:h,rowBytes:bytes,wide:false) == CGPoint(x:0,y:60))
fill(original)
precondition(planar.locate(plane,width:w,height:h,rowBytes:bytes,wide:false) == .zero)
precondition(planar.locate([UInt8](repeating:0,count:12),width:w,height:h,wide:false) == nil)
CVPixelBufferUnlockBaseAddress(b,[])

let frame = CGRect(x:100,y:200,width:800,height:600)
precondition(Geometry.movement(from:frame,to:frame.offsetBy(dx:-35,dy:27)) == CGPoint(x:-35,y:27))
precondition(Geometry.movement(from:frame,to:CGRect(x:100,y:200,width:801,height:600)) == nil)
let view = View(frame:frame); view.wantsLayer = true
let mark = CALayer(), label = CALayer(), board = CALayer()
mark.name = "0:0"; label.name = "0:1"
view.layer!.addSublayer(mark); view.layer!.addSublayer(label); view.layer!.addSublayer(board)
view.trackingLayers = ["0:0":mark,"0:1":label]
view.originalHits = [(CGPath(rect:CGRect(x:50,y:60,width:20,height:30),transform:nil),0,0)]
view.follow(window:CGPoint(x:-35,y:27),content:["0:0":CGPoint(x:17,y:-23),"0:1":CGPoint(x:17,y:-23)],hidden:[],clip:CGRect(x:0,y:0,width:800,height:600))
precondition(mark.affineTransform().tx == -18 && mark.affineTransform().ty == 4)
precondition(label.affineTransform() == mark.affineTransform())
precondition(board.affineTransform().tx == -35 && board.affineTransform().ty == 27)
precondition(view.hits[0].area.boundingBoxOfPath == CGRect(x:32,y:64,width:20,height:30))

let mask = mark.mask
for dy in 0..<120 {
    view.follow(window:CGPoint(x:4,y:3),content:["0:0":CGPoint(x:0,y:dy)],hidden:[],clip:CGRect(x:0,y:0,width:800,height:600))
    precondition(mark.mask === mask)
    precondition(mark.affineTransform().ty == CGFloat(dy+3))
    precondition(mark.animationKeys()?.isEmpty != false)
}
view.follow(window:.zero,content:[:],hidden:["0:0"],clip:nil)
precondition(mark.isHidden && view.hits.isEmpty && !label.isHidden)
print("translation, loss, return, blank rejection, window movement, labels, hit areas, floating board: PASS")
''')

    def test_scroll_diagnostics(self):
        source = (ROOT / 'Atticus.swift').read_text()
        patch = source[source.index('struct DrawingPatch {'):source.index('final class DrawingFollow:')]
        import subprocess
        from unittest.mock import patch as mock_patch
        run = subprocess.run
        def optimized(args, **kwargs):
            if args[0] == 'swiftc': args = [args[0], '-O', *args[1:]]
            return run(args, **kwargs)
        with mock_patch('subprocess.run', side_effect=optimized):
            output = run_swift(self, 'import Cocoa\n' + patch + r'''
let w = 320, h = 600
let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:w,pixelsHigh:1200,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
NSColor.white.setFill(); NSRect(x:0,y:0,width:w,height:1200).fill()
var random: UInt64 = 42
for row in 0..<80 {
    let words = ["the", "quick", "fox", "reads", "page", "and", "follows", "ink", "window", "scroll", "mouse", "trackpad", "marks"]
    let text = (0..<9).map { _ -> String in
        random = random &* 6364136223846793005 &+ 1
        return words[Int(random >> 32) % words.count]
    }.joined(separator:" ")
    (text as NSString).draw(at:NSPoint(x:8,y:row*15),withAttributes:[.font:NSFont.monospacedSystemFont(ofSize:11,weight:.regular),.foregroundColor:NSColor.black])
}
NSGraphicsContext.restoreGraphicsState()
let bytes = bitmap.bitmapData!
func frame(_ dy: Int, hover: Bool = false) -> [UInt8] {
    var result = [UInt8](repeating:255,count:w*h)
    for y in 0..<h { for x in 0..<w {
        let sy = y-dy+300
        if sy >= 0 && sy < 1200 { result[y*w+x] = bytes[sy*bitmap.bytesPerRow+x*4] }
        if hover && x >= 90 && x < 138 && y >= 276+dy && y < 324+dy { result[y*w+x] = UInt8(max(0,Int(result[y*w+x])-35)) }
    } }
    return result
}
let original = frame(0)
for (name, steps) in [("trackpad",[2,4,8,12,20,-2,-8,-20,0]),("wheel",[60,-60,100,-100,200,-200,0]),("hover",[0,0,0]),("edge",[-260,-280,-290,-300,-330,0])] {
    var p = DrawingPatch(original,width:w,height:h,at:CGPoint(x:114,y:300))!
    var misses = 0, wrong = 0, hidden = 0
    let frames = steps.enumerated().map { frame($0.element,hover:name == "hover" && $0.offset == 1) }
    let started = Date()
    for (index, dy) in steps.enumerated() {
        let offset = p.locate(frames[index],width:w,height:h,wide:false)
        if offset == nil { misses += 1 }
        else if offset != CGPoint(x:0,y:dy) { wrong += 1 }
        if p.hidden(afterMiss:offset == nil,now:Double(index)/60) { hidden += 1 }
        // Tracking holds a patch up to a quarter past the window edge, no further: fewer pixels cannot pin it down.
        if name == "edge" && dy > -290 { precondition(offset == CGPoint(x:0,y:dy)) }
        if name == "edge" && dy < -290 { precondition(offset == nil) }
        if name == "hover" { precondition(hidden == 0) }
    }
    print("\(name): frames=\(steps.count) misses=\(misses) wrong=\(wrong) hidden=\(hidden) ms=\(Date().timeIntervalSince(started)*1000)")
}
do {
    var p = DrawingPatch(original,width:w,height:h,at:CGPoint(x:114,y:300))!
    precondition(p.locate(frame(-270),width:w,height:h,wide:false) == CGPoint(x:0,y:-270))
    let gone = frame(-400)
    for tick in 0...15 {
        let offset = p.locate(gone,width:w,height:h,wide:false)
        precondition(offset == nil)
        let hidden = p.hidden(afterMiss:offset == nil,now:Double(tick)/60)
        precondition(hidden == (tick >= 12))
    }
    let back = p.locate(original,width:w,height:h,wide:false)
    precondition(back == .zero && !p.hidden(afterMiss:back == nil,now:0.27))
    // Two equally good candidates must stay rejected, including in the axis retry.
    var duplicate = [UInt8](repeating:255,count:w*h)
    let seed = DrawingPatch(original,width:w,height:h,at:CGPoint(x:114,y:300))!
    for y in 0..<48 { for x in 0..<48 {
        duplicate[(216+y)*w+90+x] = seed.pixels[y*48+x]
        duplicate[(336+y)*w+90+x] = seed.pixels[y*48+x]
    } }
    var ambiguous = seed
    precondition(ambiguous.locate(duplicate,width:w,height:h,wide:false) == nil)
}
let smooth = (0..<120).map { frame(Int((40*sin(Double($0)*Double.pi/60)).rounded())) }
var smoothPatch = DrawingPatch(original,width:w,height:h,at:CGPoint(x:114,y:300))!
let start = Date()
// Dense text between coarse grid steps still tracks every frame.
for _ in 0..<20 { for image in smooth { precondition(smoothPatch.locate(image,width:w,height:h,wide:false) != nil) } }
print("smooth: 2400 frames ms=\(Date().timeIntervalSince(start)*1000)")
''', timeout=30)
        print(output)
        self.assertIn('trackpad: frames=9 misses=0 wrong=0 hidden=0', output)
        self.assertIn('wheel: frames=7 misses=0 wrong=0 hidden=0', output)

    def test_page_out_and_back_never_drifts_or_jumps_rows(self):
        source = (ROOT / 'Atticus.swift').read_text()
        patch = source[source.index('struct DrawingPatch {'):source.index('final class DrawingFollow:')]
        import subprocess
        from unittest.mock import patch as mock_patch
        run = subprocess.run
        def optimized(args, **kwargs):
            if args[0] == 'swiftc': args = [args[0], '-O', *args[1:]]
            return run(args, **kwargs)
        with mock_patch('subprocess.run', side_effect=optimized):
            output = run_swift(self, 'import Cocoa\n' + patch + r'''
// A page in points drawn at 2 px/pt, captured at 0.5 px/pt through a box filter, so scroll lands between capture pixels.
let pageW = 1000, pageH = 2000, winH = 800, ppp = 2, capScale = 0.5
let pw = pageW*ppp, ph = pageH*ppp
let rep = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pw,pixelsHigh:ph,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:rep)
let flip = NSAffineTransform(); flip.translateX(by:0,yBy:CGFloat(ph)); flip.scaleX(by:CGFloat(ppp),yBy:-CGFloat(ppp)); flip.concat()
NSColor.white.setFill(); NSRect(x:0,y:0,width:pageW,height:pageH).fill()
func text(_ s: String, _ x: Double, _ y: Double, _ size: Double, bold: Bool = false, color: NSColor = .black) {
    NSGraphicsContext.saveGraphicsState()
    let t = NSAffineTransform(); t.translateX(by:x,yBy:y+size); t.scaleX(by:1,yBy:-1); t.concat()
    NSAttributedString(string:s,attributes:[.font:NSFont.systemFont(ofSize:size,weight:bold ? .bold : .regular),.foregroundColor:color]).draw(at:.zero)
    NSGraphicsContext.restoreGraphicsState()
}
var seed: UInt64 = 7
let words = ["find","your","phone","tablet","laptop","watch","or","help","locate","family","sharing","devices","the","sound","map","lost","mode"]
func para(_ y: Double, lines: Int) { for l in 0..<lines { text((0..<11).map { _ -> String in seed = seed &* 6364136223846793005 &+ 1442695040888963407; return words[Int(seed >> 33)%words.count] }.joined(separator:" "),180,y+Double(l)*22,15,color:.darkGray) } }
text("Find Devices",330,110,46,bold:true)
para(185,lines:2)
NSColor.systemBlue.setFill(); NSBezierPath(roundedRect:NSRect(x:440,y:260,width:120,height:40),xRadius:20,yRadius:20).fill()
text("Sign In",470,268,17,bold:true,color:.white)
// Near-duplicate rows: same card, same icon, names differing by a few letters.
let names = ["Phone 15 Pro","Phone 15","Tablet Air","Laptop Air","Laptop Pro","Watch","Buds Pro","Buds","Tablet mini","Desktop","Phone 14","Buds Fit"]
for (i,n) in names.enumerated() {
    let y = 620+Double(i)*86
    NSColor(white:0.95,alpha:1).setFill(); NSBezierPath(roundedRect:NSRect(x:150,y:y,width:700,height:72),xRadius:12,yRadius:12).fill()
    NSColor.systemGray.setFill(); NSBezierPath(ovalIn:NSRect(x:168,y:y+14,width:44,height:44)).fill()
    text(n,230,y+12,18,bold:true); text("Last seen \(2+i) minutes ago",230,y+40,13,color:.gray)
}
para(1700,lines:12)
NSGraphicsContext.restoreGraphicsState()
let data = rep.bitmapData!, rb = rep.bytesPerRow
var integral = [Int](repeating:0,count:(pw+1)*(ph+1))
for y in 0..<ph {
    var row = 0
    for x in 0..<pw { let o = y*rb+x*4; row += (Int(data[o])*299+Int(data[o+1])*587+Int(data[o+2])*114)/1000; integral[(y+1)*(pw+1)+x+1] = integral[y*(pw+1)+x+1]+row }
}
let cw = Int(Double(pageW)*capScale), ch = Int(Double(winH)*capScale), block = Int(Double(ppp)/capScale)
func capture(_ scroll: Double) -> [UInt8] {
    var out = [UInt8](repeating:255,count:cw*ch)
    let oy = Int((scroll*Double(ppp)).rounded())
    for y in 0..<ch { for x in 0..<cw {
        let x0 = x*block, y0 = y*block+oy
        guard y0+block <= ph else { continue }
        out[y*cw+x] = UInt8((integral[(y0+block)*(pw+1)+x0+block]-integral[y0*(pw+1)+x0+block]-integral[(y0+block)*(pw+1)+x0]+integral[y0*(pw+1)+x0])/(block*block))
    } }
    return out
}
func trackpad(_ distance: Double, frames: Int) -> [Double] {
    let shape = (0..<frames).map { i -> Double in let t = Double(i)/Double(frames); return t < 0.25 ? t/0.25 : exp(-(t-0.25)*5) }
    let sum = shape.reduce(0,+)
    return shape.map { $0/sum*distance }
}
func wheel(_ distance: Double, tick: Double) -> [Double] {
    let ease = [0.3,0.25,0.18,0.12,0.09,0.06], ticks = Int((abs(distance)/tick).rounded()), sign = distance < 0 ? -1.0 : 1.0
    var v = [Double](repeating:0,count:ticks*5+6)
    for k in 0..<ticks { for (j,e) in ease.enumerated() { v[k*5+j] += e*tick*sign } }
    return v
}
func still(_ n: Int) -> [Double] { [Double](repeating:0,count:n) }
var pad = still(5), roll = still(5)
for k in 0..<3 {
    let d = 700+Double(k)*150
    pad += trackpad(d,frames:50+k*10)+still(20)+trackpad(-d+Double(k*7),frames:55+k*8)+still(25)
    roll += wheel(d,tick:[40,57,100][k])+still(15)+wheel(-d,tick:[40,57,100][k])+still(25)
}
let targets: [(String,CGPoint,Bool)] = [("heading",CGPoint(x:470,y:135),true),("signin",CGPoint(x:500,y:280),true),("rowname",CGPoint(x:290,y:642),false),("faintrow",CGPoint(x:400,y:656),false)]
for (name,anchor,distinct) in targets { for (script,steps) in [("trackpad",pad),("wheel",roll)] {
    var scroll = 0.0
    var p = DrawingPatch(capture(0),width:cw,height:ch,at:CGPoint(x:anchor.x*capScale,y:anchor.y*capScale))!
    var nextRecovery = 0.0, reported = CGPoint.zero, shown = true, wrong = 0, worst = 0.0, hiddenInView = 0
    for (frame,v) in steps.enumerated() {
        scroll = (min(Double(pageH-winH),max(0,scroll+v))*Double(ppp)).rounded()/Double(ppp)
        let image = capture(scroll), now = Double(frame+1)/60
        let wide = now >= nextRecovery
        if wide { nextRecovery = now+1 }
        var offset = p.locate(image,width:cw,height:ch,wide:false)
        if offset == nil && wide { offset = p.locate(image,width:cw,height:ch,wide:true) }
        let hide = p.hidden(afterMiss:offset == nil,now:now)
        if let offset { reported = CGPoint(x:offset.x/capScale,y:offset.y/capScale); shown = true } else if hide { shown = false }
        let y = anchor.y-scroll, error = hypot(reported.x,reported.y+scroll)
        if offset != nil { worst = max(worst,error); if error > 2 || y < 0 || y > Double(winH) { wrong += 1 } }
        if !shown && y > 60 && y < Double(winH)-60 { hiddenInView += 1 }
    }
    let final = hypot(reported.x,reported.y+scroll)
    print("\(name) \(script): frames=\(steps.count) wrong=\(wrong) worst=\(worst) final=\(final) shown=\(shown) hiddenInView=\(hiddenInView)")
    // A re-acquired mark is exactly on its content or hidden: never on a neighbour, never parked at the window edge.
    precondition(wrong == 0)
    if distinct { precondition(shown && final <= 1 && hiddenInView < steps.count/20) }
    else { precondition(!shown || final <= 1) }
} }
print("PAGE PASS")
''', timeout=120)
        print(output)
        self.assertIn('PAGE PASS', output)

    def test_prediction_never_leaves_content_for_more_than_two_frames(self):
        source = (ROOT / 'Atticus.swift').read_text()
        motion = source[source.index('struct DrawingMotion {'):source.index('final class DrawingFollow:')]
        output = run_swift(self, 'import Cocoa\n' + motion + r'''
// Content moves per display frame; each capture is measured two frames later, as in the live pipeline.
let frame = 1.0/60
func profile(_ steps: [Double], drop: Int = 0) -> (worse: Int, run: Int, predicted: Double, plain: Double) {
    var truth = [0.0]
    for v in steps { truth.append(truth.last!+v) }
    truth += [Double](repeating:truth.last!,count:10)
    var motion = DrawingMotion(.zero,at:0)
    var worse = 0, run = 0, longest = 0, predicted = 0.0, plain = 0.0
    for n in 2..<truth.count {
        let measured = n-2
        if drop == 0 || measured % drop != drop-1 { motion.measure(CGPoint(x:0,y:truth[measured]),at:Double(measured)*frame) }
        let mark = motion.offset(at:Double(n)*frame,frame:frame).y
        let off = abs(mark-truth[n]), held = abs(motion.offset.y-truth[n])
        predicted += off; plain += held
        // Off the content: prediction put the mark farther from the content than the last match did.
        if off > held+3 { worse += 1; run += 1; longest = max(longest,run) } else { run = 0 }
    }
    return (worse,longest,predicted,plain)
}
let ease = [0.3,0.25,0.18,0.12,0.09,0.06]
var smoothWheel = [Double](repeating:0,count:46)
for k in 0..<8 { for (j,e) in ease.enumerated() { smoothWheel[k*5+j] += e*80 } }
var jumps: [Double] = []
for _ in 0..<6 { jumps += [100]+[Double](repeating:0,count:7) }
let trackpad = (0..<60).map { i -> Double in let t = Double(i)/60; return 40*(t < 0.25 ? t/0.25 : exp(-(t-0.25)*5)) }
let cases: [(String,[Double],Int)] = [("trackpad",trackpad,0),("smooth wheel",smoothWheel,0),("abrupt stop",[Double](repeating:25,count:30),0),
    ("line jumps",jumps,0),("reversal",[Double](repeating:18,count:20)+[Double](repeating:-18,count:20),0),("dropped captures",trackpad,4)]
for (name,steps,drop) in cases {
    let r = profile(steps,drop:drop)
    print("\(name): worse=\(r.worse) longest=\(r.run) predicted=\(Int(r.predicted)) plain=\(Int(r.plain))")
    precondition(r.run <= 2)
    if name != "line jumps" { precondition(r.predicted < r.plain) } else { precondition(r.worse == 0) }
}
print("PREDICTION PASS")
''')
        print(output)
        self.assertIn('PREDICTION PASS', output)

    def test_follow_targets_the_window_under_the_marks(self):
        source = (ROOT / 'Atticus.swift').read_text()
        under = source[source.index('    static func window(under points:'):source.index('    static func currentFrame(')]
        run_swift(self, 'import Cocoa\nstruct DrawingWindow { let pid: Int32, windowID: String, windowFrame: [Double] }\nenum ScreenDrawing {\n' + under + '}\n' + r'''
func window(_ id: Int, layer: Int, _ r: CGRect, alpha: Double = 1) -> [String:Any] {
    [kCGWindowNumber as String:NSNumber(value:id),kCGWindowLayer as String:layer,kCGWindowAlpha as String:alpha,
     kCGWindowOwnerPID as String:NSNumber(value:id*10),kCGWindowBounds as String:r.dictionaryRepresentation]
}
// Front to back: a system prompt above everything, an invisible layer-0 sheet, an unrelated window, then the page.
let list = [window(1,layer:1000,CGRect(x:500,y:300,width:260,height:296)),window(2,layer:0,CGRect(x:0,y:0,width:2000,height:2000),alpha:0),
            window(3,layer:0,CGRect(x:900,y:600,width:400,height:300)),window(4,layer:0,CGRect(x:100,y:100,width:1200,height:900))]
let page = ScreenDrawing.window(under:[CGPoint(x:600,y:400),CGPoint(x:620,y:410),CGPoint(x:1000,y:700)],in:list)!
precondition(page.windowID == "4" && page.pid == 40 && page.windowFrame == [100,100,1200,900])
precondition(ScreenDrawing.window(under:[CGPoint(x:5000,y:5000)],in:list) == nil)
print("UNDER PASS")
''')

    def test_miss_grace_and_return(self):
        source = (ROOT / 'Atticus.swift').read_text()
        patch = source[source.index('struct DrawingPatch {'):source.index('final class DrawingFollow:')]
        run_swift(self, 'import Cocoa\n' + patch + r'''
let w = 160, h = 160
let image = (0..<w*h).map { UInt8(($0*17 + $0/w*31) % 251) }
var p = DrawingPatch(image,width:w,height:h,at:CGPoint(x:80,y:80))!
precondition(!p.hidden(afterMiss:true,now:1))
precondition(!p.hidden(afterMiss:false,now:1.016)) // One rejected frame never hides.
precondition(!p.hidden(afterMiss:true,now:2))
precondition(!p.hidden(afterMiss:true,now:2.199))
precondition(p.hidden(afterMiss:true,now:2.201)) // Lost/replaced content expires.
precondition(!p.hidden(afterMiss:false,now:2.217)) // One match restores it.
precondition(!p.hidden(afterMiss:true,now:3)) // Recovery reset the grace clock.
''')
        self.assertIn('patch.hidden(afterMiss:offset == nil,now:now)', source)
        self.assertIn('if hide { hidden.insert(key) }', source)

    def test_empty_anchors_stop_existing_capture(self):
        source = (ROOT / 'Atticus.swift').read_text()
        start = source.index('    func start(_ target: DrawingWindow, anchors:')
        body = source[start:source.index('        let token = generation', start)]
        motion = source[source.index('struct DrawingMotion {'):source.index('final class DrawingFollow:')]
        run_swift(self, 'import Cocoa\n' + motion + r'''
struct DrawingWindow { let windowID: String; let bounds: CGRect }
func CGPreflightScreenCaptureAccess() -> Bool { false }
final class Follow {
    let queue = DispatchQueue(label:"fixture")
    var stream: Int? = 1, targetID: String? = "1", stopped = 0
    var anchors: [String:CGPoint] = [:], bases: [String:CGPoint] = [:]
    var revision = 0, captureRevision = 0
    var seeded = Set<String>(), scale: CGFloat = 1
    var changed: (([String:DrawingMotion],Set<String>) -> Void)?
    func stop() { stopped += 1; stream = nil; targetID = nil }
''' + body + '}\n}\n' + r'''
let follow = Follow()
let target = DrawingWindow(windowID:"1",bounds:CGRect(x:0,y:0,width:800,height:600))
follow.start(target,anchors:["0:0":CGPoint(x:100,y:100)],baseline:[:])
precondition(follow.stopped == 0 && follow.stream == 1)
follow.start(target,anchors:[:],baseline:[:])
precondition(follow.stopped == 1 && follow.stream == nil)
''')

    def test_display_frame_combines_motion_and_rejects_invalid_window(self):
        source = (ROOT / 'Atticus.swift').read_text()
        start = source.index('    @objc func followFrame(_ link: CADisplayLink)')
        frame = source[start:source.index('    func tick()', start)].replace('@objc func followFrame(_ link: CADisplayLink)', 'func followFrame(_ link: Link)')
        movement = source[source.index('    static func movement(from'):source.index('    // Keep AX/guide work')]
        motion = source[source.index('struct DrawingMotion {'):source.index('final class DrawingFollow:')]
        run_swift(self, 'import Cocoa\n' + motion + r'''
struct Link { var timestamp: Double, targetTimestamp: Double }
struct DrawingWindow {
    let pid: Int32, windowID: String, windowFrame: [Double]
    var bounds: CGRect { CGRect(x:windowFrame[0],y:windowFrame[1],width:windowFrame[2],height:windowFrame[3]) }
}
final class Drawing: NSObject {
    var target: DrawingWindow? = DrawingWindow(pid:1,windowID:"1",windowFrame:[100,100,800,600])
    static var nextFrame: CGRect? = CGRect(x:100,y:100,width:800,height:600)
    static func currentFrame(_ target: DrawingWindow) -> CGRect? { nextFrame }
    var windowDelta = CGPoint.zero, followDirty = false
    var motions: [String:DrawingMotion] = [:], contentOffsets: [String:CGPoint] = [:]
    var hit: CGRect? = CGRect(x:120,y:130,width:20,height:20)
    var calloutPanel: NSPanel?
    var calloutLayout: (card: CGRect, side: Int)? = (CGRect(x:200,y:200,width:100,height:100),0)
    var applied = 0, linked = 0, cleared = false, message = ""
    lazy var status: ((String) -> Void)? = { [weak self] in self?.message = $0 }
    func clear() { cleared = true; target = nil }
    func applyFollow() { applied += 1 }
    func linkFollowing() { linked += 1 }
''' + movement + frame + '}\n' + r'''
let d = Drawing()
let link = Link(timestamp:0,targetTimestamp:1/60)
d.followFrame(link); precondition(d.applied == 0)
// A queued scroll offset and window movement share one render, not two competing transforms.
d.followDirty = true
Drawing.nextFrame = CGRect(x:110,y:115,width:800,height:600)
d.followFrame(link)
precondition(d.applied == 1 && !d.followDirty && d.linked == 1)
precondition(d.windowDelta == CGPoint(x:10,y:15))
precondition(d.target!.bounds == Drawing.nextFrame!)
precondition(d.hit!.origin == CGPoint(x:130,y:145))
precondition(d.calloutLayout!.card.origin == CGPoint(x:210,y:215))
d.followFrame(link); precondition(d.applied == 1)
Drawing.nextFrame = CGRect(x:110,y:115,width:801,height:600)
d.followFrame(link); precondition(d.cleared && !d.message.isEmpty && d.applied == 1)
// Between captures a moving mark is drawn where its content will be when this frame shows, then settles when captures stop.
let moving = Drawing(); Drawing.nextFrame = CGRect(x:100,y:100,width:800,height:600)
moving.motions = ["0:0":DrawingMotion(CGPoint(x:0,y:-100),at:1)]
moving.motions["0:0"]!.measure(CGPoint(x:0,y:-110),at:1+1/60)
moving.motions["0:0"]!.measure(CGPoint(x:0,y:-120),at:1+2/60)
moving.followFrame(Link(timestamp:1+3/60,targetTimestamp:1+4/60))
precondition(moving.applied == 1 && abs(moving.contentOffsets["0:0"]!.y+140) < 0.001)
moving.followFrame(Link(timestamp:1+5/60,targetTimestamp:1+6/60))
precondition(moving.applied == 2 && moving.contentOffsets["0:0"] == CGPoint(x:0,y:-120))
moving.followFrame(Link(timestamp:1+6/60,targetTimestamp:1+7/60)); precondition(moving.applied == 2)
let missing = Drawing(); Drawing.nextFrame = nil
missing.followFrame(link); precondition(missing.cleared && !missing.message.isEmpty)
''')

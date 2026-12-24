#!/bin/bash
# Mac tests only: make a fresh GitHub Mac behave like a user's. Every change here is to that throwaway machine.
set -e
# GitHub's images turn on Reduce Motion, so tests of animations would see none.
defaults write com.apple.universalaccess reduceMotion -bool false
# A fixture that fails can crash, and "Atticus quit unexpectedly" would then sit in front of every later test's windows.
defaults write com.apple.CrashReporter DialogType none
killall cfprefsd universalaccessd 2>/dev/null || true
# Nobody is there to click "Atticus wants to control Google Chrome": allow Chrome for whatever GitHub already allows to control Finder.
for db in "$HOME/Library/Application Support/com.apple.TCC/TCC.db" "/Library/Application Support/com.apple.TCC/TCC.db"; do
  sudo sqlite3 "$db" "CREATE TEMP TABLE t AS SELECT * FROM access WHERE service='kTCCServiceAppleEvents' AND indirect_object_identifier='com.apple.finder';
    UPDATE t SET indirect_object_identifier='com.google.Chrome', indirect_object_code_identity=NULL;
    INSERT OR REPLACE INTO access SELECT * FROM t; SELECT 'Chrome control allowed for ' || client FROM t;"
done
killall tccd 2>/dev/null || true
sudo killall tccd 2>/dev/null || true
# macOS asks once per program whether it may look at the local network, on top of whatever a test is showing. Nobody is there
# to answer, so for as long as this Mac runs, allow it and say so.
cat >"${TMPDIR:-/tmp}/allow.applescript" <<'S'
repeat
  try
    tell application "System Events" to tell process "UserNotificationCenter"
      repeat with w in windows
        if (value of static texts of w as text) contains "local network" then
          log (value of static texts of w as text)
          click button "Allow" of w
        end if
      end repeat
    end tell
  end try
  delay 2
end repeat
S
nohup osascript "${TMPDIR:-/tmp}/allow.applescript" >"${TMPDIR:-/tmp}/allow.log" 2>&1 &
if [ "$ATTICUS_DISPLAY" = virtual ]; then
  clang -fobjc-arc -framework AppKit "$(dirname "$0")/mac-display.m" -o "${TMPDIR:-/tmp}/mac-display" -Wl,-undefined,dynamic_lookup
  nohup "${TMPDIR:-/tmp}/mac-display" >"${TMPDIR:-/tmp}/mac-display.log" 2>&1 &
  sleep 8; cat "${TMPDIR:-/tmp}/mac-display.log"
fi
cat >"${TMPDIR:-/tmp}/setup.swift" <<'S'
import AppKit
// A Retina picture, as on a user's Mac: the drawing tests need a screen with more pixels than points.
let id = CGMainDisplayID()
let modes = (CGDisplayCopyAllDisplayModes(id, [kCGDisplayShowDuplicateLowResolutionModes: true] as CFDictionary) as? [CGDisplayMode] ?? []).filter { $0.isUsableForDesktopGUI() }
print("Display modes:", Set(modes.map { "\($0.width)x\($0.height)@\($0.pixelWidth / max(1, $0.width))x" }).sorted())
// A 1024x768 screen is smaller than any Mac's, and the tests' windows overlap on it; take the big plain mode if that is all there is.
if let best = modes.filter({ $0.pixelWidth > $0.width && $0.width >= 1024 }).min(by: { abs($0.width - 1440) < abs($1.width - 1440) }) ?? modes.first(where: { $0.width == 1920 && $0.height == 1080 }) {
    var config: CGDisplayConfigRef?
    CGBeginDisplayConfiguration(&config); CGConfigureDisplayWithDisplayMode(config, id, best, nil)
    print("Set display:", CGCompleteDisplayConfiguration(config, .forSession).rawValue)
}
let now = CGDisplayCopyDisplayMode(id)!
print("Display: \(now.width)x\(now.height) points, \(now.pixelWidth)x\(now.pixelHeight) pixels")
let still = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
print("Reduce Motion:", still)
exit(still ? 1 : 0)
S
sleep 2
swiftc "${TMPDIR:-/tmp}/setup.swift" -o "${TMPDIR:-/tmp}/setup" && "${TMPDIR:-/tmp}/setup"

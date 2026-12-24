#!/bin/bash
set -e
echo "Making this throwaway GitHub Mac behave like a user's. Never run this on your own Mac."
[ "$GITHUB_ACTIONS" = true ] || exit 1
echo "Turning Reduce Motion off: GitHub's images turn it on, and tests of animations would see none."
defaults write com.apple.universalaccess reduceMotion -bool false
echo "Keeping crash alerts away: one failed test's alert would cover every later test's windows."
defaults write com.apple.CrashReporter DialogType none
killall cfprefsd universalaccessd 2>/dev/null || true
echo "Allowing control of Chrome for whatever GitHub already lets control Finder: nobody is here to answer the prompt."
for db in "$HOME/Library/Application Support/com.apple.TCC/TCC.db" "/Library/Application Support/com.apple.TCC/TCC.db"; do
  sudo sqlite3 "$db" "CREATE TEMP TABLE t AS SELECT * FROM access WHERE service='kTCCServiceAppleEvents' AND indirect_object_identifier='com.apple.finder';
    UPDATE t SET indirect_object_identifier='com.google.Chrome', indirect_object_code_identity=NULL;
    INSERT OR REPLACE INTO access SELECT * FROM t; SELECT 'Chrome control allowed for ' || client FROM t;"
done
killall tccd 2>/dev/null || true
sudo killall tccd 2>/dev/null || true
echo "Answering local network prompts from now on: they open on top of the tests."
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
echo "Starting a Retina screen the size of a user's: GitHub's is a plain 1024x768 one."
tmp="${TMPDIR:-/tmp}"
clang -fobjc-arc -framework AppKit "$(dirname "$0")/mac-display.m" -o "$tmp/mac-display" -Wl,-undefined,dynamic_lookup
nohup "$tmp/mac-display" >"$tmp/mac-display.log" 2>&1 &
for _ in $(seq 30); do grep -q ready "$tmp/mac-display.log" && break; sleep 1; done
cat "$tmp/mac-display.log"
cat >"$tmp/setup.swift" <<'S'
import AppKit
let screen = NSScreen.screens[0], still = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
print("Screens: \(NSScreen.screens.count), first \(screen.frame.width)x\(screen.frame.height) points at \(screen.backingScaleFactor)x. Reduce Motion: \(still)")
exit(screen.backingScaleFactor == 2 && screen.frame.width == 1440 && !still ? 0 : 1)
S
swiftc "$tmp/setup.swift" -o "$tmp/setup" && "$tmp/setup"

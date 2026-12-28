#!/bin/bash
# Installs Atticus: builds Atticus.app, starts it at login, and (re)starts it now. Run it again after any change.
set -e; cd "$(dirname "$0")"
# Stable failure codes let the updater report the step without sending build output.
FAILURE=60   # prepare
STAGE=
WHY= SWIFT_VERSION= LINE=   # fixed words and numbers only: they go to the app and, with usage counts on, to PostHog
failed() {
  [ -z "$STAGE" ] || rm -rf "$STAGE"
  [ "$1" -ne 0 ] || return 0
  [ -z "$WHY" ] || echo "Atticus build failed: $WHY"   # the updater reads this line from its log
  if [ -n "$ATTICUS_NO_RESTART" ] && [ -f ~/.config/atticus/id ]; then   # an update runs the new build.sh, so old apps that never report a failure do so here
    python3 atticus.py --telemetry update "$FAILURE" "${WHY:-other}" "$SWIFT_VERSION" "$LINE" >/dev/null 2>&1 || true
  fi
  exit "$FAILURE"
}
trap 'failed $?' EXIT
VERSION=$(tr -d '\n' < VERSION)
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Invalid VERSION: $VERSION"; exit 1; }
IFS=. read -r VERSION_MAJOR VERSION_MINOR VERSION_PATCH <<< "$VERSION"
(( VERSION_MINOR < 1000 && VERSION_PATCH < 1000 )) || { echo "VERSION components must be below 1000"; exit 1; }
BUILD=$((VERSION_MAJOR * 1000000 + VERSION_MINOR * 1000 + VERSION_PATCH))
COMMIT=$(git rev-parse HEAD 2>/dev/null || echo unknown)
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 26 ] || { WHY=macos; echo "Atticus needs macOS 26 or later (it uses Apple's new on-device speech)."; exit 1; }
xcode-select -p >/dev/null 2>&1 || { WHY=tools; echo "Needs Apple's command line tools. Run: xcode-select --install   then run ./build.sh again."; exit 1; }
command -v python3 >/dev/null || { WHY=python; echo "Atticus needs Python 3. Install it, then run ./build.sh again."; exit 1; }
command -v claude >/dev/null || [ -x ~/.local/bin/claude ] || echo "Note: Claude Code is not installed yet. Atticus's setup window can install it, or you can pick Codex, Devin or Pi."
STAGE=$(mktemp -d)
INSTALLED=~/Applications/Atticus.app SWIFT="-O -target $(uname -m)-apple-macos26.0" COMPILER=$(swiftc --version 2>&1 || true)
made_from() { cat "$@" | shasum -a 256 | cut -c1-64; }
reuse() {   # copy a program from the installed app if its source and compiler are unchanged; ATTICUS_COMPILE=1 compiles anyway
  [ -z "$ATTICUS_COMPILE" ] && [ -x "$INSTALLED/Contents/MacOS/$1" ] &&
    [ "$(/usr/libexec/PlistBuddy -c "Print :$2" "$INSTALLED/Contents/Info.plist" 2>/dev/null)" = "$3" ] &&
    codesign --verify --strict --ignore-resources "$INSTALLED/Contents/MacOS/$1" 2>/dev/null && cp "$INSTALLED/Contents/MacOS/$1" "$STAGE/$1"
}
calm() {   # an update compiles on the cooler cores; someone running this by hand is waiting
  if [ -n "$ATTICUS_NO_RESTART" ] && [ -x /usr/sbin/taskpolicy ]; then /usr/sbin/taskpolicy -b nice -n 15 "$@"; else "$@"; fi
}
# A compiler error must leave the installed app and its resources alone.
FAILURE=61   # compile
compile() { calm "$@" $SWIFT Atticus.swift -o "$STAGE/Atticus" > "$STAGE/swiftc.log" 2>&1; }
APP_FROM=$(made_from Atticus.swift - <<< "$SWIFT $COMPILER")
if reuse Atticus AtticusMadeFrom "$APP_FROM"; then echo "Atticus.swift is unchanged: keeping the compiled app."
elif ! compile swiftc; then
  cat "$STAGE/swiftc.log" >&2
  SWIFT_VERSION=$(sed -n 's/.*Swift version \([0-9.]*\).*/\1/p' <<< "$COMPILER" | head -1)
  LINE=$(sed -n 's/.*Atticus\.swift:\([0-9]*\):[0-9]*: error:.*/\1/p' "$STAGE/swiftc.log" | head -1)
  case $(cat "$STAGE/swiftc.log") in
    *"No space left"*) WHY=disk;;
    *"Xcode license"*|*"license agreement"*) WHY=license;;
    *"active developer path"*|*"missing xcrun"*|*"unable to find utility"*|*"no developer tools"*) WHY=tools;;
    *"not supported by the compiler"*|*"failed to build module"*|*"could not build module"*|*"redefinition of module"*|*"unable to load standard library"*) WHY=sdk;;
    *"in reasonable time"*) WHY=slow;;
    *"signal 9"*|*"Killed: 9"*) WHY=memory;;
    *"Stack dump"*|*"compiler crash"*|*"failed due to signal"*) WHY=crash;;
    *"Atticus.swift:"*" error:"*) WHY=code;;
    *) WHY=other;;
  esac
  CLT=/Library/Developer/CommandLineTools XCODE=/Applications/Xcode.app/Contents/Developer
  TOOLS=$(xcode-select -p) || TOOLS=
  if [ "$TOOLS" != "$CLT" ] && [ -d "$CLT/usr" ]; then TOOLS=$CLT; elif [ "$TOOLS" = "$CLT" ] && [ -d "$XCODE" ]; then TOOLS=$XCODE; fi
  case $WHY in disk|slow) exit 1;; esac   # no other copy of Apple's tools helps
  echo "Could not compile Atticus ($WHY). Trying once more with the tools in $TOOLS and a clean module cache."
  compile env -u SDKROOT -u TOOLCHAINS DEVELOPER_DIR="$TOOLS" xcrun swiftc -D ATTICUS_OLD_SDK -module-cache-path "$STAGE/modules" || { cat "$STAGE/swiftc.log" >&2; exit 1; }
  WHY=
fi
# Parakeet is optional: it downloads and builds a dependency, and a failure there must never hold back the app or its updates.
PARAKEET="$STAGE/Parakeet" PARAKEET_WHY=
PARAKEET_FROM=$(made_from Voice/Package.swift Voice/Package.resolved Voice/Sources/Parakeet/*.swift - <<< "$COMPILER")
if reuse Parakeet ParakeetMadeFrom "$PARAKEET_FROM"; then echo "Parakeet is unchanged: keeping the compiled copy."
elif PARAKEET_LOG=$(calm swift build --package-path Voice -c release --product Parakeet 2>&1); then
  printf '%s\n' "$PARAKEET_LOG" | tail -1
  PARAKEET=Voice/.build/release/Parakeet
else
  printf '%s\n' "$PARAKEET_LOG"
  case $PARAKEET_LOG in   # a fixed word for the app to report, never the output
    *"tools version"*) PARAKEET_WHY=toolchain;;
    *"Could not resolve host"*|*"unable to access"*|*"Failed to clone"*|*"Couldn’t fetch"*|*"early EOF"*) PARAKEET_WHY=network;;
    *) PARAKEET_WHY=build;;
  esac
  PARAKEET=$INSTALLED/Contents/MacOS/Parakeet PARAKEET_FROM=   # keep the one already installed, if any, and build again next time
  echo "Parakeet v3 could not be built ($PARAKEET_WHY). Installing Atticus without a new copy; everything else works."
fi
FAILURE=64   # package
APP="$STAGE/Atticus.app"   # stage resources and signing before replacing the installed app
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/ui"
[ ! -x "$PARAKEET" ] || cp "$PARAKEET" "$APP/Contents/MacOS/Parakeet"
cp licenses/{FluidAudio,Parakeet}.txt "$APP/Contents/Resources/"
cp atticus.py "$APP/Contents/Resources/"
cp ui/*.html ui/*.js ui/*.css "$APP/Contents/Resources/ui/"
cp ui/AppIcon.icns "$APP/Contents/Resources/"
cat > "$APP/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.atticus.app</string>
<key>CFBundleName</key><string>Atticus</string>
<key>CFBundleExecutable</key><string>Atticus</string>
<key>CFBundleVersion</key><string>$BUILD</string>
<key>CFBundleShortVersionString</key><string>$VERSION</string>
<key>AtticusCommit</key><string>$COMMIT</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>AtticusSource</key><string>$(pwd)</string>
<key>AtticusMadeFrom</key><string>$APP_FROM</string>
<key>ParakeetMadeFrom</key><string>$PARAKEET_FROM</string>
<key>AtticusParakeetFailure</key><string>$PARAKEET_WHY</string>
<key>LSUIElement</key><true/>
<key>NSMicrophoneUsageDescription</key><string>Atticus listens when you use its shortcut or microphone button.</string>
<key>NSAppleEventsUsageDescription</key><string>Atticus controls apps like Finder, Chrome and Music when you ask it to.</string>
<key>NSCalendarsFullAccessUsageDescription</key><string>Atticus reads your calendar, adds events you request, and asks before moving or deleting existing events. Calendar details are sent to your chosen AI model.</string>
<key>NSSpeechRecognitionUsageDescription</key><string>Atticus turns your words into text on this Mac.</string>
</dict></plist>
P
mv "$STAGE/Atticus" "$APP/Contents/MacOS/Atticus"
# With a code-signing identity named "Atticus Local Signing" in the keychain, macOS keeps permissions across
# rebuilds and auto-updates; ad hoc signing would ask for every permission again after each one. So make it once.
# codesign may use a key without a password prompt only if the key's partition list has "apple:", and setting that needs
# the keychain's password. A prompt hangs or fails every background update, so the key lives in Atticus's own keychain,
# whose password this script knows. A login-keychain key from older builds stays only if it already allows codesign.
FAILURE=62   # sign
KC=~/Library/Keychains/atticus-signing.keychain-db
identity() { security find-identity -p codesigning "$@" | awk '/Atticus Local Signing/{print $2; exit}'; }
ID=
[ -e "$KC" ] || { ID=$(identity); [ -z "$ID" ] || security dump-keychain -a 2>/dev/null |
  awk '/^keychain:/{k=0} /description: a\.p12$/{k=1} k && /description: (.*, )?apple:/{f=1} END{exit !f}' || ID=; }
if [ -z "$ID" ]; then
  if [ ! -e "$KC" ]; then
    K=$(mktemp -d)
    /usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -subj "/CN=Atticus Local Signing" -addext "extendedKeyUsage=critical,codeSigning" \
      -addext "keyUsage=critical,digitalSignature" -keyout "$K/k.pem" -out "$K/c.pem" 2>/dev/null &&
    /usr/bin/openssl pkcs12 -export -inkey "$K/k.pem" -in "$K/c.pem" -out "$K/a.p12" -passout pass:atticus 2>/dev/null &&
    security create-keychain -p atticus "$KC" && security set-keychain-settings "$KC" &&
    security import "$K/a.p12" -k "$KC" -P atticus -T /usr/bin/codesign >/dev/null 2>&1 &&
    security set-key-partition-list -S apple-tool:,apple: -s -k atticus "$KC" >/dev/null 2>&1 ||
      security delete-keychain "$KC" 2>/dev/null || true   # fails quietly: ad hoc still works
    rm -rf "$K"
  fi
  if [ -e "$KC" ]; then
    security unlock-keychain -p atticus "$KC"   # it locks again at every restart
    security list-keychains -d user | grep -q atticus-signing || security list-keychains -d user | xargs security list-keychains -d user -s "$KC"
    ID=$(identity "$KC")
  fi
fi
[ ! -e "$APP/Contents/MacOS/Parakeet" ] || codesign -s "${ID:--}" --force "$APP/Contents/MacOS/Parakeet"
codesign -s "${ID:--}" --force "$APP"
FAILURE=63   # install
DEST=~/Applications/Atticus.app
mkdir -p "$(dirname "$DEST")"
[ ! -e "$DEST" ] || mv "$DEST" "$STAGE/previous.app"
if ! mv "$APP" "$DEST"; then
  [ ! -e "$STAGE/previous.app" ] || mv "$STAGE/previous.app" "$DEST"
  exit 1
fi
APP="$DEST"
# register with macOS, or System Settings can't list it for permissions
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"
AGENT=~/Library/LaunchAgents/com.atticus.app.plist   # starts at login, restarts if it crashes (Quit stays quit); not Interactive = macOS throttles it and every helper
mkdir -p ~/Library/LaunchAgents ~/.config/atticus
cat > "$AGENT" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.atticus.app</string>
<key>ProgramArguments</key><array><string>$APP/Contents/MacOS/Atticus</string></array>
<key>RunAtLoad</key><true/>
<key>ProcessType</key><string>Interactive</string>
<key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
<key>StandardErrorPath</key><string>$HOME/.config/atticus/app.err</string>
</dict></plist>
P
[ -n "$ATTICUS_NO_RESTART" ] && exit 0   # the app's own updater restarts it when idle
# Reload the job so launchd refreshes its executable signing requirement after a rebuild.
launchctl bootout gui/$(id -u)/com.atticus.app 2>/dev/null || true
pkill -f "$APP/Contents/MacOS/Atticus$" 2>/dev/null && sleep 1   # stop a copy opened by hand too
# bootout can return before the job has finished unloading.
launchctl bootstrap gui/$(id -u) "$AGENT" 2>/dev/null || { sleep 1; launchctl bootstrap gui/$(id -u) "$AGENT" 2>/dev/null || {
  echo "Could not add Atticus to Login Items; opening it directly instead."
  open "$APP"
}; }
echo "Atticus is running. Hold Control+Option+Space and talk."

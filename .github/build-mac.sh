#!/bin/bash
# CI only: runs build.sh the way the app's updater does (Updater.sh in Atticus.swift) and names the step that broke.
cd "$(dirname "$0")/.." || exit 1
log=$(mktemp)
app="$HOME/Applications/Atticus.app"
# Apple's command line tools, not the runner's full Xcode: they are all install.sh asks a user to have.
env -i HOME="$HOME" USER="$USER" LOGNAME="$USER" SHELL=/bin/zsh TMPDIR="${TMPDIR:-/tmp}" GIT_TERMINAL_PROMPT=0 ATTICUS_NO_RESTART=1 \
  DEVELOPER_DIR=/Library/Developer/CommandLineTools PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  ./build.sh 2>&1 | tee "$log"
code=${PIPESTATUS[0]}
case $code in   # the codes build.sh gives the updater
  0) step=;;
  60) step="prepare";;
  61) step="compile Atticus.swift";;
  62) step="sign the app";;
  63) step="install the app";;
  64) step="package the app";;
  *) step="unknown step";;
esac
# build.sh installs the app without Parakeet when only Parakeet fails, so users still get updates. Here that is a failure.
if [ "$code" = 0 ] && [ ! -x "$app/Contents/MacOS/Parakeet" ]; then
  code=1 step="build the Parakeet helper ($(/usr/libexec/PlistBuddy -c 'Print :AtticusParakeetFailure' "$app/Contents/Info.plist" 2>/dev/null))"
fi
if [ "$code" = 0 ]; then
  codesign --verify --strict --verbose=2 "$app" 2>&1 | tee "$log"
  code=${PIPESTATUS[0]}
  [ "$code" = 0 ] && { echo "Mac build passed: Atticus $(cat VERSION) on $(uname -m)"; exit 0; }
  step="verify the app's signature"
fi
why=$(grep -E '(^|[: ])(fatal )?error:' "$log" | awk '!seen[$0]++' | head -10)
[ -n "$why" ] || why=$(tail -15 "$log")
why=${why//'%'/%25}; why=${why//$'\r'/}; why=${why//$'\n'/%0A}   # GitHub's escapes for a multi-line annotation
echo "::error title=Mac build failed ($(uname -m)): $step::$why"
exit "$code"

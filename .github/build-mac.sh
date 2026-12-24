#!/bin/bash
# CI only: runs build.sh the way the app's updater does (Updater.sh in Atticus.swift) and names the step that broke.
cd "$(dirname "$0")/.." || exit 1
log=$(mktemp)
# Apple's command line tools, not the runner's full Xcode: they are all install.sh asks a user to have.
env -i HOME="$HOME" USER="$USER" LOGNAME="$USER" SHELL=/bin/zsh TMPDIR="${TMPDIR:-/tmp}" GIT_TERMINAL_PROMPT=0 ATTICUS_NO_RESTART=1 \
  DEVELOPER_DIR=/Library/Developer/CommandLineTools PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin \
  ./build.sh 2>&1 | tee "$log"
code=${PIPESTATUS[0]}
if [ "$code" = 0 ]; then
  codesign --verify --strict --verbose=2 "$HOME/Applications/Atticus.app" 2>&1 | tee "$log"
  code=${PIPESTATUS[0]}
  [ "$code" = 0 ] && { echo "Mac build passed: Atticus $(cat VERSION) on $(uname -m)"; exit 0; }
  step="verify the app's signature"
else
  case $code in   # the codes build.sh gives the updater
    60) step="prepare";;
    61) step="compile Atticus.swift or the Parakeet helper";;
    62) step="sign the app";;
    63) step="install the app";;
    64) step="package the app";;
    *) step="unknown step";;
  esac
fi
why=$(grep -E '(^|[: ])(fatal )?error:' "$log" | awk '!seen[$0]++' | head -10)
[ -n "$why" ] || why=$(tail -15 "$log")
why=${why//'%'/%25}; why=${why//$'\r'/}; why=${why//$'\n'/%0A}   # GitHub's escapes for a multi-line annotation
echo "::error title=Mac build failed ($(uname -m)): $step::$why"
exit "$code"

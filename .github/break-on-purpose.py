"""Trial only: break the app on purpose, one way at a time, and confirm the Mac test meant to catch it does."""
import re
import subprocess
import sys
import time
from pathlib import Path

APP = Path('Atticus.swift')
S = 'tests.test_'
BREAKS = [   # what breaks, old code, new code, the test that must fail
    ('One click in an unfocused window does nothing', 'final class ClickWebView: WKWebView {\n    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }',
     'final class ClickWebView: WKWebView {\n    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { false }', S + 'first_click.FirstClickTests.test_each_visible_control_receives_one_click_while_unfocused'),
    ("Screenshots include Atticus's own windows", 'let mine = all.windows.filter { $0.owningApplication?.bundleIdentifier == Bundle.main.bundleIdentifier && !keep.contains($0.windowID) }',
     'let mine: [SCWindow] = []', S + 'self_invisible_native.SelfInvisibleTests.test_pictures_leave_out_atticus_windows'),
    ("Atticus takes itself for the user's app", 'Bundle.main.bundleIdentifier.map { app?.bundleIdentifier == $0 } ?? false }', 'false }',
     S + 'self_invisible_native.SelfInvisibleTests.test_current_app_is_the_one_under_atticus'),
    ('Key listening starts without permission', 'guard AXIsProcessTrusted(), CGPreflightListenEventAccess() else {', 'guard AXIsProcessTrusted() else {',
     S + 'event_taps.EventTapTests.test_denied_granted_revoked_and_dead_taps'),
    ('Clicks land in a window that changed size', 'guard abs(now.width - then.width) < 1, abs(now.height - then.height) < 1 else {', 'guard abs(now.width - then.width) < 9999 else {',
     S + 'screen_loop_native.*.test_c_spots_follow_a_moved_window_and_a_resize_takes_no_click'),
    ('A corrupt speech model is accepted', 'else if Self.sha256(part) != m.sha256 {', 'else if Self.sha256(part) == "never" {',
     S + 'whisper_native.*.test_download_verifies_sha_and_never_leaves_a_bad_file'),
    ('Volume stays low after listening', '            return\n        }\n        ramp(to: 1)', '            return\n        }\n        ramp(to: 0.5)',
     S + 'audio_native.*.test_quiet_audio_restores_release_and_cancel'),
    ('The meeting card shows at once, not after 3 seconds', 'Date().timeIntervalSince($0.value) >= 3 })', 'Date().timeIntervalSince($0.value) >= 0 })',
     S + 'meeting_native.*.test_call_debounce_and_calendar_priority'),
    ('Background clicks go to the wrong spot', 'e.flags = []; e.location = p; stampLocation?(e, p)', 'e.flags = []; e.location = .zero; stampLocation?(e, .zero)',
     S + 'chrome_background_native.*.test_point_click_reaches_a_canvas_in_a_background_window'),
    ('Passwords are read off the screen', 'let label = name(item), hidden = role == "AXSecureTextField" || attribute(item, kAXSubroleAttribute) as? String == "AXSecureTextField" || secret(label)',
     'let label = name(item), hidden = false', S + 'hands_native.NativeHandsTests.test_fixture_actions_and_timings'),
    ('The minimized circle is the wrong size', 'let width: CGFloat = tiny ? 36 :', 'let width: CGFloat = tiny ? 60 :',
     S + 'fold_lifecycle.FoldLifecycleTests.test_tiny_switch_reshapes_a_minimized_box_now'),
    ('Settings are readable by other users', '[.posixPermissions: 0o600], ofItemAtPath: path)', '[.posixPermissions: 0o644], ofItemAtPath: path)',
     S + 'prefs_native.*.test_settings_are_private_and_usage_counts_final_rows'),
    ('Typing capture reads a password field', 'if axAttribute(candidate, kAXSubroleAttribute) as? String == kAXSecureTextFieldSubrole { secure = true;',
     'if false { secure = true;', S + 'selection.*.test_typing_capture_accepts_empty_fields_but_never_secure_fields'),
]


def test_id(pattern):
    """Fill in the class name."""
    if '*' not in pattern: return pattern
    module, name = pattern.split('.*.')
    source = Path(module.replace('.', '/') + '.py').read_text()
    owner = re.findall(r'^class (\w+)\(.*TestCase', source[:source.index('def ' + name + '(')], re.M)[-1]
    return f'{module}.{owner}.{name}'


def run(test):
    start = time.monotonic()
    p = subprocess.run([sys.executable, '-m', 'unittest', '-v', '-b', test], capture_output=True, text=True, errors='replace', timeout=900)
    skipped = bool(re.search(r"^OK \(skipped|NO TESTS RAN", p.stderr, re.M))
    broken_build = bool(re.search(r'\.swift:\d+:\d+: error:', p.stderr))
    state = 'skipped' if skipped else 'build error' if broken_build else 'pass' if p.returncode == 0 else 'FAIL'
    return state, time.monotonic() - start, p.stderr


original = APP.read_text()
missing = [name for name, old, _, _ in BREAKS if original.count(old) != 1]
assert not missing, f'not found exactly once: {missing}'
if '--list' in sys.argv: print(*(f'{b[0]}: {test_id(b[3])}' for b in BREAKS), sep='\n'); sys.exit()
part, parts = int(sys.argv[1]), int(sys.argv[2])
bad = 0
for name, old, new, test in BREAKS[part - 1::parts]:
    test = test_id(test)
    APP.write_text(original); clean, t1, log1 = run(test)
    APP.write_text(original.replace(old, new)); broken, t2, log2 = run(test)
    APP.write_text(original)
    caught = (clean, broken) == ('pass', 'FAIL')
    bad += not caught
    print(f'{"CAUGHT" if caught else "NOT PROVEN"} | {name} | {test.split(".")[-1]} | clean: {clean} {t1:.0f}s | broken: {broken} {t2:.0f}s', flush=True)
    print('::group::why\n' + (log2 if caught else log1[-3000:] + '\n---- broken ----\n' + log2)[-6000:] + '\n::endgroup::', flush=True)
sys.exit(bool(bad))

import os, plistlib, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPT = re.search(r'let r = sh\(#"""\n(.*?)"""#\)', (ROOT / 'Atticus.swift').read_text(), re.S).group(1)


@unittest.skipUnless(sys.platform == 'darwin', 'the app runs this updater with macOS /bin/zsh')
class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(); self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.git(self.root, 'init', '-q', '--bare', 'origin.git')
        self.git(self.root, 'clone', '-q', 'origin.git', 'src'); self.src = self.root / 'src'
        (self.src / 'build.sh').write_text('#!/bin/sh\n[ ! -e fail ] || exit 1\nprintf installed > built\n')
        (self.src / 'build.sh').chmod(0o755)
        (self.src / '.gitignore').write_text('built\nfail\n')
        self.git(self.src, 'add', '.'); self.git(self.src, 'commit', '-qm', 'one')
        self.git(self.src, 'push', '-qu', 'origin', 'HEAD')
        self.git(self.root, 'clone', '-q', 'origin.git', 'other'); self.other = self.root / 'other'

    def git(self, cwd, *args):
        return subprocess.check_output(['git', '-C', str(cwd), '-c', 'user.name=t', '-c', 'user.email=t@t', *args], stderr=subprocess.STDOUT).decode().strip()

    def push(self):
        (self.other / 'new').write_text('update')
        self.git(self.other, 'add', '.'); self.git(self.other, 'commit', '-qm', 'update'); self.git(self.other, 'push', '-q')

    def run_update(self):
        self.result = subprocess.run(['/bin/zsh', '-c', SCRIPT, str(self.src)], env=dict(os.environ, HOME=str(self.root / 'home')), capture_output=True, text=True)
        return self.result.returncode

    def test_repeated_checks_do_not_start_overlapping_updates(self):
        source = (ROOT / 'Atticus.swift').read_text()
        updater = source.split('enum Updater {', 1)[1].split('// Opening Atticus again', 1)[0]
        self.assertIn('guard !checking else { done(); return }', updater)
        self.assertLess(updater.index('checking = true'), updater.index('status = "Checking…"'))
        self.assertIn('DispatchQueue.main.async {\n                checking = false', updater)

    def build_source(self, security):
        source = self.root / 'build-source'; source.mkdir(); (source / 'ui').mkdir()
        (source / 'licenses').mkdir()
        for name in ['FluidAudio.txt', 'Parakeet.txt']:
            (source / 'licenses' / name).touch()
        (source / 'build.sh').write_text((ROOT / 'build.sh').read_text())
        for name in ['Atticus.swift', 'atticus.py', 'ui/page.html', 'ui/page.js', 'ui/page.css', 'ui/AppIcon.icns']:
            (source / name).write_text('new app')
        (source / 'VERSION').write_text('1.6.1')
        commands = self.root / 'bin'; commands.mkdir()
        for name, script in {
            'swift': 'mkdir -p Voice/.build/release && printf helper > Voice/.build/release/Parakeet',
            'swiftc': 'for arg do target="$arg"; done; printf new > "$target"',
            'security': security,
            'codesign': 'echo "$2" > "$HOME/signed-with"',
        }.items():
            path = commands / name; path.write_text('#!/bin/sh\n' + script + '\n'); path.chmod(0o755)
        return source, commands

    def run_build(self, source, commands):
        return subprocess.run(['/bin/bash', str(source / 'build.sh')], env=dict(os.environ, HOME=str(self.root / 'home'), PATH=str(commands) + ':' + os.environ['PATH'], ATTICUS_NO_RESTART='1'), capture_output=True)

    def test_a_failed_parakeet_build_still_installs_the_app(self):
        source, commands = self.build_source('exit 1')   # no signing key either: ad hoc still installs
        (self.root / 'home').mkdir(exist_ok=True)
        app = self.root / 'home/Applications/Atticus.app/Contents'; helper = app / 'MacOS/Parakeet'
        def build(output):
            (commands / 'swift').write_text(f"#!/bin/sh\necho '{output}' >&2\nexit 1\n")
            result = self.run_build(source, commands)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return plistlib.loads((app / 'Info.plist').read_bytes())['AtticusParakeetFailure']
        self.assertEqual(build("package is using Swift tools version 6.2.0 but the installed version is 6.1.0"), 'toolchain')
        self.assertEqual((app / 'MacOS/Atticus').read_text(), 'new')
        self.assertFalse(helper.exists())
        helper.write_text('installed helper'); helper.chmod(0o755)
        self.assertEqual(build('fatal: unable to access https://example.invalid: Could not resolve host'), 'network')
        self.assertEqual(helper.read_text(), 'installed helper')   # an update keeps the copy that works
        self.assertEqual(build('error: something else'), 'build')

    def test_signing_key_never_needs_a_password_prompt(self):
        # codesign prompts for a key whose partition list lacks apple:, which only the keychain's password can add.
        home = self.root / 'home'; kc = home / 'Library/Keychains/atticus-signing.keychain-db'; calls = home / 'security-calls'
        source, commands = self.build_source(r'''echo "$*" >> "$HOME/security-calls"
case $1 in
  find-identity) case "$*" in *atticus-signing*) echo '1) OWN "Atticus Local Signing"';; *) echo '1) OLD "Atticus Local Signing"';; esac;;
  dump-keychain) cat "$HOME/login-acl";;
  create-keychain) touch "$4";;
  list-keychains) [ "$3" = -s ] || echo '    "/fake/login.keychain-db"';;
esac''')
        acl = 'keychain: "/fake/login.keychain-db"\n        description: a.p12\n        authorizations (1): partition_id\n        description: {}\n'
        for partitions, expected, created in [('apple-tool:', 'OWN', True), ('apple-tool:, apple:', 'OLD', False), (None, 'OWN', False)]:
            with self.subTest(partitions=partitions):
                kc.parent.mkdir(parents=True, exist_ok=True); calls.write_text('')
                if partitions: kc.unlink(missing_ok=True); (home / 'login-acl').write_text(acl.format(partitions))
                else: kc.touch()
                result = self.run_build(source, commands)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((home / 'signed-with').read_text().strip(), expected)
                log = calls.read_text()
                self.assertEqual('set-key-partition-list -S apple-tool:,apple: -s -k atticus ' + str(kc) in log, created, log)
                self.assertEqual(('unlock-keychain -p atticus ' + str(kc)) in log, expected == 'OWN', log)
                self.assertEqual(('list-keychains -d user -s ' + str(kc) + ' /fake/login.keychain-db') in log, expected == 'OWN', log)

    def test_build_failure_steps_keep_entire_installed_app(self):
        home = self.root / 'home'; app = home / 'Applications/Atticus.app/Contents'
        (app / 'MacOS').mkdir(parents=True); (app / 'Resources').mkdir()
        for name in ['Info.plist', 'MacOS/Atticus', 'Resources/atticus.py']:
            (app / name).write_text('old app')
        source, commands = self.build_source('echo 1\\) ABC Atticus Local Signing')
        for command, code, script in [
            ('swiftc', 61, 'exit 1'),
            ('cp', 64, 'exit 1'),
            ('codesign', 62, 'exit 1'),
            ('mv', 63, '[ "$1" != "$HOME/Applications/Atticus.app" ] || exit 1; exec /bin/mv "$@"'),
        ]:
            with self.subTest(command=command):
                path = commands / command
                original = path.read_text() if path.exists() else None
                path.write_text('#!/bin/sh\necho intentional-failure >&2\n' + script + '\n'); path.chmod(0o755)
                result = self.run_build(source, commands)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(b'intentional-failure', result.stderr)
                for name in ['Info.plist', 'MacOS/Atticus', 'Resources/atticus.py']:
                    self.assertEqual((app / name).read_text(), 'old app', name + ' changed after failed ' + command)
                if original is None: path.unlink()
                else: path.write_text(original)

    def test_build_log_overwrites_and_only_fixed_steps_reach_telemetry(self):
        self.push()
        log = self.root / 'home/.config/atticus/update-build.log'
        for code, step in [(60, 'prepare'), (61, 'compile'), (62, 'sign'), (63, 'install'), (64, 'package'), (1, 'unknown')]:
            (self.other / 'build.sh').write_text('#!/bin/sh\necho private-build-detail-' + str(code) + ' >&2\nexit ' + str(code) + '\n')
            self.git(self.other, 'commit', '-qam', 'failure'); self.git(self.other, 'push', '-q')
            self.assertEqual(self.run_update(), 6)
            self.assertEqual(self.result.stdout.strip(), step)
            self.assertEqual(log.read_text(), 'private-build-detail-' + str(code) + '\n')
        from tests import run_swift
        source = (ROOT / 'Atticus.swift').read_text()
        mapping = source[source.index('    static func failureStage('):source.index('    static func restartWhenIdle()')]
        swift = 'import Foundation\nenum Updater {\n' + mapping + '}\n' + r'''
for step in ["prepare", "compile", "package", "sign", "install", "pending", "log"] {
 precondition(Updater.failureStage(6, step + "\n") == "update_6_" + step)
}
precondition(Updater.failureStage(6, "/Users/private/example.swift: error") == "update_6_unknown")
precondition(Updater.failureStage(6, "hello from a shell profile\ncompile\n") == "update_6_compile")
precondition(Updater.failureStage(7, "private") == "update_7")
print("private output stays local")
'''
        self.assertIn('private output stays local', run_swift(self, swift))

    def test_pending_marker_failure_is_distinct_from_build_failure(self):
        self.push(); (self.src / '.git/atticus-update-pending').mkdir()
        self.assertEqual(self.run_update(), 6)
        self.assertEqual(self.result.stdout.strip(), 'pending')
        self.assertFalse((self.src / 'built').exists())

    def test_unwritable_log_is_reported_before_build(self):
        self.push(); (self.root / 'home/.config/atticus/update-build.log').mkdir(parents=True)
        self.assertEqual(self.run_update(), 6)
        self.assertEqual(self.result.stdout.strip(), 'log')
        self.assertFalse((self.src / 'built').exists())

    def test_restart_waits_for_each_activity(self):
        from tests import run_swift
        source = (ROOT / 'Atticus.swift').read_text()
        idle = source[source.index('    static func restartWhenIdle()'):source.index('    static func schedule()')]
        swift = """import Foundation
final class Queue {
 var pending: [() -> Void] = []
 func asyncAfter(deadline: DispatchTime, execute work: @escaping () -> Void) { pending.append(work) }
}
enum DispatchQueue { static let main = Queue() }
final class Engine { var isRunning = false }
final class Window { var isKeyWindow = false, isVisible = false }
final class Drawing { var active = false, hasInput = false, voice: Engine? = Engine() }
final class App {
 var busy = false, dictating = false, dictateSelectionPending = false, composing = false
 var engine = Engine(), voice: Engine? = Engine(), panel = Window(), drawing = Drawing()
}
final class Settings { var win: Window? }
final class Meeting { var running = false, panel: Int? }
final class Agents { var hasLive = false }
let app = App(), settings = Settings(), onboarding = Settings(), meeting = Meeting(), agentsUI = Agents()
var restarts = 0
func relaunchSoon() { restarts += 1 }
enum Updater {
""" + idle + r"""}
let gates: [(Bool) -> Void] = [
 { app.busy = $0 }, { app.dictating = $0 }, { app.dictateSelectionPending = $0 }, { app.composing = $0 },
 { app.engine.isRunning = $0 }, { app.voice?.isRunning = $0 }, { app.panel.isVisible = $0 },
 { app.drawing.active = $0 }, { app.drawing.hasInput = $0 }, { app.drawing.voice?.isRunning = $0 },
 { agentsUI.hasLive = $0 }, { meeting.running = $0 }, { meeting.panel = $0 ? 1 : nil },
 { settings.win = $0 ? Window() : nil; settings.win?.isKeyWindow = $0 }, { onboarding.win = $0 ? Window() : nil }
]
for (i, gate) in gates.enumerated() {
 gate(true); Updater.restartWhenIdle()
 precondition(restarts == i, "activity \(i) was interrupted")
 precondition(DispatchQueue.main.pending.count == 1, "idle retry was lost")
 gate(false); DispatchQueue.main.pending.removeFirst()()
 precondition(restarts == i + 1, "restart did not resume after activity \(i)")
}
print("15 idle gates defer and resume")
"""
        self.assertIn('15 idle gates', run_swift(self, swift))

    def test_launch_and_periodic_timers_respect_preference(self):
        from tests import run_swift
        source = (ROOT / 'Atticus.swift').read_text()
        schedule = source[source.index('    static func schedule()'):source.index('\n}\n', source.index('    static func schedule()'))]
        swift = """import Foundation
final class Queue {
 var delays: [(Double, () -> Void)] = []
 func asyncAfter(deadline: DispatchTime, execute work: @escaping () -> Void) { delays.append((Double(deadline.uptimeNanoseconds - DispatchTime.now().uptimeNanoseconds) / 1e9, work)) }
}
enum DispatchQueue { static let main = Queue() }
enum Timer {
 static var intervals: [(Double, (Int) -> Void)] = []
 static func scheduledTimer(withTimeInterval interval: Double, repeats: Bool, block: @escaping (Int) -> Void) { precondition(repeats); intervals.append((interval, block)) }
}
enum Prefs { static var enabled = false; static func bool(_ k: String) -> Bool { precondition(k == "autoUpdate"); return enabled } }
enum Updater {
 static var managedByNix = false, status = "", checks = 0
 static func check() { checks += 1 }
""" + schedule + """
}
Updater.schedule()
precondition(abs(DispatchQueue.main.delays[0].0 - 60) < 1)
precondition(Timer.intervals[0].0 == 6 * 3600)
DispatchQueue.main.delays[0].1(); Timer.intervals[0].1(0); precondition(Updater.checks == 0)
Prefs.enabled = true
DispatchQueue.main.delays[0].1(); Timer.intervals[0].1(0); precondition(Updater.checks == 2)
Updater.managedByNix = true; Updater.schedule()
precondition(DispatchQueue.main.delays.count == 1 && Timer.intervals.count == 1)
print("launch and six-hour timers respect preference and Nix")
"""
        self.assertIn('six-hour timers', run_swift(self, swift))

    def test_any_new_build_shows_updated_once_and_fresh_installs_never(self):
        source = (ROOT / 'Atticus.swift').read_text()
        notice = source[source.index('    static let commit ='):source.index('    static func check(')]
        swift = r'''import Foundation
let env = ProcessInfo.processInfo.environment, state = URL(fileURLWithPath: env["STATE"]!)
struct Bundle {
 static let main = Bundle()
 func object(forInfoDictionaryKey k: String) -> Any? { ["AtticusCommit": env["COMMIT"]!, "CFBundleShortVersionString": env["VERSION"]!][k] }
}
struct UserDefaults {
 static let standard = UserDefaults()
 static var values = (try? JSONSerialization.jsonObject(with: Data(contentsOf: state))) as? [String: Any] ?? [:]
 func string(forKey k: String) -> String? { Self.values[k] as? String }
 func bool(forKey k: String) -> Bool { Self.values[k] as? Bool ?? false }
 func set(_ v: Any, forKey k: String) { Self.values[k] = v }
 func removeObject(forKey k: String) { Self.values[k] = nil }
}
enum Updater {
 static let managedByNix = false
''' + notice + r'''}
func telemetry(_ args: [String]) {}
Updater.noteLaunch()
if CommandLine.arguments.contains("open") { print("notice=" + Updater.takeNotice()) }
try! JSONSerialization.data(withJSONObject: UserDefaults.values).write(to: state)
'''
        path, binary, state = self.root / 'notice.swift', self.root / 'notice', self.root / 'defaults.json'
        path.write_text(swift)
        built = subprocess.run(['swiftc', str(path), '-o', str(binary)], capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)

        def launch(version, commit, opens=True, preview=False):
            run_env = {k: v for k, v in os.environ.items() if k != 'ATTICUS_DIR'}
            run_env.update(STATE=str(state), VERSION=version, COMMIT=commit, **({'ATTICUS_DIR': str(self.root)} if preview else {}))
            out = subprocess.run([str(binary)] + (['open'] if opens else []), env=run_env, capture_output=True, text=True, check=True).stdout
            return out.strip().removeprefix('notice=') if opens else None

        def onboard():
            values = __import__('json').loads(state.read_text()); values['onboarded'] = True; state.write_text(__import__('json').dumps(values))

        self.assertEqual(launch('2.0.0', 'c2'), '', 'a fresh install said it was updated')
        onboard(); self.assertEqual(launch('2.0.0', 'c2'), '', 'finishing setup read as an update')
        state.write_text('{"onboarded": true, "askedAX": true}')   # what 1.6.0 leaves: setup done, no build recorded
        launch('2.0.0', 'c2', opens=False); launch('2.0.0', 'c2', opens=False)
        self.assertEqual(launch('2.0.0', 'c2'), '2.0.0', 'an upgrade from 1.6.0 lost its notice (it must survive relaunches until the box opens)')
        self.assertEqual(launch('2.0.0', 'c2'), '', 'the notice showed twice')
        self.assertEqual(launch('2.0.0', 'c2'), '', 'a failed build (same app relaunched) showed the notice')
        launch('2.0.1', 'c3', preview=True, opens=False)
        self.assertEqual(launch('2.0.0', 'c2'), '', 'a preview build changed what the installed app recorded')
        self.assertEqual(launch('2.0.0', 'c4'), '2.0.0', 'a new commit of the same version (updater or git pull && ./build.sh) lost its notice')
        launch('2.0.0', 'c5', opens=False)
        self.assertEqual(launch('2.0.0', 'c5', preview=True), '', 'a preview build took the installed app’s notice')
        self.assertEqual(launch('2.0.0', 'c5'), '2.0.0')

    def test_only_new_upstream_commits_rebuild(self):
        self.assertEqual(self.run_update(), 0)
        (self.src / 'local').write_text('local'); self.git(self.src, 'add', '.')
        self.git(self.src, 'commit', '-qm', 'unpushed')
        self.assertEqual(self.run_update(), 0); self.assertFalse((self.src / 'built').exists())
        self.push(); self.assertEqual(self.run_update(), 7)
        self.git(self.src, 'reset', '-q', '--hard', 'HEAD~1')
        self.assertEqual(self.run_update(), 10); self.assertTrue((self.src / 'built').exists())
        self.assertEqual(self.run_update(), 0)

    def test_failed_build_keeps_old_app_and_retries_same_commit(self):
        (self.src / 'built').write_text('old app'); (self.src / 'fail').touch(); self.push()
        self.assertEqual(self.run_update(), 6); self.assertEqual((self.src / 'built').read_text(), 'old app')
        self.assertEqual(self.run_update(), 6)
        (self.src / 'fail').unlink()
        self.assertEqual(self.run_update(), 10); self.assertEqual((self.src / 'built').read_text(), 'installed')
        self.assertEqual(self.run_update(), 0)

    def test_local_changes_skip_without_pulling(self):
        before = self.git(self.src, 'rev-parse', 'HEAD'); self.push()
        (self.src / '.gitignore').write_text('edited')
        self.assertEqual(self.run_update(), 5); self.assertEqual(self.git(self.src, 'rev-parse', 'HEAD'), before)
        self.assertFalse((self.src / 'built').exists())

    def test_untracked_file_does_not_block_update(self):
        self.push(); (self.src / 'notes.txt').write_text('keep me')
        self.assertEqual(self.run_update(), 10); self.assertTrue((self.src / 'built').exists())
        self.assertEqual((self.src / 'notes.txt').read_text(), 'keep me')
        (self.src / 'built').unlink(); (self.src / 'new2').write_text('mine')
        (self.other / 'new2').write_text('theirs'); self.git(self.other, 'add', '.'); self.git(self.other, 'commit', '-qm', 'u2'); self.git(self.other, 'push', '-q')
        self.assertEqual(self.run_update(), 7); self.assertEqual((self.src / 'new2').read_text(), 'mine')

    def test_failed_build_recovers_after_source_is_fast_forwarded(self):
        (self.src / 'fail').touch(); self.push()
        self.assertEqual(self.run_update(), 6)
        (self.other / 'new').write_text('repaired update')
        self.git(self.other, 'commit', '-qam', 'repair'); self.git(self.other, 'push', '-q')
        self.git(self.src, 'pull', '-q', '--ff-only')
        (self.src / 'fail').unlink()
        self.assertEqual(self.run_update(), 10)
        self.assertEqual((self.src / 'built').read_text(), 'installed')
        self.assertEqual(self.run_update(), 0)

    def test_source_folder_that_is_not_a_clone_is_not_offline(self):
        plain = self.root / 'download'; plain.mkdir(); (plain / 'build.sh').write_text('#!/bin/sh\nprintf installed > built\n')
        self.src = plain   # a downloaded copy without .git: no fetch can ever work, so retrying as "Offline" never ends
        self.assertEqual(self.run_update(), 3)
        self.assertFalse((plain / 'built').exists())

    def test_offline_retry(self):
        origin = self.root / 'origin.git'; origin.rename(self.root / 'offline')
        self.assertEqual(self.run_update(), 4)
        (self.root / 'offline').rename(origin); self.push()
        self.assertEqual(self.run_update(), 10)

    def test_force_push_preserves_running_source(self):
        self.push(); self.assertEqual(self.run_update(), 10)
        before = self.git(self.src, 'rev-parse', 'HEAD')
        self.git(self.other, 'checkout', '-q', '--orphan', 'replacement')
        self.git(self.other, 'commit', '-qm', 'replacement')
        self.git(self.other, 'push', '-q', '--force', 'origin', 'HEAD:' + self.git(self.src, 'branch', '--show-current'))
        self.assertEqual(self.run_update(), 7)
        self.assertEqual(self.git(self.src, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.src / 'built').read_text(), 'installed')


if __name__ == '__main__':
    unittest.main()

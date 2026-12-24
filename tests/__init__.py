"""Isolate config before importing any Atticus test module."""
import atexit
import os
import tempfile

config = tempfile.TemporaryDirectory(prefix='atticus-test-config-')
os.environ['ATTICUS_DIR'] = config.name
os.environ['ATTICUS_POSTHOG_KEY'] = ''   # tests that clear os.environ also drop ATTICUS_DIR; with no key nothing reaches PostHog
atexit.register(config.cleanup)


def scratch_dir(test):
    """A temp atticus.DIR with default prefs for one test, undone at cleanup; returns the folder."""
    from pathlib import Path
    from unittest.mock import patch
    import atticus
    root = tempfile.TemporaryDirectory(); test.addCleanup(root.cleanup)
    for p in (patch.object(atticus, 'DIR', root.name), patch.object(atticus, 'pref', side_effect=lambda k, d: d)):
        p.start(); test.addCleanup(p.stop)
    return Path(root.name)


def posthog_bodies(popen):
    """The events a patched Popen was given: posthog() passes them on stdin, closed again once it returns."""
    import json
    bodies = []
    popen.side_effect = lambda args, stdin=None, **_: bodies.append(json.loads(stdin.read()))
    return bodies


def swift_motion(source):
    """Atticus.swift's shared Motion timings, for a slice that fades or resizes a window."""
    start = source.index('enum Motion {')
    return source[start:source.index('\n}\n', start) + 3]


def run_swift(test, source, timeout=10):
    """Compile Swift source to a temp binary, run it, assert both succeed; returns its stdout."""
    import subprocess, sys
    from pathlib import Path
    if sys.platform != 'darwin': test.skipTest('needs macOS frameworks (Cocoa, AppKit)')
    with tempfile.TemporaryDirectory() as root:
        path, binary = Path(root) / 'test.swift', Path(root) / 'test'
        path.write_text(source)
        result = subprocess.run(['swiftc', str(path), '-o', str(binary)], capture_output=True, text=True)
        test.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=timeout)
        test.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout


# Host guard: window/app-driving tests run only on GitHub's Macs (the workflows set ATTICUS_VM=1). On Saarth's Mac, launching a
# compiled fixture/harness, osascript, `open` or the Atticus binary skips the test instead of taking over his screen.
if not os.environ.get('ATTICUS_VM') and not os.environ.get('ATTICUS_ALLOW_HOST_UI'):
    import subprocess, unittest
    _popen_init = subprocess.Popen.__init__
    _tmp = os.path.realpath(tempfile.gettempdir())

    def _guarded(self, args, *a, **k):
        first = args if isinstance(args, (str, bytes, os.PathLike)) else (args[0] if args else '')
        exe = os.path.realpath(str(first).split()[0]) if first else ''
        name = os.path.basename(exe)
        if isinstance(args, (list, tuple)) and '--input-format' in args and not exe.startswith(_tmp) and not name.startswith('python'):
            raise AssertionError('offline tests must mock the model CLI: ' + exe)
        if isinstance(args, (list, tuple)) and '--title-chat' in args:   # its child process has no guard: it would make a real AI call
            raise AssertionError('offline tests must mock chat titling')
        if name == 'swiftc' and isinstance(args, (list, tuple)) and '-o' in args[:-1] and os.path.realpath(str(args[list(args).index('-o') + 1])).startswith(_tmp):
            raise unittest.SkipTest('host guard: compiled Swift runs only on GitHub\'s Macs (docs/DEVELOPING.md)')
        if exe.startswith(_tmp) or name in ('osascript', 'open', 'Atticus', 'swift') or '/Atticus.app/' in exe:
            raise unittest.SkipTest(f'host guard: {name} runs only on GitHub\'s Macs (docs/DEVELOPING.md)')
        _popen_init(self, args, *a, **k)
    subprocess.Popen.__init__ = _guarded


if os.environ.get('ATTICUS_SWIFT_CACHE'):
    import hashlib, shutil, subprocess
    _run = subprocess.run
    _kept = os.environ['ATTICUS_SWIFT_CACHE']   # read now: some tests clear the environment

    def _build_once(args, *a, **k):
        """Several tests build the whole app from the same source: within one tests.parallel run the rest copy the first build.
        The key is everything that decides the binary: flags, output name (it names the module), file names and contents."""
        if not (isinstance(args, (list, tuple)) and args and str(args[0]) == 'swiftc' and '-o' in args[:-1]):
            return _run(args, *a, **k)
        words = [str(w) for w in args]; out = words[words.index('-o') + 1]; key = hashlib.sha256()
        for w in words:
            key.update((os.path.basename(w) if w == out or w.endswith('.swift') else w).encode() + b'\0')
            if w.endswith('.swift') and w != out:
                try:
                    with open(w, 'rb') as f: key.update(hashlib.sha256(f.read()).digest())
                except OSError: return _run(args, *a, **k)
        kept = os.path.join(_kept, key.hexdigest())
        if os.path.exists(kept):
            shutil.copy2(kept, out)
            empty = '' if k.get('text') or k.get('universal_newlines') or k.get('encoding') else b''
            return subprocess.CompletedProcess(args, 0, empty, empty)
        result = _run(args, *a, **k)
        if result.returncode == 0 and os.path.exists(out):
            shutil.copy2(out, f'{kept}.{os.getpid()}'); os.replace(f'{kept}.{os.getpid()}', kept)
        return result
    subprocess.run = _build_once


# The app runs one ask per process. A test's in-process atticus.main() left its ask folder, env and relay thread behind;
# the relay polls time.sleep until the folder goes, so a later test's fake clock or sleep mock counted its naps.
import shutil
import atticus
_main = atticus.main


def _one_ask(*a, **k):
    env = dict(os.environ)
    try:
        return _main(*a, **k)
    finally:
        state = os.path.dirname(os.environ.get('ATTICUS_HANDS_STATE', ''))
        if os.environ.get('ATTICUS_HANDS_STATE') != env.get('ATTICUS_HANDS_STATE') and os.path.basename(state).startswith('atticus-hands-'):
            shutil.rmtree(state, True)
        os.environ.clear(); os.environ.update(env)
atticus.main = _one_ask

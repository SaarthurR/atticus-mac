"""Run test modules or test ids side by side, each batch in its own process: python3 -m tests.parallel [--serial] tests.test_a tests.test_b ...

--serial runs one class at a time and prints how long each took: for tests that share one screen (a Mac runner or the VM).
Tests of real windows and animations can miss their moment on a busy machine, so there up to 3 failures in a class are run
once more, each alone. One that passes then is named as such in the output; one that fails again fails the run.

Prints one unittest-style report. Every test found up front must be reported as run, so a batch that dies early
or a test that goes missing fails the run instead of passing quietly.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

BATCH = 12       # tests per process: small enough to split the big modules, big enough to repay a Python start
TIMEOUT = 600    # seconds for one batch: a class that builds the whole app takes minutes


def flat(suite):
    for t in suite:
        yield from flat(t) if isinstance(t, unittest.TestSuite) else (t,)


def batches(names, size):
    """Consecutive tests of one class, `size` at a time, so setUpClass still runs once per batch."""
    out, seen = [], set()
    for t in flat(unittest.defaultTestLoader.loadTestsFromNames(names)):
        name, group = t.id(), type(t)
        if group.__name__ == '_FailedTest':   # a module that cannot import: let unittest report why
            name = t._testMethodName
        if name in seen: continue
        seen.add(name)
        if out and out[-1][0] is group and len(out[-1][1]) < size: out[-1][1].append(name)
        else: out.append((group, [name]))
    return [ids for _, ids in out]


def run(ids, show=False):
    start = time.monotonic()
    try:
        p = subprocess.run([sys.executable, '-m', 'unittest', '-b', *(['-v'] if show else []), *ids], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL, text=True, errors='replace', timeout=TIMEOUT)
        code, text = p.returncode, p.stderr
    except subprocess.TimeoutExpired:
        code, text = 1, f'stopped after {TIMEOUT}s\n'
    ran = re.findall(r'^Ran (\d+) tests? in ', text, re.M)
    count = int(ran[-1]) if ran else 0
    skipped = re.findall(r'^(?:OK|FAILED|NO TESTS RAN) \(.*?skipped=(\d+)', text, re.M)
    if count != len(ids):
        # A skipped class or module counts as one skip and no runs; anything else short of the full batch is a failure.
        whole = code in (0, 5) and count == 0 and skipped
        if not whole:
            code = code or 1
            text += f'\n{"=" * 70}\nERROR: {count} of {len(ids)} tests ran in this batch: {" ".join(ids)}\n'
        else: code = 0
    skips = len(ids) if not count and not code else int(skipped[-1]) if skipped else 0
    if show:
        print(f'{time.monotonic() - start:6.1f}s  {"FAIL" if code else "skip" if skips == len(ids) or not count else "ok  "}  {len(ids)} tests, {skips} skipped  {ids[0].rsplit(".", 1)[0]}', flush=True)
        for name, why in re.findall(r"^(\w+) \([\w.]+\)(?:\n.*)? \.\.\. skipped ['\"](.*)['\"]$", text, re.M): print(f'         skipped {name}: {why}', flush=True)
    return code, len(ids), skips, text


def again(result):
    """One more try, alone, for a class where at most 3 tests failed."""
    code, total, skips, text = result
    failed = sorted(set(re.findall(r'^(?:FAIL|ERROR): \w+ \(([\w.]+)\)', text, re.M)))
    if not code or not 0 < len(failed) <= 3 or any(name.startswith('unittest.') for name in failed): return result
    for name in failed:
        retry, _, _, more = run([name])
        print(f'         {"FAILED TWICE" if retry else "passed on a second try, alone"}: {name}', flush=True)
        if retry: return code, total, skips, text + '\nSecond try:\n' + more
    return 0, total, skips, text


def main(names):
    start = time.monotonic()
    serial = names[:1] == ['--serial']
    names = names[serial:]
    todo = batches(names, sys.maxsize if serial else BATCH)
    if not todo: print('no tests found', file=sys.stderr); return 1
    with ThreadPoolExecutor(1 if serial else max(2, min(4, os.cpu_count() or 2))) as pool:
        done = list(pool.map(lambda ids: again(run(ids, True)) if serial else run(ids), todo))
    for code, _, _, text in done:
        if code: print(text[text.find('=' * 70):] if '=' * 70 in text else text, file=sys.stderr)
    bad = sum(1 for d in done if d[0])
    print(f'Ran {sum(d[1] for d in done)} tests in {time.monotonic() - start:.1f}s ({sum(d[2] for d in done)} skipped, {len(done)} batches, {bad} failed)',
          file=sys.stderr)
    return 1 if bad else 0


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='atticus-swift-') as cache:
        os.environ['ATTICUS_SWIFT_CACHE'] = cache   # tests/__init__.py: identical Swift builds happen once per run
        sys.exit(main(sys.argv[1:]))

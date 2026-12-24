"""Trial only: run named tests, print every Atticus command they give and a picture of the screen when one fails."""
import base64, subprocess, sys, time, unittest
sys.path.insert(0, '.')
import tests
real = subprocess.run
def cut(s, n=700):
    s = s if isinstance(s, str) else ''
    return s if len(s) < n else s[:n] + '…'
def run(args, *a, **k):
    start = time.monotonic(); r = None
    try:
        r = real(args, *a, **k); return r
    finally:
        if isinstance(args, list) and any('Atticus' in str(x) or 'atticus.py' in str(x) for x in args[:2]) and 'swiftc' not in str(args[0]):
            print(f'>> {time.monotonic() - start:.2f}s', [cut(str(x), 160) for x in args[1:]], '->', 'TIMED OUT' if r is None else (r.returncode, cut(r.stdout), cut(r.stderr)), file=sys.__stdout__, flush=True)
subprocess.run = run
n = 0
def look(test):
    global n; n += 1
    real(['screencapture', '-x', '/tmp/t.png'], capture_output=True)
    real(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '45', '-Z', '900', '/tmp/t.png', '--out', '/tmp/t.jpg'], capture_output=True)
    try: print('PIC', f'{n}-{test.id().rsplit(".", 1)[-1][:50]}'.replace(' ', '_'), base64.b64encode(open('/tmp/t.jpg', 'rb').read()).decode(), file=sys.__stdout__, flush=True)
    except OSError as e: print('no picture', e, flush=True)
class Result(unittest.TextTestResult):
    def addFailure(self, t, e): look(t); super().addFailure(t, e)
    def addError(self, t, e): look(t); super().addError(t, e)
# A failure inside the test body is reported after its finally blocks, so the picture shows what is left; commands show the rest.
ok = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])).wasSuccessful()
sys.exit(not ok)

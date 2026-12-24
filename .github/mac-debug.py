"""Trial only: show what the screen-picture test sees on this Mac."""
import base64, json, subprocess, sys, time
sys.path.insert(0, '.')
from tests import test_self_invisible_native as t
C = t.SelfInvisibleTests
def show(name, path):
    small = f'/tmp/{name}.jpg'
    subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '40', '-Z', '640', str(path), '--out', small], capture_output=True)
    print('PIC', name, base64.b64encode(open(small, 'rb').read()).decode(), flush=True)
C.setUpClass()
try:
    subprocess.run(['screencapture', '-x', '/tmp/full.png']); show('screencapture', '/tmp/full.png')
    out = C.root / 'look.jpg'
    print(C.run_app('--look', '1', str(out))); show('look', out)
    subprocess.run(['sips', '-g', 'all', str(out)])
    bmp = str(out) + '.bmp'; subprocess.run(['sips', '-s', 'format', 'bmp', str(out), '--out', bmp], capture_output=True)
    d = open(bmp, 'rb').read(); print('bmp header', d[:64].hex(), 'size', len(d))
    s = 1280 / C.width
    for x, y in [(300, 260), (260, 300), (500, 400), (210, 210), (50, 50)]: print((x, y), t.pixel(out, x * s, (C.height - y) * s))
finally: C.tearDownClass()

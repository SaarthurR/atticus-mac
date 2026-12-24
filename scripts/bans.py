#!/usr/bin/env python3
"""Reads ./bans and fails when a banned pattern shows up more often than its cap. ./check runs it.
usage: bans.py [--tighten | --test]    --tighten lowers every cap to today's count (never raises one)
"""
import fnmatch, re, subprocess, sys, tempfile
from pathlib import Path

SKIP = ('bans', 'bans.py', 'check', 'scripts/bans.py')


def tracked(root):
    out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=root, capture_output=True, check=True)
    return sorted({f for f in out.stdout.decode().split('\0') if f and f not in SKIP})


def rules(root):
    """(line number, regex, why, cap, path globs) for each live line"""
    for n, line in enumerate((root / 'bans').read_text().splitlines()):
        if not line.strip() or line.startswith('#'):
            continue
        c = line.split('\t')
        if len(c) < 2:
            sys.exit(f'bans line {n + 1}: needs <regex><TAB><why>')
        try:
            yield n, re.compile(c[0]), c[1], int(c[2]) if len(c) > 2 and c[2] else 0, c[3].split() if len(c) > 3 else ['*']
        except (re.error, ValueError) as e:
            sys.exit(f'bans line {n + 1}: {e}')


def hits(root, files, rx, globs):
    keep = [g for g in globs if g[0] != '!'] or ['*']
    drop = [g[1:] for g in globs if g[0] == '!']
    for f in files:
        if not any(fnmatch.fnmatch(f, g) for g in keep) or any(fnmatch.fnmatch(f, g) for g in drop):
            continue
        try:
            text = (root / f).read_text()
        except (UnicodeDecodeError, OSError):
            continue
        yield from (f'{f}:{i}: {s.strip()[:120]}' for i, s in enumerate(text.splitlines(), 1) if rx.search(s))


def run(root, tighten=False):
    files, lines, bad = tracked(root), (root / 'bans').read_text().splitlines(), 0
    for n, rx, why, cap, globs in rules(root):
        found = list(hits(root, files, rx, globs))
        if len(found) > cap:
            bad = 1
            print(f'BANNED ({len(found)}, cap {cap}): {why}\n  Fix the cause. Do not raise the cap.')
            print('\n'.join('  ' + h for h in found[:15]))
        elif len(found) < cap:
            if tighten:
                c = lines[n].split('\t')
                c[2] = str(len(found))
                lines[n] = '\t'.join(c)
            print(f'{"lowered" if tighten else "can lower"} {cap} -> {len(found)}: {why}')
    if tighten:
        (root / 'bans').write_text('\n'.join(lines) + '\n')
    return bad


def test():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        subprocess.run(['git', 'init', '-q', d], check=True)
        (root / 'ui').mkdir()
        (root / 'ui/a.ts').write_text('sleep()\nsleep()\nimport main\n')
        (root / 'b.ts').write_text('import main\n')
        def go(text, **k):
            (root / 'bans').write_text(text)
            return run(root, **k)
        assert go('sleep\tno sleeps\n') == 1
        assert go('sleep\tno sleeps\t1\n') == 1
        assert go('sleep\tno sleeps\t2\n') == 0
        assert go('import main\tui never imports main\t0\tui/*\n') == 1
        assert go('import main\tonly ui may\t0\t*.ts !ui/* !b.ts\n') == 0
        assert go('sleep\tno sleeps\t9\n', tighten=True) == 0
        assert (root / 'bans').read_text() == 'sleep\tno sleeps\t2\n'
    print('bans: selftest PASS')


if __name__ == '__main__':
    if '--test' in sys.argv:
        test()
    else:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True, check=True).stdout.strip()
        sys.exit(run(Path(top), '--tighten' in sys.argv))

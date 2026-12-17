"""Release check: no debug code in the Lua that a build ships.

  python tools/check_debug.py <build out-dir>

Reads each Lua source that the build compiled (<out-dir>/src/**/*.lua) and the game's own decompiled source of the same
script (decompiled/). Only the lines that the mod added are checked, so the game's own calls (the game gives gold in its
own scripts) do not count. Exit 1 if an added line has a debug pattern below.

Debug patterns:
  - AddGameMoney: gold codes, the old way to report from inside a battle. A shipped one gives players free gold.
  - MONEY_IS_POWER_HIT: a test sound used as a marker.
  - TSLOG_ON = true / TSLOG_PATH = "...": the dev log, only from mods/test_logging.
A line that must stay can end with the comment `-- release-ok`.
"""
import collections, glob, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PATTERNS = [
    (re.compile(r'\bAddGameMoney\b'), 'gold code (AddGameMoney)'),
    (re.compile(r'MONEY_IS_POWER_HIT'), 'test sound marker'),
    (re.compile(r'^\s*TSLOG_ON\s*=\s*true'), 'dev log switched on'),
    (re.compile(r'^\s*TSLOG_PATH\s*=\s*["\']'), 'dev log path'),
]


def added_lines(vanilla, built):
    """The lines of `built` that occur more often than in `vanilla` (compared without indentation), with their
    1-based line numbers. A count, not a diff: a diff can align an added line with a game line and miss it."""
    left = collections.Counter(x.strip() for x in vanilla)
    for j, line in enumerate(built):
        k = line.strip()
        if left[k] > 0: left[k] -= 1
        else: yield j + 1, line


def check(out_dir):
    src = os.path.join(out_dir, 'src')
    files = sorted(glob.glob(os.path.join(src, '**', '*.lua'), recursive=True))
    if not files: sys.exit(f'no Lua sources in {src}: give a build out-dir')
    found = []
    for f in files:
        rel = os.path.relpath(f, src)
        built = open(f, encoding='utf-8', errors='replace').read().splitlines()
        van_path = os.path.join(ROOT, 'decompiled', rel)
        vanilla = open(van_path, encoding='utf-8', errors='replace').read().splitlines() if os.path.isfile(van_path) else []
        for n, line in added_lines(vanilla, built):
            if line.rstrip().endswith('-- release-ok'): continue
            code = line.split('--', 1)[0]
            for rx, what in PATTERNS:
                if rx.search(code):
                    found.append(f'{rel.replace(os.sep, "/")}:{n}: {what}: {line.strip()[:120]}')
    return len(files), found


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    n, found = check(sys.argv[1])
    for x in found: print(x)
    print(f'{n} Lua file(s) checked, {len(found)} debug line(s)' + ('' if found else ': OK'))
    sys.exit(1 if found else 0)

"""Assemble the player download: release/TSMod_v<version>/ and release/TSMod_v<version>.zip.

  python tools/make_release.py --version 1.0.2 --pak build/TSMod_P.pak
  python tools/make_release.py --version 1.0.2 --editor-only   (refresh only SaveEditor/, keep the pak that is there)
  Add --nexus to also write release/nexus/TSMod_v<version>.zip (pak + README, nothing else) and
  release/nexus/TSMod_SaveEditor_v<version>.zip (the same editor without .bat and .sh files: started from a .pyw).

Contents:
  TSMod_P.pak                    the release pak (copied from --pak)
  README.txt                     release/TSMod_v<version>/README.txt (kept as is; edit it there)
  SaveEditor/                    the save editor, self-contained:
    TSMod Save Editor.bat        Windows launcher (calls tools/saveeditor/TSModSaveEditor.bat)
    TSMod Save Editor.sh         Linux / Steam Deck launcher
    tools/saveeditor/...         the editor (no cache, backups, __pycache__ or dev generators)
    tools/<module>.py            the tools modules it imports (found by following its imports)
Writes only under release/. In the zip, the .sh and .bat launchers get the Unix mode 755 and the other files 644.
Thus the launchers can run after an unzip on Linux and Steam Deck.
"""
import argparse, ast, hashlib, os, re, shutil, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
RELEASE = os.path.join(ROOT, 'release')
SKIP_DIRS = {'__pycache__', 'editor_data', 'cache', 'backups'}
SKIP_FILES = {'make_story_data.py', 'make_forward_data.py'}        # dev generators (need the decompiled scripts)


def editor_deps():
    """tools/*.py modules the editor imports, transitively."""
    local = {os.path.splitext(f)[0] for f in os.listdir(TOOLS) if f.endswith('.py')}
    se = os.path.join(TOOLS, 'saveeditor')
    todo = [os.path.join(se, f) for f in os.listdir(se) if f.endswith(('.py', '.pyw')) and f not in SKIP_FILES]
    seen, need = set(), set()
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f)
        src = open(f, encoding='utf-8', errors='replace').read()
        mods = set()
        for n in re.findall(r'^\s*import ([\w, ]+)', src, re.M):
            mods |= {x.strip().split(' as ')[0] for x in n.split(',')}
        mods |= set(re.findall(r'^\s*from ([\w.]+) import', src, re.M))
        for m in mods:
            b = m.split('.')[0]
            if b in local and b not in need:
                need.add(b); todo.append(os.path.join(TOOLS, b + '.py'))
    return sorted(need)


BAT = '@echo off\r\nrem Starts the TSMod Save Editor (tools\\saveeditor\\TSModSaveEditor.bat).\r\n' \
      'call "%~dp0tools\\saveeditor\\TSModSaveEditor.bat" %*\r\n'
SH = '#!/bin/sh\n# Starts the TSMod Save Editor (tools/saveeditor/TSModSaveEditor.sh).\n' \
     'exec sh "$(cd "$(dirname "$0")" && pwd)/tools/saveeditor/TSModSaveEditor.sh" "$@"\n'


# The Nexus editor's only launcher. It must still parse on an old Python 3, so that the message can show.
PYW = '''"""Starts the TSMod Save Editor. Windows: double-click this file. Linux / Steam Deck: python3 "TSMod Save Editor.pyw" in a terminal."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))


def stop(text):
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror('TSMod Save Editor', text)
    except Exception:
        print(text)
    sys.exit(1)


if sys.version_info < (3, 11):
    stop('The TSMod Save Editor needs Python 3.11 or newer. This is Python ' + sys.version.split()[0] + '. A newer one is free at python.org.')
if not os.path.isdir(os.path.join(HERE, 'tools', 'saveeditor')):
    stop('The tools folder is missing. Unzip the whole download first, then start this file from the unzipped folder.')
try:
    import tkinter
except ImportError:
    stop('This Python has no Tk. On Linux, install the python3-tk package.')
from saveeditor.app import main
main()
'''
LAUNCHERS = {'TSModSaveEditor.bat', 'TSModSaveEditor.sh', 'TSModSaveEditor.pyw', 'pycheck.py'}
START_NEXUS = '''## Start it
Needs Python 3.11 or newer with Tk.
- **Windows:** install Python from python.org if you don't have it, then double-click `TSMod Save Editor.pyw`. If Windows
  asks which program to use, pick Python. If nothing opens: click the folder window's address bar, type `cmd`, press
  Enter, then type `py "TSMod Save Editor.pyw"` and press Enter.
- **Steam Deck (Desktop Mode) and Linux:** open a terminal in this folder and run `python3 "TSMod Save Editor.pyw"`.
'''


def nexus_readme(text, version):
    """README.txt for the Nexus files, where the editor is a separate download."""
    a, b = text.index('SAVE EDITOR (folder SaveEditor)'), text.index('Turn off Steam Cloud for the game before editing saves')
    text = text[:a] + '''SAVE EDITOR (separate download)
Get "TSMod Save Editor" from the optional files on the mod page and unzip it anywhere. It needs Python 3.11 or newer.
Windows: install Python from python.org if you don't have it, then double-click "TSMod Save Editor.pyw". If Windows
  asks which program to use, pick Python. If nothing opens: click the folder window's address bar, type cmd, press
  Enter, then type  py "TSMod Save Editor.pyw"  and press Enter.
Steam Deck / Linux (Desktop Mode): open a terminal in that folder and run
  python3 "TSMod Save Editor.pyw"
'''.replace('\n', '\r\n' if '\r\n' in text else '\n') + text[b:]
    old = 'SaveEditor\\tools\\saveeditor\\README.md'
    assert text.count(old) == 1
    return text.replace(old, "tools\\saveeditor\\README.md in the editor's folder")


def make_nexus(out, version):
    base = os.path.join(RELEASE, 'nexus'); mod, ed = f'TSMod_v{version}', f'TSMod_SaveEditor_v{version}'
    for n in (mod, ed):
        shutil.rmtree(os.path.join(base, n), ignore_errors=True)
    os.makedirs(os.path.join(base, mod))
    shutil.copy2(os.path.join(out, 'TSMod_P.pak'), os.path.join(base, mod, 'TSMod_P.pak'))
    text = nexus_readme(open(os.path.join(out, 'README.txt'), encoding='utf-8', newline='').read(), version)
    build_editor(os.path.join(base, ed), scripts=False)
    for n in (mod, ed):
        open(os.path.join(base, n, 'README.txt'), 'w', encoding='utf-8', newline='').write(text)
        zip_folder(os.path.join(base, n), os.path.join(base, n + '.zip'), n, unix=False)
        print(f'{os.path.join(base, n + ".zip")}: {os.path.getsize(os.path.join(base, n + ".zip")):,} bytes')


def build_editor(dst, scripts=True):
    if os.path.isdir(dst): shutil.rmtree(dst)
    se_src, se_dst = os.path.join(TOOLS, 'saveeditor'), os.path.join(dst, 'tools', 'saveeditor')
    for base, dirs, files in os.walk(se_src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(base, se_src)
        for f in files:
            if f in SKIP_FILES or f.endswith('.pyc') or (not scripts and f in LAUNCHERS): continue
            os.makedirs(os.path.join(se_dst, rel), exist_ok=True)
            shutil.copy2(os.path.join(base, f), os.path.join(se_dst, rel, f))
    deps = editor_deps()
    for m in deps:
        shutil.copy2(os.path.join(TOOLS, m + '.py'), os.path.join(dst, 'tools', m + '.py'))
    if scripts:
        open(os.path.join(dst, 'TSMod Save Editor.bat'), 'w', newline='').write(BAT)
        open(os.path.join(dst, 'TSMod Save Editor.sh'), 'w', newline='\n').write(SH)
    else:
        ast.parse(PYW)                                      # a launcher that doesn't parse must not ship
        open(os.path.join(dst, 'TSMod Save Editor.pyw'), 'w', encoding='utf-8', newline='\n').write(PYW)
        p = os.path.join(se_dst, 'README.md'); s = open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
        a, b = s.index('## Start it'), s.index('  - The editor finds the game and its saves in every Steam library')
        c = s.index('- Without a launcher:'); d = s.index('\n', c) + 1
        open(p, 'w', encoding='utf-8', newline='\n').write(s[:a] + START_NEXUS + s[b:c] + s[d:])
    return deps


def zip_folder(folder, zpath, top, unix=True):
    """Writes each file of `folder` into `zpath` below the folder name `top`, with Unix modes.

    `zipfile` on Windows writes no Unix mode. Then an unzip on Linux gives files that cannot run.
    """
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(folder):
            dirs.sort()
            for f in sorted(files):
                p = os.path.join(base, f)
                info = zipfile.ZipInfo.from_file(p, os.path.join(top, os.path.relpath(p, folder)).replace(os.sep, '/'))
                mode = 0o755 if f.endswith(('.sh', '.bat')) else 0o644
                if unix:
                    info.external_attr = (0o100000 | mode) << 16
                    info.create_system = 3                  # Unix, so that unzip reads the mode
                else:
                    info.external_attr, info.create_system = 0x20, 0      # like Windows' own ZIP
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(p, 'rb') as src:
                    z.writestr(info, src.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True, help='the release version, for example 1.0.2')
    ap.add_argument('--pak'); ap.add_argument('--editor-only', action='store_true')
    ap.add_argument('--nexus', action='store_true', help='also write the two Nexus Mods zips')
    a = ap.parse_args()
    OUT = os.path.join(RELEASE, f'TSMod_v{a.version}')
    os.makedirs(OUT, exist_ok=True)
    if not a.editor_only:
        if not a.pak or not os.path.isfile(a.pak): sys.exit('--pak <built TSMod_P.pak> is required')
        # The pak must come from a build out-dir (build_mod.py --out), so the Lua it ships can be checked for debug code.
        import check_debug
        if not os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(a.pak)), 'src')):
            sys.exit('the pak must be in a build_mod.py --out folder, so check_debug.py can read its Lua sources')
        n, found = check_debug.check(os.path.dirname(os.path.abspath(a.pak)))
        if found: sys.exit('debug code in the build (tools/check_debug.py):\n' + '\n'.join(found))
        print(f'check_debug: {n} Lua file(s), no debug code')
        shutil.copy2(a.pak, os.path.join(OUT, 'TSMod_P.pak'))
    deps = build_editor(os.path.join(OUT, 'SaveEditor'))
    if not os.path.isfile(os.path.join(OUT, 'README.txt')): sys.exit(f'{OUT}{os.sep}README.txt is missing')
    zpath = OUT + '.zip'
    zip_folder(OUT, zpath, os.path.basename(OUT))
    if a.nexus: make_nexus(OUT, a.version)
    pak = os.path.join(OUT, 'TSMod_P.pak')
    h = hashlib.sha256(open(pak, 'rb').read()).hexdigest().upper() if os.path.isfile(pak) else 'none'
    print(f'editor deps: {", ".join(deps)}')
    print(f'{zpath}: {os.path.getsize(zpath):,} bytes; pak SHA-256 {h}')


if __name__ == '__main__':
    main()

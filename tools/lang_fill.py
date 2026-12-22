"""Copy the mod's English text edits into the game's other language tables (used by build_mod.py).

The mods only write DataTables/.../Text/en/. The game reads one text folder per language, so without this the new rows
are missing for everyone who doesn't play in English. For every edit of an English text table:

- new row: added to each language with the same id. If our English text is word for word a line of the vanilla English
  table, the other languages get the game's own translation of that line; otherwise they get our English text.
- vanilla row we change (cut battle dialogue): a language that has its own text there keeps it. It gets our English
  only where its line is empty or the same as the vanilla English one. Japanese always keeps its original lines.

  python tools/lang_fill.py <build out-dir>     compare every staged language table with the staged English one
"""
import copy, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LANGS = ('cn', 'de', 'es', 'fr', 'it', 'jp', 'ko', 'tw')
EN = '/Text/en/'


def _exact(pak, table):
    """The table's path as the pak spells it (Japanese has "GOP_text_Quest"), or None."""
    p = ('TRIANGLE_STRATEGY/Content/' + table + '.uasset').lower()
    hit = next((k for k in _names(pak) if k.lower() == p), None)
    return hit and hit[len('TRIANGLE_STRATEGY/Content/'):-7]


def _names(pak):
    return pak.files


def _rows(pak, table):
    """{row: Text} of a vanilla text table, or None when the language has no such table."""
    import dtparse
    p = 'TRIANGLE_STRATEGY/Content/' + table
    try: ua, ue = pak.read(p + '.uasset'), pak.read(p + '.uexp')
    except KeyError: return None
    return {k: r['Text']['v'] for k, r in dtparse.parse_bytes(ua, ue)[1].items() if 'Text' in r}


def translation(text, source, by_text, en, other):
    """The game's own translation of an English line, or None. Prefers the row ours was copied from."""
    rows = by_text.get(text, [])
    if not text or not rows: return None
    if en.get(source) == text: rows = [source] + rows
    return next((other[r] for r in rows if other.get(r)), None)


def expand(edits, pak):
    """The extra edits for the other languages."""
    out, by_table = [], {}
    for e in edits:
        if EN in e['table']: by_table.setdefault(e['table'], []).append(e)
    for table, tedits in by_table.items():
        en = _rows(pak, table); by_text = {}
        for r, t in en.items(): by_text.setdefault(t, []).append(r)
        source = {}
        for e in tedits:
            if 'add_row' in e: source[e['add_row']] = e['copy_from']
            for r in e.get('add_rows', []): source[r['row']] = r['copy_from']
        for lang in LANGS:
            dst = _exact(pak, table.replace(EN, f'/Text/{lang}/'))
            if dst is None: print(f'  NOTE no {lang} version of {table}: skipped'); continue
            other = _rows(pak, dst)
            n = [0, 0, 0]
            for e in tedits:
                x = copy.deepcopy(e); x['table'] = dst
                if 'field' in e and e['field'] == 'Text':
                    r = e['row']
                    if r in source:
                        t = translation(e['value'], source[r], by_text, en, other)
                        n[0 if t is None else 1] += 1
                        if t is not None: x['value'] = t
                    elif lang == 'jp' or r not in other or (other[r].strip() and other[r] != en.get(r)):
                        n[2] += 1; continue
                    else: n[0] += 1
                out.append(x)
            print(f'  {dst.split("/Text/")[1]}: {n[0]} English, {n[1]} official translation, {n[2]} kept')
    return out


def check(out_dir):
    import dtparse, paths, tspak
    pak = tspak.Pak(paths.game_pak()); stage = os.path.join(out_dir, 'stage', 'TRIANGLE_STRATEGY', 'Content'); bad = 0
    def staged(t):
        p = os.path.join(stage, *t.split('/')) + '.uasset'
        return {k: r['Text']['v'] for k, r in dtparse.parse(p)[1].items()} if os.path.isfile(p) else None
    for root, _, files in os.walk(stage):
        for f in files:
            t = os.path.relpath(os.path.join(root, f), stage).replace('\\', '/')
            if EN not in t or not t.endswith('.uasset'): continue
            t = t[:-7]; en, ven = staged(t), _rows(pak, t); new = set(en) - set(ven)
            for lang in LANGS:
                d = _exact(pak, t.replace(EN, f'/Text/{lang}/')) or t.replace(EN, f'/Text/{lang}/'); o, vo = staged(d), _rows(pak, d)
                if o is None:
                    print(f'{"--" if vo is None else "??"} {d.split("/Text/")[1]}: not in the build' + ('' if vo is None else ' (nothing to change)')); bad += bool(new); continue
                miss = [r for r in new if r not in o]; empty = [r for r in new if en[r] and not o.get(r)]
                lost = [r for r in vo if r not in o or (o[r] != vo[r] and vo[r].strip() and vo[r] != ven.get(r))]
                tags = [r for r in new if r in o and o[r] != en[r] and sorted(re.findall(r'\{\w*\}', o[r])) != sorted(re.findall(r'\{\w*\}', en[r]))]
                ok = not (miss or empty or lost or tags); bad += not ok
                print(f'{"OK" if ok else "!!"} {d.split("/Text/")[1]}: {len(new)} new rows, {sum(o[r] != en[r] for r in new if r in o)} translated'
                      + ('' if ok else f'; missing {miss[:3]} empty {empty[:3]} official text lost {lost[:3]} placeholders {tags[:3]}'))
    print('LANGUAGES OK' if not bad else f'{bad} PROBLEM(S)'); return bad


if __name__ == '__main__':
    for s in (sys.stdout,): s.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(1 if check(sys.argv[1]) else 0)

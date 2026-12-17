#!/usr/bin/env python3
"""Copy Library tools into another code base as one self-contained package.

    python tools/vendor.py --list
    python tools/vendor.py --show ANA-OLS-01
    python tools/vendor.py ANA-OLS-01 WB-IMPORT-01 --into ../my-app/src [--package kpa_lib]

For each tool in TOOLS.json the module and every Library module it imports
(transitively) are copied flat into <into>/<package>/. Bare intra-library
imports are rewritten to relative imports, so the package works with no
PYTHONPATH changes. <package>/VENDORED.json records the Library commit, each
file's git blob SHA, third-party requirements and each tool's limits; the
component SOURCE.json files are copied to <package>/provenance/.
Re-running with more tool IDs adds to the same package. A file that already
exists with different content is refused unless --upgrade is given.
No network access, installation or test execution.
"""
import argparse, ast, hashlib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEARCH = ('components', 'examples')


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def load_tools():
    spec = json.loads((ROOT/'TOOLS.json').read_text())
    if spec.get('schema') != 'kpa-tools-1':
        raise SystemExit('Unsupported TOOLS.json schema')
    return {t['id']: t for t in spec['tools']}


def module_index():
    """Map importable module name -> file, for every Library .py module."""
    index = {}
    for top in SEARCH:
        for p in sorted((ROOT/top).rglob('*.py')):
            if '__pycache__' in p.parts:
                continue
            if p.stem in index:
                raise SystemExit(f'Ambiguous module name {p.stem}: {index[p.stem]} and {p}')
            index[p.stem] = p
    return index


def imports(path):
    """(library-candidate names, all top-level names) imported anywhere in the file."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(), str(path))):
        if isinstance(node, ast.Import):
            names.update(a.name.split('.')[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split('.')[0])
    return names


def closure(start, index):
    files, todo, third = {}, [start], set()
    while todo:
        p = todo.pop()
        if p.stem in files:
            continue
        files[p.stem] = p
        for name in imports(p):
            if name in index:
                todo.append(index[name])
            elif name not in sys.stdlib_module_names:
                third.add(name)
    return files, third


def rewrite(text, local):
    """Turn bare imports of vendored modules into package-relative imports."""
    def from_(m):
        return f"{m.group(1)}from .{m.group(2)} import" if m.group(2) in local else m.group(0)
    def import_(m):
        mods = [s.strip() for s in m.group(2).split(',')]
        if all(s.split(' as ')[0] in local for s in mods):
            return m.group(1) + 'from . import ' + ', '.join(mods)
        if any(s.split(' as ')[0] in local for s in mods):
            raise SystemExit('Mixed library/third-party import line; split it: ' + m.group(0))
        return m.group(0)
    text = re.sub(r'(?m)^(\s*)from ([A-Za-z_][A-Za-z0-9_]*) import', from_, text)
    return re.sub(r'(?m)^(\s*)import ([A-Za-z_][A-Za-z0-9_]*(?:\s+as\s+\w+)?(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*(?:\s+as\s+\w+)?)*)\s*$', import_, text)


def git(*args):
    try:
        return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def provenance(tool_ids, module_paths):
    """(component ID, SOURCE.json path) for the tools and for every component whose file is vendored."""
    manifest = json.loads((ROOT/'MANIFEST.json').read_text())
    comps = manifest['components']
    comps = comps.values() if isinstance(comps, dict) else comps
    rels = {p.relative_to(ROOT).as_posix() for p in module_paths}
    return sorted({(c['id'], c['source']) for c in comps
                   if c.get('source') and (c['id'] in tool_ids or c.get('path') in rels)})


def vendor(ids, into, package, upgrade):
    tools, index = load_tools(), module_index()
    unknown = [i for i in ids if i not in tools]
    if unknown:
        raise SystemExit('Unknown tool ID(s): ' + ', '.join(unknown) + '. Try --list.')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', package):
        raise SystemExit('Package must be a Python identifier')
    dest = Path(into).resolve()/package
    meta_path = dest/'VENDORED.json'
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else dict(schema='kpa-vendored-1', tools={}, files={}, third_party=[])
    files, third = {}, set(meta['third_party'])
    for i in ids:
        f, t = closure(ROOT/tools[i]['module'], index)
        files.update(f); third.update(t)
    local = set(files) | {Path(p).stem for p in meta['files']}
    commit = git('rev-parse', 'HEAD')
    planned = {}
    for name, p in sorted(files.items()):
        rel = p.relative_to(ROOT).as_posix()
        raw = p.read_bytes()
        committed = git('rev-parse', f'HEAD:{rel}')
        out = rewrite(raw.decode(), local).encode()
        target = dest/f'{name}.py'
        if target.exists() and target.read_bytes() != out and not upgrade:
            raise SystemExit(f'{target} exists with different content; re-run with --upgrade to replace it')
        planned[target] = out
        meta['files'][f'{name}.py'] = dict(library_path=rel, library_blob=blob(raw), matches_commit=committed == blob(raw))
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'provenance').mkdir(exist_ok=True)
    for target, out in planned.items():
        target.write_bytes(out)
    init = dest/'__init__.py'
    if not init.exists():
        init.write_text('"""Vendored from the KPA Library; see VENDORED.json. Edit upstream, then re-vendor."""\n')
    for cid, src in provenance(set(ids), files.values()):
        (dest/'provenance'/f'{cid}.SOURCE.json').write_bytes((ROOT/src).read_bytes())
    for i in ids:
        t = tools[i]
        meta['tools'][i] = {k: t[k] for k in ('status', 'need', 'module', 'entry_points', 'limits', 'validation')}
    meta.update(library_repository='khoabui0311-dev/Library', library_commit=commit,
                library_worktree_clean=all(v['matches_commit'] for v in meta['files'].values()),
                third_party=sorted(third))
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + '\n')
    return dest, sorted(files), sorted(third)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('ids', nargs='*', help='tool IDs from TOOLS.json')
    ap.add_argument('--into', help='directory that will contain the package')
    ap.add_argument('--package', default='kpa_lib')
    ap.add_argument('--upgrade', action='store_true', help='replace files that differ from this Library version')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--show', metavar='ID')
    a = ap.parse_args(argv)
    tools = load_tools()
    if a.list:
        for t in tools.values():
            print(f"{t['id']:<18} {t['status']:<12} {t['need']}")
        return
    if a.show:
        if a.show not in tools:
            raise SystemExit('Unknown tool ID')
        print(json.dumps(tools[a.show], indent=2)); return
    if not a.ids or not a.into:
        ap.error('give tool IDs and --into, or --list / --show')
    dest, files, third = vendor(a.ids, a.into, a.package, a.upgrade)
    print(f'Vendored {", ".join(a.ids)} -> {dest}')
    print('Files: ' + ', '.join(f + '.py' for f in files))
    print('Third-party requirements: ' + (', '.join(third) or 'none'))


if __name__ == '__main__':
    main()

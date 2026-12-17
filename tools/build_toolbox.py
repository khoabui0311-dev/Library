#!/usr/bin/env python3
"""Generate toolbox/<file>.py: one self-contained, copy-paste file per tool in TOOLS.json.

    python tools/build_toolbox.py           # regenerate toolbox/
    python tools/build_toolbox.py --check   # fail if toolbox/ is out of date (CI)

Each file inlines the tool's module and every Library module it imports, in
dependency order, with intra-library imports removed and stdlib/third-party
imports hoisted. The header documents use, requirements, limits, validation,
an example and the exact source blobs. Edit the components, never toolbox/.
"""
import argparse, ast, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'toolbox'
SEARCH = ('components', 'examples')


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def module_index():
    index = {}
    for top in SEARCH:
        for p in sorted((ROOT/top).rglob('*.py')):
            if '__pycache__' in p.parts:
                continue
            if p.stem in index:
                raise SystemExit(f'Ambiguous module name {p.stem}: {index[p.stem]} and {p}')
            index[p.stem] = p
    return index


def parse(path):
    return ast.parse(path.read_text(), str(path))


def local_deps(tree, index, path):
    deps = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and node.module.split('.')[0] in index:
            if node not in tree.body:
                raise SystemExit(f'{path}: function-level Library import of {node.module} cannot be bundled')
            deps.append(node.module)
        elif isinstance(node, ast.Import) and any(a.name.split('.')[0] in index for a in node.names):
            raise SystemExit(f'{path}: use "from <module> import <names>" for Library modules')
    return deps


def order(start, index):
    seen, out = set(), []
    def visit(name, stack):
        if name in stack:
            raise SystemExit('Import cycle: ' + ' -> '.join([*stack, name]))
        if name in seen:
            return
        for d in local_deps(parse(index[name]), index, index[name]):
            visit(d, [*stack, name])
        seen.add(name); out.append(name)
    visit(start, [])
    return out


def defined(tree):
    names = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                names.update(x.id for x in ast.walk(t) if isinstance(x, ast.Name))
    return names - {'__all__'}


def bundle(tool, index):
    mods = order(Path(tool['module']).stem, index)
    owners, imports, bodies, sources, third, bound_by = {}, [], [], [], set(), {}
    for name in mods:
        path = index[name]; text = path.read_text(); tree = ast.parse(text); lines = text.splitlines()
        for sym in defined(tree):
            if sym in owners:
                raise SystemExit(f'Name clash {sym!r} in {owners[sym]} and {name}; rename before bundling')
            owners[sym] = name
        drop, aliases = set(), []
        for n in tree.body:
            span = set(range(n.lineno, n.end_lineno + 1))
            if isinstance(n, ast.Expr) and isinstance(getattr(n, 'value', None), ast.Constant) and isinstance(n.value.value, str) and n is tree.body[0]:
                drop |= span
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module.split('.')[0] in index:
                drop |= span
                aliases += [f'{a.asname} = {a.name}' for a in n.names if a.asname and a.asname != a.name]
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                drop |= span
                for a in n.names:
                    stmt = (f'from {n.module} import {a.name}' if isinstance(n, ast.ImportFrom) else f'import {a.name}') + (f' as {a.asname}' if a.asname else '')
                    bound = a.asname or a.name.split('.')[0]
                    if bound in bound_by and bound_by[bound] != stmt:
                        raise SystemExit(f'Import name clash {bound!r}: {bound_by[bound]} vs {stmt}')
                    if bound not in bound_by:
                        bound_by[bound] = stmt; imports.append(stmt)
                mod = n.module if isinstance(n, ast.ImportFrom) else n.names[0].name
                for m in ([mod] if isinstance(n, ast.ImportFrom) else [a.name for a in n.names]):
                    if m.split('.')[0] not in sys.stdlib_module_names:
                        third.add(m.split('.')[0])
            elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__all__' for t in n.targets):
                drop |= span
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)) and node not in tree.body:
                for m in ([node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]):
                    if m and m.split('.')[0] not in sys.stdlib_module_names:
                        third.add(m.split('.')[0] + ' (optional, imported inside a function)')
        body = '\n'.join(l for i, l in enumerate(lines, 1) if i not in drop).strip('\n')
        rel = path.relative_to(ROOT).as_posix()
        doc = ast.get_docstring(tree)
        intro = f'# ---- from {rel}' + (''.join(f'\n# {l}' if l else '\n#' for l in doc.splitlines()) if doc else '')
        bodies.append(intro + '\n\n' + body + ('\n' + '\n'.join(aliases) if aliases else ''))
        sources.append(f'{rel} @ git blob {blob(path.read_bytes())}')
    third = sorted(third, key=lambda s: ('(' in s, s))
    ex = tool['example'].rstrip('\n')
    header = '\n'.join([
        f'r"""{tool["id"]} ({tool["status"]}) - {tool["need"]}', '',
        'Single-file copy from the KPA Library (github.com/khoabui0311-dev/Library), generated by',
        'tools/build_toolbox.py. Copy this one file into your repository and import from it.',
        'Do not edit the copy; fix the component in the Library and copy the regenerated file again.', '',
        'Entry points:', *[f'    {e}' for e in tool['entry_points']], '',
        f'Returns: {tool["returns"]}', '',
        'Requires: ' + (', '.join(third) or 'Python standard library only') + '  (Python >= 3.11; CI uses 3.13)', '',
        f'Limits: {tool["limits"]}', '',
        f'Validation: {tool["validation"]}', '',
        'Example:', *[f'    {l}' for l in ex.splitlines()], '',
        f'License: {tool["license"]}', '',
        'Sources:', *[f'    {s}' for s in sources],
        *license_texts(tool),
        '"""'])
    clash = set(owners) & set(bound_by)
    if clash:
        raise SystemExit(f'Defined names shadow imports: {sorted(clash)}')
    std = sorted(i for i in imports if i.split()[1].split('.')[0] in sys.stdlib_module_names)
    ext = sorted(i for i in imports if i not in std)
    return header + '\n' + '\n'.join(std) + ('\n\n' + '\n'.join(ext) if ext else '') + '\n\n\n' + '\n\n\n'.join(bodies) + '\n'


def license_texts(tool):
    out = []
    for path in tool.get('license_files', []):
        text = (ROOT/path).read_text().rstrip()
        out += ['', f'---- Upstream license ({path}) ----', *text.splitlines()]
    return out


def bundle_js(tool):
    path = ROOT/tool['module']; text = path.read_text()
    if any(l.lstrip().startswith('import ') for l in text.splitlines()):
        raise SystemExit(f'{path}: JavaScript tools must be standalone (no imports) to be copied as one file')
    ex = tool['example'].rstrip('\n')
    head = [f'{tool["id"]} ({tool["status"]}) - {tool["need"]}', '',
            'Single-file copy from the KPA Library (github.com/khoabui0311-dev/Library), generated by',
            'tools/build_toolbox.py. Copy this one file into your project and import from it (ES module).',
            'Do not edit the copy; fix the component in the Library and copy the regenerated file again.', '',
            'Exports:', *[f'    {e}' for e in tool['entry_points']], '',
            f'Returns: {tool["returns"]}', '',
            'Requires: no dependencies; any ES2020 runtime (browser or Node >= 18; CI uses Node 22).', '',
            f'Limits: {tool["limits"]}', '',
            f'Validation: {tool["validation"]}', '',
            'Example:', *[f'    {l}' for l in ex.splitlines()], '',
            f'License: {tool["license"]}', '',
            'Sources:', f'    {path.relative_to(ROOT).as_posix()} @ git blob {blob(path.read_bytes())}',
            *license_texts(tool)]
    body = '\n'.join(head)
    if '*/' in body:
        raise SystemExit(f'{tool["id"]}: header text must not contain */')
    return '/*\n' + '\n'.join((' * ' + l).rstrip() for l in head) + '\n */\n' + text


def build():
    spec = json.loads((ROOT/'TOOLS.json').read_text())
    index = module_index()
    return {t['file']: (bundle_js(t) if t['file'].endswith('.mjs') else bundle(t, index)) for t in spec['tools']}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    files = build()
    stale = [f for f, text in files.items() if not (ROOT/f).exists() or (ROOT/f).read_text() != text]
    extra = [p.relative_to(ROOT).as_posix() for p in sorted(OUT.glob('*.*')) if p.relative_to(ROOT).as_posix() not in files] if OUT.exists() else []
    if a.check:
        if stale or extra:
            raise SystemExit('toolbox/ out of date: ' + ', '.join(stale + extra) + '. Run python tools/build_toolbox.py')
        print(f'toolbox/ up to date ({len(files)} files)'); return
    OUT.mkdir(exist_ok=True)
    for f in extra:
        (ROOT/f).unlink()
    for f, text in files.items():
        (ROOT/f).write_text(text)
    print('Wrote ' + ', '.join(files))


if __name__ == '__main__':
    main()

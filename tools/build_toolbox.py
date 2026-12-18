#!/usr/bin/env python3
"""Generate toolbox/<file>.py: one self-contained, copy-paste file per tool in TOOLS.json.

    python tools/build_toolbox.py           # regenerate toolbox/
    python tools/build_toolbox.py --check   # fail if toolbox/ is out of date (CI)

Each file inlines the tool's module and every Library module it imports, in
dependency order, with intra-library imports removed and stdlib/third-party
imports hoisted. The header documents use, requirements, limits, validation,
an example and the exact source blobs. Edit the components, never toolbox/.
"""
import argparse, ast, hashlib, json, re, sys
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
            if node not in tree.body or len(node.names) != 1 or not node.names[0].asname or '.' in node.names[0].name:
                raise SystemExit(f'{path}: use "from <module> import <names>" for Library modules, or a top-level '
                                 '"import <module> as <alias>" to embed the module as a separate module object')
    return deps


def embeds(tree, index):
    """Top-level "import <Library module> as <alias>": the module is embedded whole, as its own module object."""
    return [(n.names[0].name, n.names[0].asname, n) for n in tree.body
            if isinstance(n, ast.Import) and n.names[0].name in index]


EMBED_HELPER = '''def _kpa_embed(name, source):
    """Run an embedded Library module as its own module object (added by the KPA toolbox generator)."""
    import linecache, sys, types
    mod = types.ModuleType("_kpa_" + name)
    mod.__file__ = "<kpa embedded %s>" % name
    linecache.cache[mod.__file__] = (len(source), None, source.splitlines(True), mod.__file__)
    sys.modules.setdefault(mod.__name__, mod)
    exec(compile(source, mod.__file__, "exec"), mod.__dict__)
    return mod'''


def embed_block(name, alias, path):
    text = path.read_text()
    tree = ast.parse(text)
    if local_deps(tree, module_index(), path) or embeds(tree, module_index()):
        raise SystemExit(f'{path}: an embedded module must not import other Library modules')
    if "\'\'\'" in text or text.endswith('\\'):
        raise SystemExit(f'{path}: cannot be embedded in a raw triple-quoted string')
    rel = path.relative_to(ROOT).as_posix()
    head = (f'# ---- embedded: {rel}, unchanged, run as its own module and bound to the name {alias}\n'
            f'# (kept apart so that its names do not mix with the names of this file)')
    return head + f"\n_KPA_SRC_{name} = r'''{text}'''\n{alias} = _kpa_embed({name!r}, _KPA_SRC_{name})"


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
    """Every name a module binds at module scope, at any statement depth (if/for/while/try/with/match bodies,
    for and with targets, except names, walrus), not inside functions, classes or comprehensions. Top-level imports
    are handled apart (review QA-24-06). Fix round 3 (#43 finding 7): the expressions a def or class statement runs
    at import time (defaults, annotations, decorators, bases) are scanned for walrus targets, and an import nested in
    a module-scope block (if, try, with, ...) binds its name like an assignment."""
    names = set()

    def targets(t):
        names.update(x.id for x in ast.walk(t) if isinstance(x, ast.Name) and isinstance(x.ctx, (ast.Store, ast.Del)))

    def expr(e):
        for x in ast.walk(e):
            if isinstance(x, ast.NamedExpr):
                targets(x.target)

    def stmts(body, top=False):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(n.name)
                run = list(n.decorator_list)
                if isinstance(n, ast.ClassDef):
                    run += n.bases + [k.value for k in n.keywords]
                else:
                    a = n.args
                    run += a.defaults + [d for d in a.kw_defaults if d is not None] + ([n.returns] if n.returns else [])
                    run += [x.annotation for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if x is not None and x.annotation]
                for d in run:
                    expr(d)
                continue
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                if not top:
                    names.update(a.asname or a.name.split('.')[0] for a in n.names if a.name != '*')
                continue
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    targets(t)
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)):
                targets(n.target)
            elif isinstance(n, (ast.For, ast.AsyncFor)):
                targets(n.target)
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for it in n.items:
                    if it.optional_vars is not None:
                        targets(it.optional_vars)
            elif isinstance(n, ast.Try) or (hasattr(ast, 'TryStar') and isinstance(n, ast.TryStar)):
                for h in n.handlers:
                    if h.name:
                        names.add(h.name)
                    stmts(h.body)
            elif isinstance(n, ast.Match):
                for c in n.cases:
                    for x in ast.walk(c.pattern):
                        for attr in ('name', 'rest'):
                            v = getattr(x, attr, None)
                            if isinstance(v, str):
                                names.add(v)
                    stmts(c.body)
            for field in ('test', 'iter', 'value', 'subject'):
                v = getattr(n, field, None)
                if isinstance(v, ast.AST):
                    expr(v)
            for field in ('body', 'orelse', 'finalbody'):
                stmts(getattr(n, field, []) or [])

    stmts(tree.body, top=True)
    return names - {'__all__'}


def bundle(tool, index):
    mods = order(Path(tool['module']).stem, index)
    owners, imports, bodies, sources, third, bound_by, embedded = {}, [], [], [], set(), {}, []
    for name in mods:
        path = index[name]; text = path.read_text(); tree = ast.parse(text); lines = text.splitlines()
        # names bound by this module: its own definitions and the aliases of its imports from other Library modules
        own = defined(tree) | {a.asname for n in tree.body if isinstance(n, ast.ImportFrom) and n.level == 0 and n.module
                               and n.module.split('.')[0] in index for a in n.names if a.asname and a.asname != a.name}
        for sym in own:
            if sym in owners:
                raise SystemExit(f'Name clash {sym!r} in {owners[sym]} and {name}; rename before bundling')
            owners[sym] = name
        drop, repl = set(), {}
        for mname, alias, n in embeds(tree, index):
            drop |= set(range(n.lineno, n.end_lineno + 1))
            for sym in (alias, f'_KPA_SRC_{mname}', '_kpa_embed'):
                if sym in owners and sym != '_kpa_embed':
                    raise SystemExit(f'Name clash {sym!r} in {owners[sym]} and {name}')
                owners[sym] = name
            epath = index[mname]; etree = ast.parse(epath.read_text())
            for node in ast.walk(etree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    top = node in etree.body
                    for m in ([node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]):
                        if m and m.split('.')[0] not in sys.stdlib_module_names and m != '__future__':
                            third.add(m.split('.')[0] + ('' if top else ' (optional, imported inside a function)'))
            embedded.append(embed_block(mname, alias, epath))
            sources.append(f'{epath.relative_to(ROOT).as_posix()} @ git blob {blob(epath.read_bytes())} (embedded)')
        for n in tree.body:
            span = set(range(n.lineno, n.end_lineno + 1))
            if n.lineno in drop:
                continue
            if isinstance(n, ast.Expr) and isinstance(getattr(n, 'value', None), ast.Constant) and isinstance(n.value.value, str) and n is tree.body[0]:
                drop |= span
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module.split('.')[0] in index:
                # the import of another Library module becomes its aliases, at the same place (used at import time)
                drop |= span
                al = [f'{a.asname} = {a.name}' for a in n.names if a.asname and a.asname != a.name]
                if al:
                    repl[n.lineno] = '\n'.join(al)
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
        body = '\n'.join(repl.get(i, l) for i, l in enumerate(lines, 1) if i not in drop or i in repl).strip('\n')
        rel = path.relative_to(ROOT).as_posix()
        doc = ast.get_docstring(tree)
        intro = f'# ---- from {rel}' + (''.join(f'\n# {l}' if l else '\n#' for l in doc.splitlines()) if doc else '')
        bodies.append(intro + '\n\n' + body)
        sources.append(f'{rel} @ git blob {blob(path.read_bytes())}')
    third = sorted(third, key=lambda s: ('(' in s, s))
    ex = tool['example'].rstrip('\n')
    header = '\n'.join([
        f'r"""{tool["id"]} ({tool["status"]}) - {tool["need"]}', '', *experimental(tool),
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
    parts = ([EMBED_HELPER] + embedded if embedded else []) + bodies
    return header + '\n' + '\n'.join(std) + ('\n\n' + '\n'.join(ext) if ext else '') + '\n\n\n' + '\n\n\n'.join(parts) + '\n'


def experimental(tool):
    """The warning an experimental tool carries at the top of its copy (QA-25-04)."""
    if tool['status'] != 'experimental':
        return []
    return ['EXPERIMENTAL: ' + tool.get('experimental_note', 'not independently reviewed; check the output before relying on it.'), '']


def license_texts(tool):
    out = []
    for path in tool.get('license_files', []):
        text = (ROOT/path).read_text().rstrip()
        out += ['', f'---- Upstream license ({path}) ----', *text.splitlines()]
    return out


_JS_PUNCT_BEFORE_REGEX = set("(,=:[!&|?{};+-*%<>~^") | {"", "return", "typeof", "case", "do", "else", "in", "of",
                                                        "new", "delete", "void", "throw", "instanceof", "yield", "await"}


def _js_tokens(text):
    """(token, line) for JavaScript source without comments; strings and template text become the token 'S'
    (a template's ${...} parts are scanned as code), regular expression literals 'R'. Enough to find module
    loads reliably (fix round 3, R44-16), not a full parser."""
    out, i, line, n = [], 0, 1, len(text)
    tmpl = []                                      # brace depth at each open template ${
    depth = 0

    def prev():
        return out[-1][0] if out else ""

    while i < n:
        c = text[i]
        if c == "\n":
            line += 1; i += 1; continue
        if c in " \t\r\f\v\ufeff\u00a0\u2028\u2029":
            i += 1; continue
        if text.startswith("//", i):
            j = text.find("\n", i); i = n if j < 0 else j; continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2); j = n if j < 0 else j + 2
            line += text.count("\n", i, j); i = j; continue
        if c in "'\"":
            j, start = i + 1, line
            while j < n and text[j] != c:
                if text[j] == "\\":
                    j += 1
                elif text[j] == "\n":
                    break
                j += 1
            out.append(("S", start)); i = j + 1; continue
        if c == "`" or (c == "}" and tmpl and tmpl[-1] == depth):
            if c == "}":
                tmpl.pop()
            j, start = i + 1, line
            while j < n and text[j] != "`":
                if text[j] == "\\":
                    j += 1
                elif text[j] == "\n":
                    line += 1
                elif text.startswith("${", j):
                    tmpl.append(depth); j += 2; break
                j += 1
            else:
                j += 1
                out.append(("S", start)); i = j; continue
            out.append(("S", start)); i = j; continue
        if c == "/" and (prev() in _JS_PUNCT_BEFORE_REGEX):
            j, cls = i + 1, False
            while j < n and text[j] != "\n" and (cls or text[j] != "/"):
                if text[j] == "\\":
                    j += 1
                elif text[j] == "[":
                    cls = True
                elif text[j] == "]":
                    cls = False
                j += 1
            j += 1
            while j < n and (text[j].isalnum() or text[j] in "_$"):
                j += 1
            out.append(("R", line)); i = j; continue
        if c.isalpha() or c in "_$\\" or ord(c) > 127:
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_$\\" or ord(text[j]) > 127):
                j += 1
            out.append((text[i:j], line)); i = j; continue
        if c.isdigit():
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "._"):
                j += 1
            out.append(("0", line)); i = j; continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        out.append((c, line)); i += 1
    return out


def js_imports(text):
    """Lines that load another module: a static import (import x from 'a', import 'a', import {a} from 'b'), a
    re-export (export ... from 'a', on one line or several) or a dynamic import(...), found on the token stream so
    that comments and strings do not count and a statement split over lines or sharing a line does (fix round 3,
    R44-16). import.meta is not a load."""
    t = _js_tokens(text)
    hits = set()
    for k, (tok, ln) in enumerate(t):
        before = t[k - 1][0] if k else ""
        if before == ".":
            continue                                   # obj.import(...) is a method, not a module load
        nxt = t[k + 1][0] if k + 1 < len(t) else ""
        if tok == "import" and nxt not in (".", ":"):
            hits.add(ln)
        elif tok == "export":
            j = k + 1
            while j < len(t) and t[j][0] not in (";",) and t[j][0] not in ("function", "class", "const", "let", "var", "default", "async"):
                if t[j][0] == "from" and j + 1 < len(t) and t[j + 1][0] == "S":
                    hits.add(ln)
                    break
                if t[j][0] == "}" and not (j + 1 < len(t) and t[j + 1][0] == "from"):
                    break
                j += 1
    return sorted(hits)


def bundle_js(tool):
    path = ROOT/tool['module']; text = path.read_text()
    if js_imports(text):
        raise SystemExit(f'{path}: JavaScript tools must be standalone (no imports) to be copied as one file')
    ex = tool['example'].rstrip('\n')
    head = [f'{tool["id"]} ({tool["status"]}) - {tool["need"]}', '', *experimental(tool),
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

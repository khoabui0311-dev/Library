"""Resolve component IDs and explicit recipes from a pinned Library checkout.
No network, installation, test execution or production approval.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load(root, path):
    return json.loads(safe(root, path).read_text(encoding='utf-8'))


def safe(root, path):
    p = PurePosixPath(path)
    if p.is_absolute() or '..' in p.parts or '\\' in path or not p.parts:
        raise ValueError('Unsafe relative path')
    target = root.joinpath(*p.parts)
    if target.resolve() != target.absolute() or not target.is_file():
        raise ValueError(f'Missing or linked file: {path}')
    return target


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True, stderr=subprocess.PIPE).strip()


def resolve(key, *, root=ROOT, recipe=False, verify=False):
    root = Path(root).resolve()
    manifest = load(root, 'MANIFEST.json')
    components = {}
    for c in manifest['components']:
        if c['id'] in components:
            raise ValueError('Duplicate component ID')
        components[c['id']] = c
    files = {'MANIFEST.json'}
    spec = None
    if recipe:
        path = 'recipes/INDEX.json'
        recipes = load(root, path)
        if recipes['schema'] != 'kpa-recipes-1':
            raise ValueError('Unsupported recipe schema')
        spec = recipes['recipes'][key]
        ids = spec['components']
        files.update([path, *spec['assets']])
    else:
        ids = [key]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Empty or duplicate component selection')
    entries = []
    for cid in ids:
        c = components[cid]
        if c['state'] not in ('EXTRACTED', 'TESTED', 'VALIDATED', 'READY'):
            raise ValueError(f'Component not eligible for retrieval: {cid}')
        tests = [v.strip() for v in c['test'].split(';') if v.strip()]
        files.update([c['path'], c['source'], *tests])
        entries.append(dict(id=cid, state=c['state'], path=c['path'], source=c['source'], tests=tests, evidence=c.get('evidence')))
    pinned = git(root, 'rev-parse', 'HEAD') if verify else None
    inventory = []
    for path in sorted(files):
        local = safe(root, path)
        data = local.read_bytes()
        sha = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if verify and git(root, 'rev-parse', f'{pinned}:{path}') != sha:
            raise ValueError(f'Working file differs from pinned commit: {path}')
        inventory.append(dict(path=path, git_blob_sha=sha))
    return dict(id=key, recipe=spec, components=entries, files=inventory,
                checkout_commit=pinned, verification='pinned checkout blobs' if verify else 'local hashes only',
                production_ready=False, dependency_scope='explicit recipe only; review imports' if recipe else 'component only; dependencies not resolved',
                instruction='Historical evidence is not a new test run. Review licenses, run method-specific tests and obtain approval before downstream use.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--id')
    choice.add_argument('--recipe')
    p.add_argument('--verify', action='store_true')
    args = p.parse_args()
    try:
        print(json.dumps(resolve(args.recipe or args.id, recipe=args.recipe is not None, verify=args.verify), indent=2, ensure_ascii=False))
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        p.exit(2, f'ERROR: {exc}\n')


if __name__ == '__main__':
    main()

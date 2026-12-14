"""Resolve an agent task into source, reference dependency closure and test commands.
No network, no evaluation, no production approval. Run from a pinned Library checkout.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'sources/thuan-electrochemistry/modules'


def load(root, relative):
    return json.loads((root / relative).read_text(encoding='utf-8'))


def safe(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f'Invalid or unavailable library file: {relative}')
    return path


def blob_sha(path):
    data = path.read_bytes()
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def resolve(tool_id, root=ROOT, verify=False):
    manifest = load(root, 'MANIFEST.json')
    idx = load(root, PREFIX + '/INDEX.json')
    groups = manifest['source_groups'] + manifest.get('external_sources', [])
    group = next((g for g in groups if g['id'].lower() == tool_id.lower()), None)
    if group is None:
        raise ValueError(f'Unknown tool ID: {tool_id}')
    modules = {m['module']: m for m in idx['modules']}
    chosen = []
    seen = set()

    def visit(name):
        if name in seen:
            return
        seen.add(name)
        mod = modules[name]
        for dep in mod['dependencies']:
            visit(dep)
        path = safe(root, mod['path'])
        if verify and blob_sha(path) != mod['git_blob_sha']:
            raise ValueError(f'Reference module integrity failure: {name}')
        chosen.append(mod)

    for name in idx['mapping'].get(group['id'], []):
        visit(name)
    components = [c for c in manifest.get('components', []) if group['id'] in c.get('source_groups', [])]
    source = group['source']
    if source.get('local_path'):
        path = safe(root, source['local_path'])
        if verify and source.get('git_blob_sha') and blob_sha(path) != source['git_blob_sha']:
            raise ValueError('Original source integrity failure')
    return {'id': group['id'], 'category': group['category'], 'status': group['status'],
            'work_packages': group.get('work_packages', []), 'source': source,
            'reference_modules': chosen, 'candidate_components': components,
            'requirements': group['requirements'], 'tests_required': group['tests_required'],
            'reference_test_command': 'node --test tests/thuan_modules.test.mjs' if chosen else None,
            'verification': 'recorded Git blob hashes checked where available' if verify else 'not requested',
            'production_ready': False,
            'instruction': 'Use for research/reference only. Check reuse rights and dependencies; independently validate the exact method before integration.'}


def bundle(plan, directory, root=ROOT):
    """Export only the selected Thuan reference module closure, not a production package."""
    if not plan['reference_modules']:
        raise ValueError('No extracted ESM module for this ID; use the source and candidate paths in its plan.')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    for mod in plan['reference_modules']:
        path = safe(root, mod['path'])
        if blob_sha(path) != mod['git_blob_sha']:
            raise ValueError(f'Integrity failure: {mod["module"]}')
        shutil.copyfile(path, directory / path.name)
    (directory / 'TOOL.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (directory / 'README.md').write_text('# Research reference bundle\n\nThuan PHAM; authorized reference publication. Not a general software license or a production approval. See TOOL.json for source, dependencies, known requirements and tests. Original algorithms unchanged. Import a named module from its .mjs file.\n', encoding='utf-8')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    select = p.add_mutually_exclusive_group(required=True)
    select.add_argument('--id')
    select.add_argument('--wp')
    p.add_argument('--verify', action='store_true')
    p.add_argument('--bundle', metavar='NEW_DIRECTORY')
    a = p.parse_args()
    try:
        if a.wp:
            if a.bundle or a.verify:
                p.error('--bundle and --verify require --id')
            manifest = load(ROOT, 'MANIFEST.json')
            groups = manifest['source_groups'] + manifest.get('external_sources', [])
            result = [{'id': g['id'], 'status': g['status'], 'category': g['category'], 'symbols': g['source']['symbols']} for g in groups if a.wp.upper() in g.get('work_packages', [])]
        else:
            result = resolve(a.id, verify=a.verify or bool(a.bundle))
            if a.bundle:
                bundle(result, a.bundle)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        p.exit(2, f'ERROR: {exc}\n')


if __name__ == '__main__':
    main()

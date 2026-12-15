import json
from pathlib import Path
import subprocess
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from get_component import resolve


@pytest.fixture
def root(tmp_path):
    def put(path, content):
        p=tmp_path/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
    c=dict(id='A',state='TESTED',path='a.py',source='source.json',test='tests/a.py; tests/b.py')
    put('MANIFEST.json',json.dumps({'components':[c,{**c,'id':'B','state':'HOLD'}]}))
    for path in ('a.py','source.json','tests/a.py','tests/b.py','extra.mjs'):put(path,'fixture\n')
    put('recipes/INDEX.json',json.dumps(dict(schema='kpa-recipes-1',recipes={'demo':dict(components=['A'],assets=['extra.mjs'],command='test only')})))
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    subprocess.run(['git','-C',str(tmp_path),'add','.'],check=True)
    subprocess.run(['git','-C',str(tmp_path),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture'],check=True)
    return tmp_path


def test_component(root):
    p=resolve('A',root=root,verify=True)
    assert p['checkout_commit'] and len(p['files'])==5 and not p['production_ready']
    assert p['components'][0]['tests']==['tests/a.py','tests/b.py']
    assert 'dependencies not resolved' in p['dependency_scope']


def test_recipe(root):
    p=resolve('demo',root=root,recipe=True,verify=True)
    assert {x['path'] for x in p['files']} >= {'extra.mjs','recipes/INDEX.json','a.py'}
    assert not p['production_ready']


@pytest.mark.parametrize('key',['B','missing'])
def test_invalid_component(root,key):
    with pytest.raises((ValueError,KeyError)):resolve(key,root=root)


def test_dirty_file(root):
    (root/'a.py').write_text('changed')
    with pytest.raises(ValueError,match='differs'):resolve('A',root=root,verify=True)
    assert resolve('A',root=root)['checkout_commit'] is None


def test_missing_file(root):
    (root/'tests/a.py').unlink()
    with pytest.raises(ValueError,match='Missing'):resolve('A',root=root)


def test_symlink(root):
    p=root/'a.py';p.unlink();p.symlink_to(root/'extra.mjs')
    with pytest.raises(ValueError,match='linked'):resolve('A',root=root)


def test_traversal(root):
    p=root/'recipes/INDEX.json';spec=json.loads(p.read_text());spec['recipes']['demo']['assets']=['../escape'];p.write_text(json.dumps(spec))
    with pytest.raises(ValueError,match='Unsafe'):resolve('demo',root=root,recipe=True)


def test_duplicate_id(root):
    p=root/'MANIFEST.json';m=json.loads(p.read_text());m['components'].append(m['components'][0]);p.write_text(json.dumps(m))
    with pytest.raises(ValueError,match='Duplicate'):resolve('A',root=root)

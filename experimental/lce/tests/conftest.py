import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


@pytest.fixture(scope='session')
def ref():
    return json.loads((ROOT/'reference'/'expected.json').read_text(encoding='utf-8'))

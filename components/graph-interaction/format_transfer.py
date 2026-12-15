"""Narrow presentation-only format transfer for existing KPA line graphs."""
from copy import deepcopy
from math import isfinite
import re

VERSION = 'kpa-line-style-1'
FIELDS = ('color', 'linewidth', 'linestyle')


def _styles(style):
    if not isinstance(style, dict) or set(style) - set(FIELDS):
        raise ValueError('Unsupported style field')
    for key, v in style.items():
        if key == 'color' and (not isinstance(v, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', v)):
            raise ValueError('Invalid color')
        if key == 'linewidth' and (type(v) not in (int, float) or not isfinite(v) or not .1 <= v <= 10):
            raise ValueError('Invalid linewidth')
        if key == 'linestyle' and v not in ('-', '--', '-.', ':'):
            raise ValueError('Invalid linestyle')
    return deepcopy(style)


def current_styles(doc):
    out = {}
    for s in doc['series']:
        sid = s['id']
        if not isinstance(sid, str) or not sid or sid in out:
            raise ValueError('Invalid series identity')
        out[sid] = _styles({k: s[k] for k in FIELDS if k in s})
    return out


def capture(doc):
    """JSON-compatible style-only template; no graph/data/analysis metadata."""
    return {'version': VERSION, 'series': current_styles(doc)}


def plan(doc, template, mapping):
    """Mapping is explicit target ID -> template source ID; no label matching."""
    if not isinstance(template, dict) or set(template) != {'version', 'series'} or template['version'] != VERSION:
        raise ValueError('Unsupported template')
    sources = template['series']
    if not isinstance(sources, dict) or not sources or any(not isinstance(k, str) or not k for k in sources):
        raise ValueError('Invalid template series')
    clean = {k: _styles(v) for k, v in sources.items()}
    target = current_styles(doc)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError('Explicit mapping required')
    for dest, src in mapping.items():
        if dest not in target or not isinstance(src, str) or src not in clean:
            raise ValueError('Unknown style mapping identity')
        target[dest].update(clean[src])
    return target


def replace_styles(doc, styles):
    """Replace only the whitelist, including removing previously absent keys.

    Structural copy; caller owns source document and must treat shared data as
    immutable. No revision increment here: transaction engine owns revision.
    """
    if not isinstance(styles, dict) or set(styles) != set(current_styles(doc)):
        raise ValueError('Style snapshot identity mismatch')
    clean = {k: _styles(v) for k, v in styles.items()}
    return {**doc, 'series': [{**{k: v for k, v in s.items() if k not in FIELDS},
                              **clean[s['id']]} for s in doc['series']]}

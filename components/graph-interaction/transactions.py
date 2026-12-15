"""Experimental presentation-only command history for one graph document."""
from copy import deepcopy
from math import isfinite
import re
from format_transfer import current_styles, plan, replace_styles

MISSING = object()


def _finite(x):
    return type(x) in (int, float) and isfinite(x)


def _text(x):
    if not isinstance(x, str) or not x.strip() or len(x) > 160:
        raise ValueError('Invalid label')
    return x


class History:
    """Owns an isolated document; stores only changed presentation values in history.

    Call apply/undo/redo with an optional renderer/validator. If it raises, state
    and history are untouched. Single-threaded; caller serializes access.
    """
    def __init__(self, doc, capacity=60):
        if type(capacity) is not int or capacity < 1:
            raise ValueError('Invalid capacity')
        self._doc = deepcopy(doc)
        self._undo, self._redo = [], []
        self.capacity = capacity
        if type(doc['revision']) is not int or doc['revision'] < 0 or not isinstance(doc['id'], str) or not doc['id']:
            raise ValueError('Invalid document identity')
        ids = [s['id'] for s in doc['series']]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate series identity')

    def document(self):
        return deepcopy(self._doc)

    def _guard(self, cmd):
        if cmd.get('graph_id') != self._doc['id'] or type(cmd.get('base_revision')) is not int or cmd['base_revision'] != self._doc['revision']:
            raise ValueError('Stale or wrong graph revision')

    def _path_value(self, cmd):
        kind, key = cmd['kind'], cmd['object_id']
        v = cmd.get('value')
        if kind == 'style-template' and key == 'graph':
            if not isinstance(v, dict) or set(v) != {'template', 'mapping'}:
                raise ValueError('Invalid style transfer command')
            return ('style-batch',), plan(self._doc, v['template'], v['mapping'])
        if kind == 'legend' and key == 'legend' and cmd.get('panel_id') == 'panel-1':
            a = cmd['anchor']
            if set(a) != {'x','y'} or not all(_finite(a[k]) and -1 <= a[k] <= 2 for k in ('x','y')):
                raise ValueError('Invalid legend anchor')
            return ('legend_anchor',), [a['x'],a['y']]
        if kind == 'title' and key == 'title':
            return ('title',), _text(v)
        if kind == 'axis-label' and key in self._doc['axes']:
            return ('axes',key,'label'), _text(v)
        if kind in ('axis-domain', 'axis-domains'):
            axes = self._doc['axes']
            def validated(axis, spec):
                if axis not in axes or not isinstance(spec,dict) or set(spec) != {'limits','scale'}:
                    raise ValueError('Invalid axis domain')
                lim, scale = spec['limits'], spec['scale']
                if not isinstance(lim,list) or len(lim)!=2 or not all(_finite(x) for x in lim) or lim[0]==lim[1] or scale not in ('linear','log') or (scale=='log' and min(lim)<=0):
                    raise ValueError('Invalid axis domain')
                return {**axes[axis], 'limits':list(lim),'scale':scale}
            if kind == 'axis-domain':
                return ('axes',key), validated(key,v)
            if key != 'panel-1' or not isinstance(v,dict) or not v:
                raise ValueError('Invalid panel domain transaction')
            return ('axes',), {**axes, **{axis:validated(axis,spec) for axis,spec in v.items()}}
        if kind in ('series-label','series-color','series-linewidth','series-linestyle'):
            i = next((i for i,s in enumerate(self._doc['series']) if s['id']==key),None)
            if i is None:
                raise ValueError('Unknown series identity')
            field=kind[7:]
            if field=='label': v=_text(v)
            elif field=='color' and (not isinstance(v,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',v)):
                raise ValueError('Invalid color')
            elif field=='linewidth' and (not _finite(v) or not 0.1<=v<=10):
                raise ValueError('Invalid linewidth')
            elif field=='linestyle' and v not in ('-','--','-.',':'):
                raise ValueError('Invalid linestyle')
            return ('series',i,field), v
        raise ValueError('Unsupported presentation command')

    def _read(self,path):
        if path == ('style-batch',):
            return current_styles(self._doc)
        obj=self._doc
        for k in path[:-1]: obj=obj[k]
        v=obj.get(path[-1],MISSING)
        return MISSING if v is MISSING else deepcopy(v)

    def _candidate(self,path,value):
        if path == ('style-batch',):
            d = replace_styles(self._doc, value)
            d['revision'] += 1
            return d
        # Structural copies along one path, not a deep copy of measurement arrays.
        def replace(obj,rest):
            out=obj.copy(); k=rest[0]
            if len(rest)>1: out[k]=replace(obj[k],rest[1:])
            elif value is MISSING: del out[k]
            else: out[k]=deepcopy(value)
            return out
        d=replace(self._doc,path); d['revision']+=1
        return d

    def _commit(self,path,value,render):
        candidate=self._candidate(path,value)
        # A caller-supplied renderer receives a defensive copy, never owned data.
        result=render(deepcopy(candidate)) if render is not None else None
        self._doc=candidate
        return result

    def apply(self,cmd,render=None):
        self._guard(cmd)
        path,value=self._path_value(cmd); before=self._read(path)
        if before is not MISSING and before==value:
            return None
        result=self._commit(path,value,render)
        self._undo.append((path,before,deepcopy(value)))
        self._undo=self._undo[-self.capacity:]; self._redo.clear()
        return result

    def undo(self,cmd,render=None):
        self._guard(cmd)
        if not self._undo: return None
        path,before,after=self._undo[-1]
        result=self._commit(path,before,render)
        self._redo.append(self._undo.pop())
        return result

    def redo(self,cmd,render=None):
        self._guard(cmd)
        if not self._redo: return None
        path,before,after=self._redo[-1]
        result=self._commit(path,after,render)
        self._undo.append(self._redo.pop())
        return result

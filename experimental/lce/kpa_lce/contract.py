"""Data contract: tracks in acquisition order, explicit units and origin, gauge length and cross-section."""
import math
from dataclasses import dataclass, field

import numpy as np

from .quantities import (CANONICAL, LCEError, choice, is_number, keys, number, unavailable, result, unit_rule,
                         weakest)

SCHEMA = 'kpa-lce-track-1'
CHANNELS = {'time': 'time', 'temperature': 'temperature', 'length': 'length', 'displacement': 'length',
            'strain': 'strain', 'force': 'force', 'stress': 'stress', 'voltage': 'voltage', 'current': 'current',
            'cycle_marker': 'marker'}
# Where a column came from. 'instrument_derived': the instrument software computed it (e.g. strain, stress).
ORIGINS = {'measured': 'measured', 'instrument_derived': 'derived', 'extrapolated': 'extrapolated'}
MEASUREMENT_KINDS = ('free_actuation', 'constant_load', 'blocked', 'load_displacement', 'electrothermal')
OWNER_FLAGS = ('geometry_jamming', 'specimen_failed', 'slip')
CONFIGURATIONS = ('initial', 'programmed', 'cold', 'hot')


@dataclass(frozen=True)
class Signal:
    """A channel of another file on its own rows. Only the clock offset has been applied to the times."""
    source: str
    row_ids: tuple
    time: np.ndarray
    values: np.ndarray
    origin: str                     # weakest origin of the time and the channel
    max_gap_s: float


@dataclass(frozen=True)
class Track:
    dataset_id: str
    row_ids: tuple
    data: dict                      # channel -> float array in canonical units; NaN marks a missing or masked cell
    origin: dict                    # channel -> measured | derived | extrapolated
    excluded: dict = field(default_factory=dict)   # row id -> reason
    missing: dict = field(default_factory=dict)    # channel -> number of empty source cells
    warnings: tuple = ()
    index: dict = field(default_factory=dict)
    native: dict = field(default_factory=dict)     # voltage or current from another file -> Signal, never resampled

    def __len__(self):
        return len(self.row_ids)

    def need(self, *names):
        absent = [n for n in names if n not in self.data]
        if absent:
            raise LCEError(f'{self.dataset_id}: column(s) not provided: {", ".join(absent)}')
        return [self.data[n] for n in names]

    def row(self, row_id, name='row'):
        if row_id not in self.index:
            raise LCEError(f'{name}: row {row_id!r} does not exist in {self.dataset_id}')
        return self.index[row_id]

    def state(self, *names, base='derived'):
        return weakest(base, *(self.origin[n] for n in names if n in self.origin))


def build_track(dataset_id, row_ids, columns, excluded_rows=None):
    """columns: {channel: {'values': [number | None], 'unit': str, 'origin': str}}.

    Values stay in acquisition order. None is a missing cell. Text, Booleans, NaN and infinity are refused.
    excluded_rows: {row_id: reason}. Masked rows keep their ID and act as gaps; nothing bridges them.
    """
    ids = tuple(row_ids)
    if not ids or len(set(ids)) != len(ids) or not all(isinstance(r, str) and r for r in ids):
        raise LCEError('Row IDs must be unique nonempty text')
    index = {r: i for i, r in enumerate(ids)}
    excluded = dict(excluded_rows or {})
    for r, why in excluded.items():
        if r not in index:
            raise LCEError(f'Excluded row {r!r} does not exist')
        if not isinstance(why, str) or not why.strip():
            raise LCEError(f'Excluded row {r}: a reason is required')
    if not columns:
        raise LCEError('Map at least one column')
    data, origin, missing, warnings = {}, {}, {}, []
    for name, spec in columns.items():
        if name not in CHANNELS:
            raise LCEError(f'Unknown channel {name!r}; use one of {", ".join(CHANNELS)}')
        keys(spec, f'column {name}', ('values', 'unit', 'origin'))
        choice(spec['origin'], f'column {name} origin', tuple(ORIGINS))
        scale, offset = unit_rule(CHANNELS[name], spec['unit'])
        values = list(spec['values'])
        if len(values) != len(ids):
            raise LCEError(f'column {name}: {len(values)} values for {len(ids)} rows')
        for r, v in zip(ids, values):
            if v is not None and not is_number(v):
                raise LCEError(f'column {name}, {r}: not a finite number (empty cells must stay empty)')
        a = np.array([np.nan if v is None else float(v) for v in values], dtype=float)
        missing[name] = int(np.isnan(a).sum())
        a = a * scale + offset
        if np.isinf(a).any():
            raise LCEError(f'column {name}: value outside the numeric range after unit conversion')
        for r in excluded:
            a[index[r]] = np.nan
        if name == 'temperature' and np.any(a <= -273.15):
            raise LCEError(f'temperature at or below absolute zero at {ids[int(np.argmax(a <= -273.15))]}: check the unit')
        if name == 'length' and np.any(a <= 0):
            raise LCEError(f'length must be an absolute, positive gauge length (first at {ids[int(np.argmax(a <= 0))]}); '
                           'map a relative signal as displacement or strain')
        if missing[name]:
            warnings.append(f'{name}: {missing[name]} empty cell(s) kept as gaps')
        data[name], origin[name] = a, ORIGINS[spec['origin']]
        a.setflags(write=False)
    if excluded:
        warnings.append(f'{len(excluded)} row(s) masked by the owner; kept as gaps')
    if 'time' in data:
        t = data['time'][~np.isnan(data['time'])]
        d = np.diff(t)
        if np.any(d < 0):
            warnings.append(f'Time decreases {int((d < 0).sum())} time(s); rows stay in file order')
        if np.any(d == 0):
            warnings.append(f'{int((d == 0).sum())} repeated time value(s)')
    return Track(dataset_id, ids, data, origin, excluded, missing, tuple(warnings), index)


def gauge_length(track, spec):
    """Absolute gauge length in mm from one declared source. Returns (array, evidence state, description).

    {'source': 'length'}
    {'source': 'displacement', 'zero_length_mm': L at zero displacement, 'positive': 'elongation'|'contraction'}
    {'source': 'strain', 'reference_length_mm': L0, 'measure': 'engineering'|'true', 'positive': ...}
    """
    src = choice(spec.get('source') if isinstance(spec, dict) else None, 'length_source.source',
                 ('length', 'displacement', 'strain'))
    if src == 'length':
        keys(spec, 'length_source', ('source',))
        length, text = track.need('length')[0], 'length column'
    elif src == 'displacement':
        keys(spec, 'length_source', ('source', 'zero_length_mm', 'positive'))
        sign = 1 if choice(spec['positive'], 'length_source.positive', ('elongation', 'contraction')) == 'elongation' else -1
        l0 = number(spec['zero_length_mm'], 'length_source.zero_length_mm', positive=True)
        length, text = l0 + sign * track.need('displacement')[0], f'{l0:g} mm {"+" if sign > 0 else "−"} displacement'
    else:
        keys(spec, 'length_source', ('source', 'reference_length_mm', 'measure', 'positive'))
        sign = 1 if choice(spec['positive'], 'length_source.positive', ('elongation', 'contraction')) == 'elongation' else -1
        l0 = number(spec['reference_length_mm'], 'length_source.reference_length_mm', positive=True)
        e = sign * track.need('strain')[0]
        measure = choice(spec['measure'], 'length_source.measure', ('engineering', 'true'))
        length = l0 * (1 + e) if measure == 'engineering' else l0 * np.exp(e)
        text = f'{l0:g} mm with the {measure} strain column'
    if np.any(length <= 0):
        raise LCEError(f'Gauge length is not positive at {track.row_ids[int(np.argmax(length <= 0))]}: check the sign, '
                       'the unit and the reference length')
    return length, track.origin[src], text


def cross_section(geometry):
    """Area in mm² with its configuration, or an 'unavailable' record. Contradictory geometry is refused.

    One of: width_mm + thickness_mm | diameter_mm | area_mm2, always with 'configuration'.
    Optional standard uncertainties u_width_mm, u_thickness_mm, u_diameter_mm, u_area_mm2.
    Optional gauge_length_mm in the same configuration: a check on the reference length of the work density.
    """
    d = 'cross_section_v1'
    if geometry is None:
        return unavailable('mm²', d, 'No specimen geometry was given')
    keys(geometry, 'geometry', (), ('width_mm', 'thickness_mm', 'diameter_mm', 'area_mm2', 'configuration', 'u_width_mm',
                                    'u_thickness_mm', 'u_diameter_mm', 'u_area_mm2', 'gauge_length_mm'))
    shapes = [k for k in ('area_mm2', 'diameter_mm') if geometry.get(k) is not None]
    rect = [k for k in ('width_mm', 'thickness_mm') if geometry.get(k) is not None]
    if len(shapes) + bool(rect) > 1:
        raise LCEError('geometry: give width and thickness, or diameter, or area; not a mixture')
    if not shapes and len(rect) < 2:
        return unavailable('mm²', d, 'Width and thickness are both needed' if rect else 'No cross-section was given')
    conf = choice(geometry.get('configuration'), 'geometry.configuration', CONFIGURATIONS)
    dims = {k: number(geometry[k], f'geometry.{k}', positive=True) for k in (shapes or rect)}
    if shapes == ['area_mm2']:
        area, power = dims['area_mm2'], {'area_mm2': 1}
    elif shapes == ['diameter_mm']:
        area, power = math.pi * dims['diameter_mm'] ** 2 / 4, {'diameter_mm': 2}
    else:
        area, power = dims['width_mm'] * dims['thickness_mm'], {'width_mm': 1, 'thickness_mm': 1}
    terms = {}
    for k, p in power.items():
        u = geometry.get('u_' + k)
        # Relative sensitivity: a 1 % error in the dimension moves the area by p %.
        terms[k] = {'value': dims[k], 'relative_sensitivity': p,
                    'relative_uncertainty': None if u is None else p * number(u, f'geometry.u_{k}', nonnegative=True) / dims[k]}
    known = [t['relative_uncertainty'] for t in terms.values()]
    rel = None if any(k is None for k in known) else math.sqrt(sum(k * k for k in known))
    return result(area, 'mm²', d, 'declared', configuration=conf, dimensions=terms, relative_uncertainty=rel)


SPECIMEN_KEYS = ('specimen_id', 'sample_id', 'material_class', 'synthetic')


def check_specimen(s):
    keys(s, 'specimen', SPECIMEN_KEYS, ('batch_id', 'composition', 'programming', 'notes'))
    for k in ('specimen_id', 'sample_id', 'material_class'):
        if not isinstance(s[k], str) or not s[k].strip():
            raise LCEError(f'specimen.{k} is required')
    if not isinstance(s['synthetic'], bool):
        raise LCEError('specimen.synthetic must be true or false')
    return s


def check_flags(flags):
    flags = list(flags or [])
    for f in flags:
        choice(f, 'owner flag', OWNER_FLAGS)
    return flags

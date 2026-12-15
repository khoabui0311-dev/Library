"""Bind existing GI-RANGE-01 proposals to exact workbook snapshots.
No fit, implicit branch selection or mutation. Presentation history is separate.
"""
from copy import deepcopy
from workbook import validate_binding, digest
from analysis_selection import preview_selection


def propose(book, graph, command):
    b, lineage = validate_binding(book, graph)
    result = preview_selection(graph, command)
    result['dataset_id'] = b['dataset_id']
    result['dataset_revision'] = b['revision']
    result['dataset_sha256'] = b['sha256']
    result['binding'] = deepcopy(lineage[result['series_id']])
    result['masked_row_ids'] = [r for r in result['missing_row_ids'] if r in b['excluded']]
    result['missing_row_ids'] = [r for r in result['missing_row_ids'] if r not in b['excluded']]
    # The existing graph proposal treats masks as missing Y. Preserve its warnings
    # conservatively; the two row lists above explain the distinction.
    result['proposal_sha256'] = digest(result)
    return result


def confirm(book, graph, command, reviewed_proposal):
    """Recompute exact proposal before issuing a frozen selection receipt.
    All warnings require explicit review by caller; this is not approval to fit.
    """
    current = propose(book, graph, command)
    if current != reviewed_proposal or current['proposal_sha256'] != reviewed_proposal.get('proposal_sha256'):
        raise ValueError('Selection changed since review')
    if not current['row_ids']:
        raise ValueError('Empty selection')
    receipt = dict(selection=deepcopy(current), status='reviewed_selection_only', fit_executed=False)
    return dict(receipt, receipt_sha256=digest(receipt))


def _check_packet(graph, packet):
    from figure_document import data_hash
    if (packet.get('graph_id'), packet.get('revision'), packet.get('data_sha256')) != (graph['id'], graph['revision'], data_hash(graph)):
        raise ValueError('Stale render packet')


def resolve_pick(book, graph, packet, pick):
    """Resolve a measured vertex from GI-PICK-01, never a segment projection."""
    from workbook import point_to_row
    _check_packet(graph, packet)
    if pick.get('kind') != 'point' or type(pick.get('index')) is not int:
        raise ValueError('Not a measured vertex')
    row = point_to_row(book, graph, pick.get('seriesId'), pick.get('rowId'))
    if pick['index'] != row['row_index']:
        raise ValueError('Inconsistent picked index')
    s = next((s for s in packet['series'] if s['id'] == row['series_id']), None)
    if s is None or row['row_index'] >= len(s['points']):
        raise ValueError('Missing projected series')
    p = s['points'][row['row_index']]
    if p is None or p.get('rowId') != row['row_id']:
        raise ValueError('Point is not visible in this render')
    return row


def project_row(book, graph, packet, row_id):
    """Workbook to graph: visible measured vertices only, no false coordinates."""
    from workbook import row_to_points
    _check_packet(graph, packet)
    rows = row_to_points(book, graph, row_id)
    result = []
    i = book['row_ids'].index(row_id)
    for r in rows:
        s = next((s for s in packet['series'] if s['id'] == r['series_id']), None)
        if s is None or i >= len(s['points']):
            raise ValueError('Missing projected series')
        p = s['points'][i]
        if p is not None and p.get('rowId') != row_id:
            raise ValueError('Inconsistent projected identity')
        result.append(dict(r, visible=p is not None,
                           screen=None if p is None else {'x': p['x'], 'y': p['y']}))
    return result

"""LIB-C01-R2: visible OLS warnings/assumptions, net signed area wording and candidate provenance."""
import pytest
from test_peak_ui_browser import app, review, choices, result_views
from test_lib_c01_browser import select_range


def run_linear(page,card,form,run_id='linear'):
    form.get_by_label('Run ID',exact=True).fill(run_id)
    ack=form.get_by_label('I reviewed these selection warnings')
    if ack.count():ack.check()
    form.get_by_role('button',name='Run linear fit').click()
    for kind in ('fit','residual'):
        page.locator('article[data-graph="source.'+run_id+'.'+kind+'"]').get_by_text('Workbook · d',exact=False).wait_for()


def test_repeated_x_ols_warning_and_assumptions_visible(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;1\n1;3\n1;3\n2;5\n')
    run_linear(page,card,form)
    r=w.result('linear');assert 'Repeated X: independence of observations not established' in r['warnings']
    card.get_by_text('Warning: Repeated X: independence of observations not established',exact=True).wait_for()
    card.get_by_text('Assumptions and limitations: '+r['assumptions'],exact=True).wait_for()
    assert r['parameters']['slope']==pytest.approx(2)
    assert card.get_by_text('Slope 2 mA/V · intercept 1 mA',exact=False).count()==1
    assert api.calls.count('/fit')==1 and '/peak-area' not in api.calls


def test_constant_y_ols_warning_visible(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;2\n1;2\n2;2\n3;2\n')
    run_linear(page,card,form)
    r=w.result('linear');assert r['statistics']['r_squared'] is None and 'Constant Y: R squared undefined' in r['warnings']
    card.get_by_text('Warning: Constant Y: R squared undefined',exact=True).wait_for()
    assert card.get_by_text('R² undefined',exact=False).count()==1
    assert card.locator('.result-warning').count()==len(r['warnings'])


def test_mixed_sign_area_is_explained_as_net_signed_integral(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;0\n1;2\n2;0\n3;-3\n4;0\n')
    choices(form,'Signed area',baseline='Zero');form.get_by_role('button',name='Run signed area').click();result_views(page)
    a=w.result('measurement')['measurement']['area'];assert a['polarity_adjusted']==pytest.approx(-1)
    assert card.get_by_text('Signed increasing-X area -1 mA·V · signed acquisition area -1 mA·V · polarity-adjusted area -1 mA·V').count()==1
    for text in ('net signed integral over the entire selected interval','opposite-sign contributions cancel','can be negative',
                 'not an isolated-peak or absolute area','no conversion to charge','Negative polarity-adjusted area'):
        assert card.get_by_text(text,exact=False).count()==1,text
    card.get_by_text('No experimental uncertainty estimated.',exact=False).wait_for()


def test_positive_area_has_no_negative_note(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;1\n1;3\n2;5\n3;3\n4;1\n')
    choices(form,'Signed area');form.get_by_role('button',name='Run signed area').click();result_views(page)
    assert card.get_by_text('net signed integral',exact=False).count()==1
    assert card.get_by_text('Negative polarity-adjusted area',exact=False).count()==0


def test_candidate_source_tracks_peak_and_area_runs(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;0\n1;2\n2;0\n3;3\n4;0\n')
    choices(form,'Peak',baseline='Zero');form.get_by_label('Peak row ID (optional)',exact=True).fill('record-5')
    form.get_by_role('button',name='Run peak analysis').click();result_views(page)
    form=select_range(page,api,card);choices(form,'Peak',baseline='Zero')
    form.get_by_text('Candidate rows from an explicit peak run (Peak)',exact=False).wait_for()
    assert form.get_by_text('explicit area run',exact=False).count()==0
    assert form.locator('datalist option').evaluate_all('(n)=>n.map(x=>x.value)')==['record-3','record-5']
    form.get_by_label('Method',exact=True).select_option('Signed area');form.get_by_label('Baseline',exact=True).select_option('Zero')
    form.get_by_label('Polarity',exact=True).select_option('positive');form.get_by_label('Run ID',exact=True).fill('area')
    form.get_by_role('button',name='Run signed area').click()
    for kind in ('baseline','corrected'):
        page.locator('article[data-graph="source.area.'+kind+'"]').get_by_text('Workbook · d',exact=False).wait_for()
    form=select_range(page,api,card);choices(form,'Peak',baseline='Zero')
    form.get_by_text('Candidate rows from an explicit area run (Signed area)',exact=False).wait_for()
    form.get_by_label('Polarity',exact=True).select_option('negative')
    form.get_by_text('An explicit Peak or Signed area run lists candidates.',exact=False).wait_for()
    assert api.calls.count('/peak-area')==2


def test_style_and_zoom_after_r2_rendering_never_execute(app,monkeypatch):
    page,w,api=app;card,form=review(app,b'E;I\n0;0\n1;2\n2;0\n3;-3\n4;0\n')
    choices(form,'Signed area',baseline='Zero');form.get_by_role('button',name='Run signed area').click();result_views(page)
    frozen=w.result('measurement')
    def forbidden(*args,**kwargs):raise AssertionError('Analysis replay')
    monkeypatch.setattr('analysis_workspace.run_linear',forbidden);monkeypatch.setattr('analysis_workspace.run_peak_area',forbidden)
    derived=page.locator('article[data-graph="source.measurement.corrected"]');p=api.packets['source.measurement.corrected']
    h=next(h for h in p['hits'] if h['kind']=='series-label' and h['object_id']=='derived');l,t,r,b=h['box'];im=derived.locator('img');im.scroll_into_view_if_needed();box=im.bounding_box()
    page.mouse.dblclick(box['x']+(l+r)/2*box['width']/p['width'],box['y']+(t+b)/2*box['height']/p['height'])
    editor=derived.locator('form').first;editor.get_by_label('Property').select_option('color');editor.get_by_label('color',exact=True).fill('#008844');editor.get_by_role('button',name='Apply',exact=True).click();derived.locator('.status').filter(has_text='Revision 1').wait_for()
    derived.get_by_label('Tool',exact=True).select_option('zoom');p=api.packets['source.measurement.corrected'];l,t,r,b=p['axes'][0]['box'];im.scroll_into_view_if_needed();box=im.bounding_box()
    def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.6)*box['height']/p['height']
    page.mouse.move(*at(l+(r-l)*.2));page.mouse.down();page.mouse.move(*at(l+(r-l)*.8),steps=8);page.mouse.up();derived.locator('.status').filter(has_text='Revision 2').wait_for()
    assert w.result('measurement')==frozen and api.calls.count('/peak-area')==1 and '/fit' not in api.calls

"""Actual shared app with reviewed peak/area controls and frozen result views."""
import os
import pytest
from playwright.sync_api import sync_playwright
from test_analysis_ui_browser import TrackingAPI, load
from test_analysis_workspace import OPTIONS, BIND
from workspace_app import build


@pytest.fixture
def app(tmp_path):
    w,r=build(tmp_path/'templates.json');api=TrackingAPI(w,r)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1450,'height':1250},device_scale_factor=2)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(12000)
            yield page,w,api
            assert not errors,errors
        finally:browser.close()


def review(app,raw):
    page,w,api=app
    w.import_plot(raw,format='csv',dataset_id='d',graph_id='source',options=OPTIONS,bindings=BIND)
    load(page,api);page.locator('#graphs').select_option('source');page.locator('#open').click()
    card=page.locator('article[data-graph="source"]');card.get_by_text('Workbook · d',exact=False).wait_for()
    card.get_by_label('Tool',exact=True).select_option('analysis')
    p=api.packets['source'];l,t,r,b=p['axes'][0]['box'];image=card.locator('img');image.scroll_into_view_if_needed();box=image.bounding_box()
    def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.65)*box['height']/p['height']
    page.mouse.move(*at(l+1));page.mouse.down();page.mouse.move(*at(r-1),steps=8);page.mouse.up()
    form=card.locator('.review-form');form.wait_for();assert '/peak-area' not in api.calls and '/fit' not in api.calls
    return card,form


def choices(form,method,baseline='Measured endpoints',polarity='positive'):
    form.get_by_label('Method',exact=True).select_option(method)
    form.get_by_label('Baseline',exact=True).select_option(baseline)
    form.get_by_label('Polarity',exact=True).select_option(polarity)
    form.get_by_label('Run ID',exact=True).fill('measurement')


def result_views(page):
    for kind in ('baseline','corrected'):
        page.locator('article[data-graph="source.measurement.'+kind+'"]').get_by_text('Workbook · d',exact=False).wait_for()


def test_peak_explicit_options_and_frozen_views(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;1\n1;3\n2;5\n3;3\n4;1\n')
    form.get_by_label('Method',exact=True).select_option('Peak')
    form.get_by_role('button',name='Run peak analysis').click();assert '/peak-area' not in api.calls
    choices(form,'Peak');assert '/peak-area' not in api.calls
    form.get_by_role('button',name='Run peak analysis').click();result_views(page)
    assert api.calls.count('/peak-area')==1
    assert card.get_by_text('Peak position 2 V · signed height 4 mA · FWHM 2 V').count()==1
    assert card.get_by_text('Signed increasing-X area 8 mA·V',exact=False).count()==1
    r=w.result('measurement');assert r['measurement']['baseline']=={'kind':'anchors','row_ids':['record-2','record-6']}
    corrected=page.locator('article[data-graph="source.measurement.corrected"]')
    assert 'analysis' not in corrected.get_by_label('Tool',exact=True).locator('option').evaluate_all('(o)=>o.map(x=>x.value)')
    corrected.get_by_role('button',name='Undo',exact=True).click();corrected.locator('.status').filter(has_text='Revision 0').wait_for()
    assert w.result('measurement')==r and api.calls.count('/peak-area')==1


def test_signed_area_keeps_acquisition_direction(app):
    page,w,api=app;card,form=review(app,b'E;I\n4;-1\n3;-3\n2;-5\n1;-3\n0;-1\n')
    choices(form,'Signed area',polarity='negative');form.get_by_role('button',name='Run signed area').click();result_views(page)
    assert card.get_by_text('Signed increasing-X area -8 mA·V · signed acquisition area 8 mA·V · polarity-adjusted area 8 mA·V').count()==1
    assert w.result('measurement')['measurement']['peak'] is None


def test_multiple_peaks_require_explicit_row_after_rejection(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;0\n1;2\n2;0\n3;3\n4;0\n')
    choices(form,'Peak',baseline='Zero');form.get_by_role('button',name='Run peak analysis').click()
    card.locator('.status').filter(has_text='Expected one interior peak').wait_for();assert len(w.list())==5
    form.get_by_label('Peak row ID (optional)',exact=True).fill('record-5')
    form.get_by_role('button',name='Run peak analysis').click();result_views(page)
    assert w.result('measurement')['measurement']['peak']['position']==3
    assert card.get_by_text('Multiple peaks: area covers the complete selected interval',exact=False).count()==1
    assert api.calls.count('/peak-area')==2


def test_peak_warning_cannot_be_bypassed_by_acknowledgement(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;1\n1;3\n2;5\n1;3\n0;1\n')
    choices(form,'Signed area',baseline='Zero');form.get_by_label('I reviewed these selection warnings').check()
    form.get_by_role('button',name='Run signed area').click()
    card.locator('.status').filter(has_text='Peak/area requires one complete contiguous run').wait_for()
    assert '/peak-area' not in api.calls and len(w.list())==5
    form.get_by_label('Method',exact=True).select_option('Linear fit')
    assert form.get_by_role('button',name='Run linear fit').count()==1
    assert form.get_by_label('Baseline',exact=True).count()==0


def test_original_linear_fit_still_opens_both_views(app):
    page,w,api=app;card,form=review(app,b'E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n')
    assert form.get_by_label('Method',exact=True).input_value()=='Linear fit'
    form.get_by_label('Run ID',exact=True).fill('linear')
    form.get_by_role('button',name='Run linear fit').click()
    for kind in ('fit','residual'):
        page.locator('article[data-graph="source.linear.'+kind+'"]').get_by_text('Workbook · d',exact=False).wait_for()
    assert w.result('linear')['parameters']['slope']==pytest.approx(2)
    assert api.calls.count('/fit')==1 and '/peak-area' not in api.calls

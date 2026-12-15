"""CORE acceptance: interior anchors, candidate selection and frozen mixed runs."""
from copy import deepcopy
from test_peak_ui_browser import app, review, choices, result_views
from test_analysis_ui_browser import TrackingAPI, load
from test_analysis_workspace import OPTIONS, BIND
from workspace_app import API, build
from project_store import ProjectStore
from playwright.sync_api import sync_playwright
import os

DATA=b'E;I\n0;0\n1;3\n2;0\n3;1\n4;0\n5;4\n6;0\n'


def select_range(page,api,card):
    card.get_by_label('Tool',exact=True).select_option('analysis')
    p=api.packets['source'];l,t,r,b=p['axes'][0]['box'];image=card.locator('img');image.scroll_into_view_if_needed();box=image.bounding_box()
    def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.65)*box['height']/p['height']
    page.mouse.move(*at(l+1));page.mouse.down();page.mouse.move(*at(r-1),steps=8);page.mouse.up()
    form=card.locator('.review-form');form.wait_for();return form


def test_interior_anchors_and_candidate_selection(app):
    page,w,api=app;card,form=review(app,DATA)
    choices(form,'Signed area',baseline='Measured anchors')
    anchors=form.get_by_label('Interior anchor row IDs (comma-separated)',exact=True)
    anchors.fill('record-2');form.get_by_role('button',name='Run signed area').click()
    card.locator('.status').filter(has_text='distinct reviewed interior row IDs').wait_for();assert '/peak-area' not in api.calls
    anchors.fill('record-5,record-5');form.get_by_role('button',name='Run signed area').click();assert '/peak-area' not in api.calls
    anchors.fill('record-5');form.get_by_role('button',name='Run signed area').click();result_views(page)
    result=w.result('measurement');assert result['measurement']['baseline']=={'kind':'anchors','row_ids':['record-2','record-5','record-8']}
    card.get_by_text('Candidate rows:',exact=False).wait_for()
    expected=[row for peak in result['measurement']['peak_candidates'] for row in peak['row_ids']]
    assert expected==['record-3','record-7']
    form=select_range(page,api,card);choices(form,'Peak',baseline='Measured anchors');form.get_by_label('Interior anchor row IDs (comma-separated)',exact=True).fill('record-5')
    form.get_by_text('Candidate rows from an explicit area run',exact=False).wait_for()
    assert form.locator('datalist option').evaluate_all('(nodes)=>nodes.map(n=>n.value)')==expected
    form.get_by_label('Polarity',exact=True).select_option('negative');assert form.locator('datalist option').count()==0
    form.get_by_label('Polarity',exact=True).select_option('positive');assert form.locator('datalist option').count()==2
    form.get_by_label('Peak row ID (optional)',exact=True).fill('record-7');form.get_by_label('Run ID',exact=True).fill('peak')
    assert api.calls.count('/peak-area')==1
    form.get_by_role('button',name='Run peak analysis').click()
    page.locator('article[data-graph="source.peak.corrected"]').get_by_text('Workbook · d',exact=False).wait_for()
    assert w.result('peak')['measurement']['peak']['position']==5 and api.calls.count('/peak-area')==2


def test_mixed_ui_restore_and_style_zoom_never_execute(tmp_path,monkeypatch):
    w,r=build(tmp_path/'templates.json');store=ProjectStore(tmp_path/'project.json');api=TrackingAPI(w,r);API.__init__(api,w,r,store)
    w.import_plot(DATA,format='csv',dataset_id='d',graph_id='source',options=OPTIONS,bindings=BIND)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1450,'height':1250},device_scale_factor=2);page.set_default_timeout(12000)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)));load(page,api)
            def card(id):return page.locator('article[data-graph="'+id+'"]')
            page.locator('#graphs').select_option('source');page.locator('#open').click();source=card('source');source.get_by_text('Workbook · d',exact=False).wait_for()
            form=select_range(page,api,source);form.get_by_label('Run ID',exact=True).fill('linear');form.get_by_role('button',name='Run linear fit').click()
            card('source.linear.residual').get_by_text('Workbook · d',exact=False).wait_for()
            form=select_range(page,api,source);choices(form,'Signed area',baseline='Measured anchors');form.get_by_label('Interior anchor row IDs (comma-separated)',exact=True).fill('record-5');form.get_by_role('button',name='Run signed area').click();result_views(page)
            frozen={id:api.w.result(id) for id in ('linear','measurement')}
            derived=card('source.measurement.corrected');p=api.packets['source.measurement.corrected'];old=deepcopy(p)
            def forbidden(*args,**kwargs):raise AssertionError('Analysis replay')
            monkeypatch.setattr('analysis_workspace.run_linear',forbidden);monkeypatch.setattr('analysis_workspace.run_peak_area',forbidden)
            h=next(h for h in p['hits'] if h['kind']=='series-label' and h['object_id']=='derived');l,t,r,b=h['box'];im=derived.locator('img');im.scroll_into_view_if_needed();box=im.bounding_box()
            page.mouse.dblclick(box['x']+(l+r)/2*box['width']/p['width'],box['y']+(t+b)/2*box['height']/p['height'])
            editor=derived.locator('form').first;editor.get_by_label('Property').select_option('color');editor.get_by_label('color',exact=True).fill('#008844');editor.get_by_role('button',name='Apply',exact=True).click();derived.locator('.status').filter(has_text='Revision 1').wait_for()
            derived.get_by_label('Tool',exact=True).select_option('zoom');p=api.packets['source.measurement.corrected'];l,t,r,b=p['axes'][0]['box'];im.scroll_into_view_if_needed();box=im.bounding_box()
            def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.6)*box['height']/p['height']
            page.mouse.move(*at(l+(r-l)*.2));page.mouse.down();page.mouse.move(*at(l+(r-l)*.8),steps=8);page.mouse.up();derived.locator('.status').filter(has_text='Revision 2').wait_for()
            saved=deepcopy(api.packets['source.measurement.corrected']);assert saved['data_sha256']==old['data_sha256']
            assert {id:api.w.result(id) for id in frozen}==frozen
            page.get_by_role('button',name='Save workspace',exact=True).click();page.locator('#checkpointStatus').filter(has_text='Saved · generation 1').wait_for()
            for id in ('source','source.linear.fit','source.linear.residual','source.measurement.baseline','source.measurement.corrected'):
                c=card(id);c.get_by_role('button',name='Close',exact=True).click();c.wait_for(state='detached')
            page.on('dialog',lambda d:d.accept());page.get_by_role('button',name='Restore checkpoint').click();page.wait_for_function("!document.querySelector('#restoreWorkspace').disabled")
            assert {id:api.w.result(id) for id in frozen}==frozen
            page.locator('#graphs').select_option('source.measurement.corrected');page.locator('#open').click();derived.get_by_text('Workbook · d',exact=False).wait_for()
            restored=api.packets['source.measurement.corrected'];assert restored['png']==saved['png'] and restored['view_id']!=saved['view_id'] and restored['revision']==2
            assert api.calls.count('/fit')==1 and api.calls.count('/peak-area')==1 and not errors,errors
        finally:browser.close()

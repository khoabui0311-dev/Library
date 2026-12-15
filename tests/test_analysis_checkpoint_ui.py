"""Merged browser workflow with the existing scientific project checkpoint.
Browser fetch is adapted to the Python API; separate tests cover HTTP transport.
"""
import os
from playwright.sync_api import sync_playwright
from test_analysis_ui_browser import TrackingAPI, load
from workspace_app import build


def test_import_fit_save_restore_from_same_ui(tmp_path, monkeypatch):
    w, r = build(tmp_path/'templates.json')
    from project_store import ProjectStore
    store = ProjectStore(tmp_path/'project.json')
    # TrackingAPI constructor lacks store argument; initialize existing API directly.
    from workspace_app import API
    api = TrackingAPI(w, r)
    API.__init__(api, w, r, store)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'), args=['--no-sandbox'])
        try:
            page = browser.new_page(viewport={'width':1450,'height':1250},device_scale_factor=2)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(12000)
            load(page,api)
            page.get_by_text('Import data & plot',exact=True).click()
            page.locator('#dataFile').set_input_files({'name':'test.csv','mimeType':'text/csv','buffer':b'E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n'})
            for id,value in [('datasetId','sample'),('XQuantity','Potential'),('XUnit','V'),('YQuantity','Current'),('YUnit','mA')]:page.locator('#'+id).fill(value)
            page.get_by_role('button',name='Import & plot').click()
            def card(id):return page.locator('article[data-graph="'+id+'"]')
            a=card('sample');a.get_by_text('Workbook · sample · 5 rows').wait_for()
            a.get_by_label('Tool',exact=True).select_option('analysis')
            p=api.packets['sample'];l,t,rr,b=p['axes'][0]['box'];im=a.locator('img');im.scroll_into_view_if_needed();box=im.bounding_box()
            def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.65)*box['height']/p['height']
            page.mouse.move(*at(l+1));page.mouse.down();page.mouse.move(*at(rr-1),steps=8);page.mouse.up()
            review=a.locator('.review-form');review.get_by_text('5 measured rows',exact=False).wait_for();review.get_by_label('Run ID').fill('fit1');review.get_by_role('button',name='Run linear fit').click()
            f=card('sample.fit1.fit');q=card('sample.fit1.residual');q.get_by_text('Workbook · sample · 5 rows').wait_for(state='attached')
            saved_result=api.w.result('fit1');assert saved_result['parameters']['slope']==2
            original=api.packets['sample.fit1.fit'];page.get_by_role('button',name='Save workspace',exact=True).click()
            page.locator('#checkpointStatus').filter(has_text='Saved · generation 1').wait_for()
            assert store.read()['project']['runs']['fit1']['result']==saved_result
            assert page.locator('#restoreWorkspace').is_disabled()
            for id in ('sample','sample.fit1.fit','sample.fit1.residual'):
                c=card(id);c.get_by_role('button',name='Close',exact=True).click();c.wait_for(state='detached')
            # Restore cannot invoke the solver. It reconstructs the frozen run.
            def forbidden(*args,**kwargs):raise AssertionError('Solver replay')
            monkeypatch.setattr('analysis_workspace.run_linear',forbidden)
            page.on('dialog',lambda d:d.accept())
            page.get_by_role('button',name='Restore checkpoint').click()
            page.wait_for_function("!document.querySelector('#restoreWorkspace').disabled")
            assert api.w.result('fit1')==saved_result
            page.locator('#graphs').select_option('sample.fit1.fit');page.locator('#open').click()
            f.get_by_text('Workbook · sample · 5 rows').wait_for(state='attached')
            restored=api.packets['sample.fit1.fit'];assert restored['png']==original['png'] and restored['view_id']!=original['view_id']
            f.get_by_label('Tool',exact=True).select_option('pick');f.get_by_label('Series',exact=True).select_option('derived')
            v=restored['series'][1]['points'][2];im=f.locator('img');im.scroll_into_view_if_needed();r=im.bounding_box()
            page.mouse.click(r['x']+v['x']*r['width']/restored['width'],r['y']+v['y']*r['height']/restored['height'])
            f.locator('.status').filter(has_text='fitted_y · source row record-4').wait_for()
            assert f.locator('tr.selected').get_attribute('data-row')=='record-4'
            assert api.calls.count('/fit')==1 and not errors,errors
        finally:browser.close()

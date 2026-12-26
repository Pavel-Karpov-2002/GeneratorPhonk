"""Run against isolated settings and simulated jobs, never the active studio."""
import tempfile,threading,sys
from pathlib import Path
import panel as m
sys.path.insert(0,str(m.BASE/'.test-tools'))
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
    m.Q=Path(td)
    m.planner=m.Planner(m.Q/'local',m.read,m.save,m.jobs,m.validate,m.enqueue,m.CLIENTS)
    class Quiet(m.Handler):
        def log_message(self,*a):pass
        def handle(self):
            try:super().handle()
            except ConnectionError:pass
    server=m.ThreadingHTTPServer(('127.0.0.1',0),Quiet)
    m.URL='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page()
    p.set_default_timeout(5000)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.goto(m.URL+'/control')
    p.wait_for_selector('#savePlan:enabled')
    p.check('#publish')
    p.fill('[name=channel]','TestChannel')
    p.fill('[name=startAt]','2030-07-12T12:34')
    p.wait_for_function("document.getElementById('prefStatus').textContent.includes('сохранены')")
    p.reload()
    p.wait_for_selector('#savePlan:enabled')
    p.check('#publish')
    assert p.input_value('[name=startAt]')=='2030-07-12T12:34' and p.input_value('[name=channel]')=='TestChannel'
    p.uncheck('#publish')
    p.fill('#firstRun','2030-07-10T10:00')
    p.fill('#every','3')
    p.select_option('[name=subMode]','constant')
    p.on('dialog',lambda dialog:dialog.accept())
    p.click('#savePlan')
    p.wait_for_selector('#pausePlan:visible')
    plan=m.planner.state()['plan']
    assert plan['settings']['subMode']=='constant' and not plan['settings']['publish']
    p.click('#pausePlan')
    p.wait_for_selector('#pausePlan',state='hidden')
    assert not m.planner.state()['plan']['enabled']
    job=dict(id='example',settings=m.validate(plan['settings']),tracks=[dict(title='One',description='Music')],music=['One'],videos=[dict(title='One',file='1.mp4',description='Full description',aspect='16:9'),dict(title='Two',file='2.mp4',description='Vertical',aspect='9:16')],status='Blender')
    gate=m.controls['example']=m.Gate(job)
    m.checkpoint(job)
    p.get_by_role('tab',name='Two · 9:16').click()
    assert 'Vertical' in p.get_by_role('tabpanel').inner_text() and not p.locator('#jobs img').count()
    p.get_by_role('button',name='Пауза').click()
    p.get_by_role('button',name='Продолжить').click()
    p.get_by_role('button',name='Отменить серию').click()
    p.wait_for_selector('article:has-text("Отмена…")')
    assert gate.cancelled and not errors,errors
    b.close()
    server.shutdown()
    print('Preferences, recurring schedule, per-video tabs and controls OK')

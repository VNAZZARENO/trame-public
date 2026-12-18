"""P5-25: real Workspace, pixel equality of the slide and synthetic projects only."""
import io
import re
import pytest

from PIL import Image, ImageChops
from test_phase5_sidebar_donnees import relier, attendre_resultats
from test_p5_batch5_ergonomie import app, clipboard_app, trame, node, select, elements, drag_border  # noqa: F401
from test_p5_batch3_clipboard import save, cell, copy_range, paste_current
from test_p5_batch5_palette import customize, field, shared_palette
from test_p5_batch5_cohabitation import test_batch5_final_cohabitation as cohabitation

AUDIT = None


@pytest.fixture(autouse=True)
def audit_dir(tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), 'AUDIT', tmp_path)


def project(page, pid):
    return page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)


def theme(page, dark):
    b = page.get_by_role('button', name='Mode sombre', exact=True)
    if b.get_attribute('aria-pressed') != str(dark).lower():b.click()
    assert b.get_attribute('aria-pressed') == str(dark).lower()
    assert page.evaluate("document.documentElement.getAttribute('data-theme')==='dark'") == dark
    page.wait_for_function('document.getAnimations().every(a=>!(a instanceof CSSTransition)||a.playState!=="running")')


def pixels(page):
    page.evaluate('document.fonts.ready')
    im = Image.open(io.BytesIO(page.locator('.dm-workspace-slide').screenshot(animations='disabled'))).convert('RGB')
    # Exclude the one-pixel fractional edge where the editor's outer shadow is composited.
    return im.crop((1, 1, im.width-1, im.height-1))


def capture(page, name):
    page.screenshot(path=str(AUDIT/(name+'.png')), animations='disabled')


def sidebar(page):
    cell(page, 't0', 'r1', 'c2').click()
    cell(page, 't0', 'r1', 'c2').click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text=re.compile('^Ouvrir Données$')).click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    return page.locator('.dm-tdp')


def readable(page, selector):
    # Resolve CSS Color 4 through the browser, composite ancestor backgrounds, then calculate luminance independently.
    fg, bg = page.locator(selector).first.evaluate("""n=>{
      const c=document.createElement('canvas');c.width=c.height=1;const ctx=c.getContext('2d');
      function rgb(s){ctx.clearRect(0,0,1,1);ctx.fillStyle=s;ctx.fillRect(0,0,1,1);return [...ctx.getImageData(0,0,1,1).data];}
      const chain=[];for(let p=n;p;p=p.parentElement)chain.unshift(p);
      let bg=[255,255,255];for(const p of chain){const x=rgb(getComputedStyle(p).backgroundColor);bg=bg.map((v,i)=>x[i]*x[3]/255+v*(1-x[3]/255));}
      const f=rgb(getComputedStyle(n).color);return [f.slice(0,3).map((v,i)=>v*f[3]/255+bg[i]*(1-f[3]/255)),bg];
    }""")
    def luminance(rgb):
        c=[v/255 for v in rgb]
        c=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in c]
        return sum(v*w for v,w in zip(c,(.2126,.7152,.0722)))
    light, dark = sorted((luminance(fg),luminance(bg)),reverse=True)
    ratio=(light+.05)/(dark+.05)
    assert ratio >= 4.5, (selector, fg, bg, ratio)


def test_p525_a_toggle_pixels_json_history_requests(app):
    page, pid = app()
    theme(page, False)
    save(page, pid)
    if page.locator('[data-ref=btnDetect]').get_attribute('aria-checked') == 'true':page.locator('[data-ref=btnDetect]').click()
    while page.locator('.dm-workspace-toast__close').count():page.locator('.dm-workspace-toast__close').first.click()
    page.wait_for_load_state('networkidle')
    before = project(page, pid)
    image = pixels(page)
    light = page.locator('.dm-workspace-header').evaluate('n=>getComputedStyle(n).backgroundColor')
    capture(page, 'A-light')
    requests = []
    page.on('request', lambda r: requests.append(r.url) if r.method == 'PUT' else None)
    data_requests = []
    page.on('request', lambda r: data_requests.append(r.url) if '/api/donnees/' in r.url else None)
    theme(page, True)
    dark = page.locator('.dm-workspace-header').evaluate('n=>getComputedStyle(n).backgroundColor')
    assert dark != light
    capture(page, 'A-dark')
    image.save(AUDIT/'A-slide-light.png')
    pixels(page).save(AUDIT/'A-slide-dark.png')
    assert ImageChops.difference(image, pixels(page)).getbbox() is None
    assert project(page, pid) == before
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    assert page.locator('[data-ref=btnRedo]').is_disabled()
    theme(page, False)
    assert page.locator('.dm-workspace-header').evaluate('n=>getComputedStyle(n).backgroundColor') == light
    assert ImageChops.difference(image, pixels(page)).getbbox() is None
    assert project(page, pid) == before
    assert requests == data_requests == []


def test_p525_b_sidebar_grid_catalog_dates_preview(app):
    page, pid = app()
    before = project(page, pid)
    p = sidebar(page)
    theme(page, True)
    readable(page, '.dm-tdp-title')
    readable(page, '.dm-tdp-gridsearch')
    assert '108.31' in p.locator('.dm-tdp-kv').inner_text()
    relier(page, 'ZZF01 XX')
    readable(page, '[data-input=report-date]')
    attendre_resultats(page)
    capture(page, 'B-dark-dates')
    p.locator('[data-act=preview]').click()
    page.wait_for_selector('.dm-workspace-cell--apercu')
    model = project(page, pid)
    theme(page, False)
    assert project(page, pid) == model == before
    assert page.locator('.dm-workspace-cell--apercu').count() > 0
    theme(page, True)
    p.locator('[data-act=preview]').click()
    page.wait_for_function('!document.querySelector(".dm-workspace-cell--apercu")')
    p.locator('[data-act=cancel]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    p.locator('[data-act=link]').click()
    page.wait_for_selector('[data-input=catalog-search]')
    readable(page, '[data-input=catalog-search]')
    capture(page, 'B-dark-catalog')
    assert project(page, pid) == before
    assert page.locator('[data-ref=btnUndo]').is_disabled()


def test_p525_c_chart_palette_menu_modal_and_focus(app):
    page, pid = app()
    before = project(page, pid)
    customize(page)
    theme(page, True)
    readable(page, '.dm-panel-customize .dm-panel-tab[aria-selected=true]')
    field(page, 'style.seriesStyles.s1.color').get_by_role('button').click()
    shared_palette(page)
    readable(page, '.dm-palette__title')
    capture(page, 'C-dark-palette')
    page.keyboard.press('Escape')
    theme(page, False)
    assert project(page, pid) == before
    theme(page, True)
    node(page, 'chart').click(button='right', position={'x':20,'y':20})
    readable(page, '.dm-workspace-menu__label')
    page.keyboard.press('Escape')
    page.get_by_role('button', name='Modèle de présentation', exact=True).click()
    page.get_by_role('dialog', name='Enregistrer le modèle').wait_for()
    readable(page, '.dm-workspace-dialog__title')
    capture(page, 'C-dark-modal')
    page.get_by_role('dialog', name='Enregistrer le modèle').get_by_role('button', name='Annuler', exact=True).click()
    page.get_by_role('button', name='Modèle de présentation', exact=True).focus()
    page.keyboard.press('Tab')
    b=page.get_by_role('button', name='Mode sombre', exact=True)
    assert b.evaluate('n=>n===document.activeElement && n.matches(":focus-visible")')
    page.keyboard.press('Space')
    assert b.get_attribute('aria-pressed') == 'false'
    assert project(page, pid) == before


def test_p525_d_preference_reload_other_project_and_other_page(app):
    page, pid = app()
    before = project(page, pid)
    theme(page, True)
    assert page.evaluate('localStorage.getItem("trame-theme")') == 'dark'
    page.reload()
    page.wait_for_selector('[data-ref=btnTheme]')
    assert page.get_by_role('button', name='Mode sombre', exact=True).get_attribute('aria-pressed') == 'true'
    assert project(page, pid) == before
    other=page.evaluate("""async()=>{
      const r=await fetch('api/projets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({nom:'Autre projet synthetique',auteur:'Test'})});
      return(await r.json()).projectId;
    }""")
    before_other=project(page, other)
    base=page.url.split('/projets/')[0]
    page.goto(base+'/projets/'+other)
    page.wait_for_selector('[data-ref=btnTheme]')
    assert page.get_by_role('button', name='Mode sombre', exact=True).get_attribute('aria-pressed') == 'true'
    theme(page, False)
    assert page.evaluate('localStorage.getItem("trame-theme")') == 'light'
    assert project(page, other) == before_other
    page.goto(base+'/donnees')
    assert page.evaluate('document.documentElement.getAttribute("data-theme")') is None
    page.locator('#theme-toggle').click()
    page.goto(base+'/projets/'+pid)
    page.wait_for_selector('[data-ref=btnTheme]')
    assert page.get_by_role('button', name='Mode sombre', exact=True).get_attribute('aria-pressed') == 'true'
    assert project(page, pid) == before


def test_p525_storage_blocked_and_toggle_during_edit(app):
    page, pid = app()
    before = project(page, pid)
    # Leave identity available to this synthetic fixture while denying the two optional preferences.
    page.add_init_script("""for(const name of ['getItem','setItem']){
      const original=Storage.prototype[name];Storage.prototype[name]=function(k,...args){
        if(k==='trame-theme'||k==='trame-sidebar')throw new DOMException('Storage denied','SecurityError');
        return original.call(this,k,...args);
      };
    }""")
    page.reload()
    page.wait_for_selector('[data-ref=btnTheme]')
    theme(page, True)
    theme(page, False)
    assert project(page, pid) == before
    cell(page,'t1','r1','c1').dblclick()
    editor=page.locator('.dm-workspace-el--editing [contenteditable]:not([contenteditable=false])').first
    editor.wait_for()
    theme(page, True)
    assert editor.is_visible()
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    assert project(page, pid) == before
    page.keyboard.press('Escape')
    page.reload()
    page.wait_for_selector('[data-ref=btnTheme]')
    assert page.get_by_role('button', name='Mode sombre', exact=True).get_attribute('aria-pressed') == 'false'


def test_p525_e_final_cohabitation_both_themes(app):
    # Reuse the proven journey, now exercising its interactions in both new theme states.
    for dark in (False, True):
        def themed_app():
            page, pid = app()
            theme(page, dark)
            page.evaluate("""()=>{
              window.__copyEvents=[];window.__pasteEvents=[];
              window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}));
              document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted}),true);
            }""")
            before=project(page,pid)
            copy_range(page,'t1','r1','c1','r1','c1')
            cell(page,'t0','r2','c1').click()
            paste_current(page)
            after=save(page,pid)
            assert elements(after)['t0']['content']['rows'][1]['cells']['c1']['value'] == elements(before)['t1']['content']['rows'][0]['cells']['c1']['value']
            assert elements(after)['t0']['bindings'] == elements(before)['t0']['bindings']
            assert elements(after)['t1'] == elements(before)['t1']
            assert page.get_by_role('button',name='Mode sombre',exact=True).get_attribute('aria-pressed') == str(dark).lower()
            return page,pid
        cohabitation(themed_app)

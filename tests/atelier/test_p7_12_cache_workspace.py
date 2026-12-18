"""P7-12 dans le vrai Workspace : historique SYNTHÉTIQUE conservé après F5, vidé par « Vider le cache »,
par un nouveau nom saisi (SEC-06) et à l'ouverture d'un nouvel onglet/session (SEC-03)."""
import json
from playwright.sync_api import expect
from test_p7_batch10a_workspace import trame,app,save,project,cell  # noqa: F401
from test_p7_cache_recalculation_workspace import command

SEED = """async pid=>{const c=DeckMaker.calculationCache.create({synthetic:true,context:'synthetic:vws',projectIds:[pid]});
  await c.history(pid,'SYNTH|S1',()=>Promise.resolve([{date:'2026-01-02',value:100},{date:'2026-01-05',value:101}]));await c.flush();return c.status()}"""
COUNT = """async()=>{const db=await new Promise(r=>{const q=indexedDB.open('trame-calculation-'+DeckMaker.calculationCache.version+'-synthetic:vws');q.onsuccess=()=>r(q.result)});
  const n=await new Promise(r=>{const q=db.transaction('histories').objectStore('histories').count();q.onsuccess=()=>r(q.result)});db.close();return n}"""


def configure(page,pid):
    page.add_init_script('window.TRAME_SYNTHETIC_CACHE='+json.dumps({'synthetic':True,'context':'synthetic:vws','projectIds':[pid]}))


def ready(page):
    page.wait_for_selector('.dm-workspace-slide');cell(page,1,1).click()


def test_history_f5_clear_button_author_change_and_new_session(app):
    page,pid=app([{'rows':2,'cols':2,'values':[[1,None],[None,None]]}]);configure(page,pid);page.reload();ready(page)
    before=project(page,pid)
    assert page.evaluate(SEED,pid)=='snapshot' and page.evaluate(COUNT)==1
    page.reload();ready(page);assert page.evaluate(COUNT)==1,'F5 dans la même session : historique conservé'
    command(page,'Vider le cache');page.wait_for_function(COUNT.replace('return n}','return n===0}'))
    page.evaluate(SEED,pid);assert page.evaluate(COUNT)==1
    page.evaluate('()=>{Trame.demanderAuteur(true)}')
    dialog=page.locator('.modal[role=dialog]');expect(dialog).to_be_visible()
    dialog.locator('input.champ-nom').fill('Auteur Synthétique '+pid[-4:]);dialog.locator('[data-valider]').click()
    page.wait_for_function(COUNT.replace('return n}','return n===0}'))
    page.evaluate(SEED,pid);assert page.evaluate(COUNT)==1
    other=page.context.new_page()
    try:
        configure(other,pid);other.goto(page.url);ready(other)
        other.wait_for_function(COUNT.replace('return n}','return n===0}'))
    finally:other.close()
    assert project(page,pid)['slides']==before['slides'],'Les purges ne modifient jamais le projet'

"""Fenêtre Query et données MANDATES : « Tout actualiser » ne demande le mot de passe qu'une fois ; annuler garde les valeurs."""
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
RACINE = Path(__file__).resolve().parents[2]

PAGE = """<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/static/css/atelier/query-automation.css"></head><body><div id="racine"></div>
<script src="/static/js/atelier/contrats.js"></script><script src="/static/js/atelier/query-automation.js"></script><script>
const DM = window.DeckMaker, journal = window.journal = { appels: [], toasts: [], demandes: 0 };
const lien = (id, mandates) => Object.assign({ automationId: 'aql-' + id, kind: 'table', source: { type: 'requete', id, name: 'Requête ' + id, dossier: '', revision: 'a'.repeat(64) },
  definition: { steps: [{ type: 'source' }] }, params: { asOf: 'requete', fonds: 'requete' },
  mapping: { columns: [['code', 'c1']], key: ['code'], rows: [['A', 'r1'], ['B', 'r2']], headerRow: 'r0' }, free: { columns: [], orphans: [] }, lastRefresh: null }, mandates ? { protection: 'mandates' } : {});
const table = (id, mandates) => ({ elementId: 'el-' + id, kind: 'table', name: 'Tableau ' + id, content: { columns: [{ columnKey: 'c1', header: 'Code' }],
  rows: ['r0', 'r1', 'r2'].map(k => ({ rowKey: k, cells: { c1: { value: 'avant', bindingId: null } } })) }, style: {}, queryLink: lien(id, mandates) });
window.projet = { slides: [{ slideId: 's1', elements: [table('g1', true), table('l1', false), table('g2', true)] }] };
let ouvert = false;
window.GsmSession = { jeton: () => ouvert ? 'J' : null, avecJeton: fn => fn().catch(e => {
  if (e.code !== 'gsm_verrouille') throw e;
  journal.demandes++;
  if (window.annuler) throw Object.assign(new Error('Données MANDATES : mot de passe non saisi.'), { code: e.code, annule: true });
  ouvert = true; return fn(); }) };
const serveur = async b => { journal.appels.push(b.element.elementId);
  if (b.element.queryLink.protection && !ouvert) throw Object.assign(new Error('Données MANDATES : mot de passe demandé.'), { code: 'gsm_verrouille' });
  const e = JSON.parse(JSON.stringify(b.element)); e.content.rows[1].cells.c1.value = 'après'; return { element: e }; };
window.ouvrir = () => DM.queryAutomation.open({ root: document.getElementById('racine'), mode: 'list', page: '/Query/', project: () => projet, slideId: () => 's1',
  toast: (m, g) => journal.toasts.push([m, g]), adapter: { versions: async () => ({ requetes: {}, graphiques: {} }), actualiser: b => GsmSession.avecJeton(() => serveur(b)) },
  commit: (raison, f) => { const copie = JSON.parse(JSON.stringify(projet)); const r = f(copie); if (r && r.ok === false) return r; window.projet = copie; return { ok: true }; } });
window.valeurs = () => projet.slides[0].elements.map(e => e.content.rows[1].cells.c1.value);
</script></body></html>"""


class _Serveur(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture
def page():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Serveur, directory=str(RACINE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_api.sync_playwright() as pw:
        try:
            nav = pw.chromium.launch(channel="chrome")
        except Exception as exc:
            pytest.skip(f"Chrome indisponible : {exc}")
        p = nav.new_page()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        p.route("**/essai.html", lambda r: r.fulfill(body=PAGE, content_type="text/html"))
        p.goto(base + "/essai.html")
        yield p
        nav.close()
    srv.shutdown()


def _tout(page):
    page.evaluate("ouvrir()")
    page.click("[data-act=tout]")
    page.wait_for_function("journal.toasts.length > 0")


def test_mot_de_passe_demande_une_seule_fois(page):
    _tout(page)
    assert page.evaluate("valeurs()") == ["après"] * 3 and page.evaluate("journal.demandes") == 1
    assert page.evaluate("journal.toasts") == [["3 objets actualisés.", "success"]]


def test_annuler_garde_les_valeurs_gsm_et_actualise_le_reste(page):
    page.evaluate("window.annuler = true")
    _tout(page)
    assert page.evaluate("valeurs()") == ["avant", "après", "avant"] and page.evaluate("journal.demandes") == 1
    msg, genre = page.evaluate("journal.toasts[0]")
    assert genre == "warning" and "Tableau g1" in msg and "Tableau g2" in msg and "Tableau l1" not in msg


def test_cadenas_delier_confirme_et_bandes(page):
    page.evaluate("ouvrir()")
    assert page.locator(".dm-qr-item .dm-qr-verrou").count() == 2
    page.click('[data-act="delier"][data-el="el-g1"]')
    assert "assistant" in page.inner_text('[data-el="el-g1"] .dm-qr-confirme') and page.evaluate("!!projet.slides[0].elements[0].queryLink")
    page.click('[data-act="delier-oui"]')
    assert page.evaluate("projet.slides[0].elements[0].queryLink") is None
    page.click('.dm-qr-item[data-el="el-g2"] .dm-qr-bandes summary')
    page.fill('.dm-qr-item[data-el="el-g2"] [data-bande="paire"]', "#e5cc92")
    page.click('[data-act="bandes"][data-el="el-g2"]')
    assert page.evaluate("projet.slides[0].elements[2].queryLink.bandes") == {"paire": "#E5CC92", "impaire": "#FFFFFF"}
    assert page.evaluate("projet.slides[0].elements[2].style.rowStyles.r2.background") == "#E5CC92"


# « Actualiser les données + recalculer » (menu Recalcul) : refreshAll, sans fenêtre.
_RECALCUL = """async () => { let n = 0; const b = await DM.queryAutomation.refreshAll({ project: () => projet, gsmOuvert: () => !!GsmSession.jeton(),
  adapter: { actualiser: b => b.element.elementId === window.enPanne ? Promise.reject(new Error('Query injoignable.')) : GsmSession.avecJeton(() => serveur(b)) },
  commit: (raison, f) => { n++; const c = JSON.parse(JSON.stringify(projet)); f(c); window.projet = c; return { ok: true }; } });
  return Object.assign(b, { transactions: n }); }"""


def test_recalcul_ne_demande_jamais_le_mot_de_passe(page):
    b = page.evaluate(_RECALCUL)
    assert b == {"total": 3, "ok": 1, "refus": [], "mandates": 2, "transactions": 1}
    assert page.evaluate("valeurs()") == ["avant", "après", "avant"] and page.evaluate("journal.demandes") == 0


def test_recalcul_session_gsm_ouverte_une_seule_transaction(page):
    page.evaluate("ouvert = true")
    b = page.evaluate(_RECALCUL)
    assert (b["ok"], b["mandates"], b["transactions"]) == (3, 0, 1) and page.evaluate("valeurs()") == ["après"] * 3


def test_recalcul_un_refus_n_arrete_pas_les_autres(page):
    page.evaluate("ouvert = true; window.enPanne = 'el-l1'")
    b = page.evaluate(_RECALCUL)
    assert b["ok"] == 2 and b["refus"] == ["Tableau l1 : Query injoignable."]
    assert page.evaluate("valeurs()") == ["après", "avant", "après"]

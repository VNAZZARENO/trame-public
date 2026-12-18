"""P6-21 / P6-22 — concurrence des lectures DataLoader du vérificateur de statuts (module réel, Edge réel).

Les réponses du DataLoader sont CONTRÔLÉES : opts.points renvoie des promesses résolues ou rejetées à la main, dans l'ordre
voulu. Une ancienne lecture qui termine réellement après une lecture récente ne doit jamais modifier le statut affiché."""
import pytest
from test_p5_batch3_clipboard import app, trame  # noqa: F401

BANC = """() => {
  window.__banc = (rep) => {
    const lectures = [];
    const eng = DeckMaker.automationStatus.create({
      points: (sid, relire) => new Promise((res, rej) => lectures.push({sid, relire, res, rej})),
      series: () => ({metadata: {observationFrequency: 'daily'}}), onUpdate: () => {}});
    const lien = (id, sid, regle, obs) => Object.assign({bindingId: id, role: 'cell', label: id, seriesId: sid, universeId: 'u'}, regle ? {dateRule: regle} : {}, obs ? {observation: obs} : {});
    const table = (cells) => ({elementId: 't0', kind: 'table', bindings: cells.filter(c => c.b).map(c => c.b),
      content: {columns: cells.map((c, i) => ({columnKey: 'c' + (i + 1)})), rows: [{rowKey: 'r1', cells: Object.fromEntries(cells.map((c, i) => ['c' + (i + 1), {value: c.v, bindingId: c.b ? c.b.bindingId : null}]))}]}});
    const tick = () => new Promise(r => setTimeout(r, 10));
    return {eng, lectures, lien, table, tick};
  };
}"""

# Données : ZZ01 au 31/08 = 108.31 (à jour) ; l'ANCIENNE réponse ne contient que le 28/08 (observation décalée → orange).
A_JOUR = [{'date': '2026-08-28', 'value': 108.28}, {'date': '2026-08-31', 'value': 108.31}]
DECALEE = [{'date': '2026-08-28', 'value': 108.31}]


def scenario(page, script):
    page.evaluate(BANC)
    return page.evaluate("async ([A_JOUR, DECALEE]) => { " + script + " }", [A_JOUR, DECALEE])


PREAMBULE = """
  const {eng, lectures, lien, table, tick} = __banc();
  const projet = (rep, cells) => ({reportingDate: rep, slides: [{slideId: 's1', elements: [table(cells)]}]});
  const c1 = {v: 108.31, b: lien('b1', 'u|ZZ01|NAV', {kind: 'report'}, {requested: '2026-08-31', observed: '2026-08-31'})};
  const st = (k) => (eng.statusOf(k) || {}).status;
  const sync = async (p, s) => { eng.sync(p, s); await tick(); };   // les lectures partent en micro-tâche
"""


def test_ancienne_lecture_lente_ne_remplace_pas_un_vert_recent(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p = projet('2026-08-31', [c1]);
      await sync(p, p.slides[0]);                 // lecture A (lente)
      eng.reset(); await sync(p, p.slides[0]);    // nouvelle vérification : lecture B
      const ordre = lectures.map(l => l.relire);
      lectures[1].res(A_JOUR); await tick();    // B termine la première : VERT
      const apresB = st('t0|cell|r1|c1');
      lectures[0].res(DECALEE); await tick();   // A termine ensuite avec une information ancienne
      return {lectures: lectures.length, ordre, apresB, final: st('t0|cell|r1|c1')};""")
    assert r['lectures'] == 2 and r['ordre'] == [True, True]
    assert r['apresB'] == 'ok'
    assert r['final'] == 'ok', r


def test_ancienne_reussite_ne_masque_pas_un_echec_recent(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p = projet('2026-08-31', [c1]);
      await sync(p, p.slides[0]); eng.reset(); await sync(p, p.slides[0]);
      lectures[1].rej(new Error('DataLoader : panne')); await tick();
      const apresB = st('t0|cell|r1|c1');
      lectures[0].res(A_JOUR); await tick();
      return {apresB, final: st('t0|cell|r1|c1')};""")
    assert r['apresB'] == 'error' and r['final'] == 'error', r


def test_echec_ancien_apres_reussite_recente(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p = projet('2026-08-31', [c1]);
      await sync(p, p.slides[0]); eng.reset(); await sync(p, p.slides[0]);
      lectures[1].res(A_JOUR); await tick();
      lectures[0].rej(new Error('ancienne panne')); await tick();
      return st('t0|cell|r1|c1');""")
    assert r == 'ok', r


def test_reporting_change_pendant_la_lecture(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p1 = projet('2026-08-31', [c1]);
      const c1b = {v: 108.28, b: lien('b1', 'u|ZZ01|NAV', {kind: 'report'}, {requested: '2026-08-28', observed: '2026-08-28'})};
      const p2 = projet('2026-08-28', [c1b]);
      await sync(p1, p1.slides[0]);               // A : ancre Paris au 31/08
      window.TRAME_PARIS_TODAY = '2026-08-28';
      await sync(p2, p2.slides[0]);               // B : nouvelle ancre PIT, valeur correspondante
      const n = lectures.length;
      lectures[n - 1].res(A_JOUR); await tick();
      const apresB = st('t0|cell|r1|c1');
      lectures[0].res(DECALEE); await tick();   // A répond pour l'ancien reporting
      return {n, apresB, final: st('t0|cell|r1|c1')};""")
    assert r['n'] == 2 and r['apresB'] == 'ok' and r['final'] == 'ok', r


def test_liaison_modifiee_ou_supprimee_pendant_la_lecture(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p1 = projet('2026-08-31', [c1]);
      const c1x = {v: 208.31, b: lien('b1', 'u|ZZ02|NAV', {kind: 'report'}, {requested: '2026-08-31', observed: '2026-08-31'})};
      const p2 = projet('2026-08-31', [c1x]);
      await sync(p1, p1.slides[0]);               // A : ancienne source ZZ01
      await sync(p2, p2.slides[0]);               // B : source remplacée par ZZ02
      lectures[1].res([{date: '2026-08-31', value: 208.31}]); await tick();
      const apresB = st('t0|cell|r1|c1');
      lectures[0].res([{date: '2026-08-31', value: 999}]); await tick();   // ancienne source : jamais appliquée
      const final = st('t0|cell|r1|c1');
      const p3 = projet('2026-08-31', [{v: 'manuel', b: null}]);            // liaison supprimée pendant une lecture C
      await sync(p1, p1.slides[0]); await sync(p3, p3.slides[0]);
      lectures[lectures.length - 1].res(A_JOUR); await tick();
      return {apresB, final, apresSuppression: eng.statusOf('t0|cell|r1|c1'), cibles: eng.targetsOf('t0').length};""")
    assert r['apresB'] == 'ok' and r['final'] == 'ok', r
    assert r['apresSuppression'] is None and r['cibles'] == 0, r


def test_plusieurs_cellules_meme_source_et_changement_de_slide(app):
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const c2 = {v: 108.31, b: lien('b2', 'u|ZZ01|NAV', {kind: 'report'}, {requested: '2026-08-31', observed: '2026-08-31'})};
      const p = projet('2026-08-31', [c1, c2]);
      const autre = {slideId: 's2', elements: [Object.assign(table([{v: 5, b: lien('b9', 'u|ZZ09|NAV', {kind: 'report'}, {requested: '2026-08-31', observed: '2026-08-31'})}]), {elementId: 't9'})]};
      await sync(p, p.slides[0]);                 // A : une seule lecture pour deux cellules de même source
      const uneLecture = lectures.length;
      await sync(p, autre);                       // changement de slide pendant A
      eng.reset(); await sync(p, p.slides[0]);    // retour + nouvelle vérification : B
      lectures[lectures.length - 1].res(A_JOUR); await tick();
      lectures[0].res(DECALEE); await tick();
      return {uneLecture, s: [st('t0|cell|r1|c1'), st('t0|cell|r1|c2')], global: eng.summaryOf('t0').status};""")
    assert r['uneLecture'] == 1 and r['s'] == ['ok', 'ok'] and r['global'] == 'ok', r


def test_reperage_desactive_pendant_la_lecture(app):
    """Repérage OFF puis ON pendant une lecture : seule la vérification relancée peut écrire un statut."""
    page, _ = app()
    r = scenario(page, PREAMBULE + """
      const p = projet('2026-08-31', [c1]);
      await sync(p, p.slides[0]);                 // A (Repérage ON)
      eng.reset();                              // Repérage OFF
      lectures[0].res(DECALEE); await tick();   // A termine pendant OFF
      const pendantOff = st('t0|cell|r1|c1');
      eng.reset(); await sync(p, p.slides[0]);    // Repérage ON : B
      const avantB = st('t0|cell|r1|c1');
      lectures[1].res(A_JOUR); await tick();
      return {pendantOff, avantB, final: st('t0|cell|r1|c1')};""")
    assert r['avantB'] == 'pending' and r['final'] == 'ok', r

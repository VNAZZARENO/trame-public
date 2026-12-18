"""P10-26 — modèle pur de sélection de dates (DM.dateSelection) : résultats attendus CALCULÉS INDÉPENDAMMENT (arithmétique de la fixture), jamais le moteur contre lui-même.
Horloge contrôlée (window.TRAME_PARIS_TODAY / Date simulée), jamais l'horloge de la machine."""
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td


def charge(scene):
    scene.create(elements_de_test())
    scene.page.reload()
    td(scene.page, 'r1', 'c1').wait_for()
    return scene.page

PTS = [{"date": "2025-12-31", "value": 100}, {"date": "2026-01-02", "value": 105}, {"date": "2026-01-05", "value": 110}]


def ev(page, spec_patch, points=PTS, today="2026-01-05", freq="daily"):
    return page.evaluate(
        """([patch, points, today, freq]) => { window.TRAME_PARIS_TODAY = today; const DS = window.DeckMaker.dateSelection;
           const spec = Object.assign(DS.defaultSpec(), patch); const r = DS.evaluate(spec, points, { frequency: freq });
           return { value: r.value, a: r.a, b: r.b, errors: r.errors, notes: r.notes, observation: r.observation || null, performance: r.performance || null, anchor: r.anchor }; }""",
        [spec_patch, points, today, freq])


def fixed(a, b=None, perf=True, **kw):
    return dict(kind="fixed", perf=perf, fixedStart=a, fixedEnd=b or a, preset="custom", **kw)


def test_niveau_et_performances_fixture_independante(final_scene):  # noqa: F811
    p = charge(final_scene)
    r = ev(p, fixed("2026-01-02", perf=False))                                   # OFF : niveau exact au 02/01/2026 = 105
    assert r["value"] == 105 and r["observation"] == {"requested": "2026-01-02", "observed": "2026-01-02"}
    r = ev(p, fixed("2025-12-31", "2026-01-05"))                                 # ON : 110/100 - 1 = 10 %
    assert abs(r["value"] - 0.10) < 1e-12 and r["performance"]["version"] == "level-return-2"
    assert r["performance"]["start"] == {"requested": "2025-12-31", "observed": "2025-12-31", "value": 100} and r["performance"]["anchor"] == "2026-01-05"
    r = ev(p, dict(kind="rolling", perf=True, preset="ytd", startN=0, startU="ytd", endN=0, endU="d"))   # YTD au 05/01 : 31/12 -> aujourd'hui
    assert r["a"] == "2025-12-31" and r["b"] == "2026-01-05" and abs(r["value"] - 0.10) < 1e-12
    r = ev(p, dict(kind="rolling", perf=True, preset="5d", startN=5, startU="d"))                         # 5J calendaires : début 31/12
    assert r["a"] == "2025-12-31" and abs(r["value"] - 0.10) < 1e-12
    assert ev(p, dict(kind="rolling", perf=False, preset="5d", startN=5, startU="d"))["value"] == 100     # OFF 5J : niveau à J-5


def test_negative_nulle_denominateur_absence_futur_fraicheur(final_scene):  # noqa: F811
    p = charge(final_scene)
    down = [{"date": "2026-01-01", "value": 200}, {"date": "2026-01-05", "value": 150}]
    assert abs(ev(p, fixed("2026-01-01", "2026-01-05"), down)["value"] - (-0.25)) < 1e-12                 # 150/200 - 1
    flat = [{"date": "2026-01-01", "value": 80}, {"date": "2026-01-05", "value": 80}]
    assert ev(p, fixed("2026-01-01", "2026-01-05"), flat)["value"] == 0
    zero = [{"date": "2026-01-01", "value": 0}, {"date": "2026-01-05", "value": 5}]
    r = ev(p, fixed("2026-01-01", "2026-01-05"), zero)
    assert r["value"] is None and any("nulle" in e for e in r["errors"])
    r = ev(p, fixed("2025-12-01", "2026-01-05"))                                                          # historique insuffisant
    assert r["value"] is None and any("Aucune observation" in e for e in r["errors"])
    r = ev(p, fixed("2026-01-06", perf=False))                                                            # date future
    assert r["value"] is None and r["errors"]
    bad = [{"date": "2026-01-01", "value": None}, {"date": "2026-01-05", "value": 3}]
    r = ev(p, fixed("2026-01-01", "2026-01-05"), bad)                                                     # valeur absente
    assert r["value"] is None and any("invalide" in e for e in r["errors"])
    r = ev(p, fixed("2026-01-04", perf=False))                                                            # dimanche : observation du 02/01, écart 2 j <= 7
    assert r["value"] == 105 and r["observation"]["observed"] == "2026-01-02"
    r = ev(p, fixed("2026-01-04", perf=False, threshold=1))
    assert r["value"] is None and any("trop ancienne" in e for e in r["errors"])
    assert ev(p, fixed("2026-01-03", perf=False))["value"] == 105                                         # jamais 110 (05/01, futur)
    r = ev(p, fixed("2026-01-05", "2025-12-31"))                                                          # bornes inversées
    assert r["value"] is None and r["errors"]
    dup = [{"date": "2026-01-02", "value": 1}, {"date": "2026-01-02", "value": 2}, {"date": "2026-01-05", "value": 4}]
    assert ev(p, fixed("2026-01-02", "2026-01-05"), dup)["value"] == 1.0                                  # doublon : la dernière lue l'emporte, 4/2 - 1


def test_ancre_paris_horloge_controlee_et_dates_fixes(final_scene):  # noqa: F811
    p = charge(final_scene)
    var5 = dict(kind="rolling", perf=False, preset="5d", startN=5, startU="d")
    pts = [{"date": "2026-01-02", "value": 105}, {"date": "2026-01-07", "value": 120}, {"date": "2026-01-12", "value": 130}]
    a = ev(p, var5, pts, today="2026-01-12")
    b = ev(p, var5, pts, today="2026-01-17")
    assert (a["a"], a["value"]) == ("2026-01-07", 120) and (b["a"], b["value"]) == ("2026-01-12", 130)    # variable : suit la date du jour
    f1 = ev(p, fixed("2026-01-07", perf=False), pts, today="2026-01-12")
    f2 = ev(p, fixed("2026-01-07", perf=False), pts, today="2026-01-17")
    assert f1["value"] == f2["value"] == 120 and f1["a"] == f2["a"] == "2026-01-07"                       # fixe : inchangée
    r = ev(p, dict(kind="rolling", perf=False, preset="today", startN=0, startU="d", threshold=3), pts, today="2026-01-20")
    assert r["a"] == "2026-01-20" and r["value"] is None                                                  # la dernière observation n'est jamais l'ancre

    def m(today, n, u):
        return ev(p, dict(kind="rolling", perf=False, preset="custom", startN=n, startU=u), [{"date": "1999-01-01", "value": 1}], today=today, freq="annual")["a"]
    assert m("2026-03-31", 1, "m") == "2026-02-28" and m("2028-03-31", 1, "m") == "2028-02-29" and m("2026-01-15", 2, "m") == "2025-11-15"
    assert m("2028-02-29", 1, "y") == "2027-02-28" and m("2026-01-05", 7, "w") == "2025-11-17"           # 7 semaines = 49 jours


def test_horloge_paris_minuit_et_changement_d_heure(final_scene):  # noqa: F811
    p = charge(final_scene)
    p.evaluate("window.TRAME_PARIS_TODAY = null")
    js = """t => { const R = Date; window.Date = class extends R { constructor(...a) { super(...(a.length ? a : [t])); } static now() { return new R(t).getTime(); } };
               const v = window.DeckMaker.tableData.parisToday(); window.Date = R; return v; }"""
    for instant, attendu in (("2026-03-28T23:30:00Z", "2026-03-29"), ("2026-03-29T00:30:00Z", "2026-03-29"), ("2026-10-24T22:30:00Z", "2026-10-25"),
                             ("2026-10-25T23:30:00Z", "2026-10-26"), ("2026-06-30T21:59:00Z", "2026-06-30"), ("2026-06-30T22:00:00Z", "2026-07-01")):
        assert p.evaluate(js, instant) == attendu, instant


def test_disponibilite_frise_deux_etats_et_frequence(final_scene):  # noqa: F811
    p = charge(final_scene)
    out = p.evaluate("""() => { const DS = window.DeckMaker.dateSelection;
      const monthly = [{date:'2026-01-31',value:1},{date:'2026-02-28',value:2},{date:'2026-03-31',value:3}];
      const daily = [{date:'2026-01-02',value:1},{date:'2026-01-05',value:2},{date:'2026-01-30',value:3}];
      return { m: DS.availabilityOf(monthly, '2026-02-15', 45), mOut: DS.availabilityOf(monthly, '2026-01-30', 45), mStrict: DS.availabilityOf(monthly, '2026-02-15', 7),
               dWeekend: DS.availabilityOf(daily, '2026-01-04', 7), dGap: DS.availabilityOf(daily, '2026-01-20', 7), dExact: DS.availabilityOf(daily, '2026-01-30', 7),
               seg: DS.segments(daily, '2026-01-18', '2026-01-24', 7).filter(s => s.s === '2026-01-20')[0].counts }; }""")
    assert out == {"m": "available", "mOut": "outside", "mStrict": "missing", "dWeekend": "available", "dGap": "missing", "dExact": "available",
                   "seg": {"available": 0, "missing": 1, "outside": 0}}


def test_reglage_commun_individuel_et_reinitialisation(final_scene):  # noqa: F811
    p = charge(final_scene)
    out = p.evaluate("""() => { const DS = window.DeckMaker.dateSelection, st = { common: DS.defaultSpec(), overrides: {} };
      const month = Object.assign(DS.defaultSpec(), { preset: '1m', startN: 1, startU: 'm' });
      DS.commit(st, 'dax', month);
      const afterOne = [DS.resolveFor(st, 'dax').preset, DS.resolveFor(st, 'cac').preset];
      const ytd = Object.assign(DS.defaultSpec(), { preset: 'ytd', startN: 0, startU: 'ytd' });
      DS.commit(st, 'all', ytd);
      const afterCommon = [DS.resolveFor(st, 'dax').preset, DS.resolveFor(st, 'cac').preset, DS.resolveFor(st, 'stoxx').preset];
      DS.inherit(st, 'dax');
      const afterReset = DS.resolveFor(st, 'dax').preset;
      DS.commit(st, 'cac', DS.clone(st.common));
      return { afterOne, afterCommon, afterReset, keys: Object.keys(st.overrides) }; }""")
    assert out == {"afterOne": ["1m", "5d"], "afterCommon": ["1m", "ytd", "ytd"], "afterReset": "ytd", "keys": []}


def test_aller_retour_regles_contrat(final_scene):  # noqa: F811
    p = charge(final_scene)
    out = p.evaluate("""() => { const DS = window.DeckMaker.dateSelection, res = [];
      for (const patch of [{preset:'5d',startN:5,startU:'d'},{preset:'1m',startN:1,startU:'m'},{preset:'ytd',startN:0,startU:'ytd'},{preset:'10y',startN:10,startU:'y'},{preset:'custom',startN:3,startU:'w'}]) {
        const s = Object.assign(DS.defaultSpec(), patch), r = DS.toRules(s), b = DS.fromRules(r.start, r.end, true, 7);
        res.push([r.start, r.end, b.preset, b.startN, b.startU]); }
      return res; }""")
    assert out[0] == [{"kind": "offset", "n": 5, "unit": "days"}, {"kind": "report"}, "5d", 5, "d"]
    assert out[1][:2] == [{"kind": "offset", "n": 1, "unit": "months"}, {"kind": "report"}] and out[1][2] == "1m"
    assert out[2][0] == {"kind": "ytd"} and out[2][2] == "ytd" and out[3][2] == "10y"
    assert out[4][0] == {"kind": "offset", "n": 21, "unit": "days"} and out[4][2] == "custom"             # 3 semaines stockées en 21 jours

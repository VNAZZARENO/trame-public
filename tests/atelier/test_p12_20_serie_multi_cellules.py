"""P12-20 — une même série du Catalogue associée à PLUSIEURS cellules (périodes et paramètres propres à chacune). Données synthétiques (fixtures V219).

Règles : 1 série pour N cellules = la même série liée à chaque cellule ; N séries pour N cellules = inchangé ; 2 séries pour 3 cellules = refusé."""
import datetime as dt
import os

from playwright.sync_api import expect

from test_p11_27_v219_interface import (  # noqa: F401
    session219, local, search, expand, check, live_element, save_reload, open_table, next_dates, value)


def _saisir(page, debut, fin=None):
    page.locator("[data-ds=fixed]").click()
    page.locator("[data-ds-preset=custom]").click()
    for part, jour in [("fixedStart", debut)] + ([("fixedEnd", fin)] if fin else []):
        page.locator('[data-ds-date="' + part + '"]').fill(jour)
        page.locator('[data-ds-date="' + part + '"]').dispatch_event("change")


def _liaisons(element):
    par_id = {b["bindingId"]: b for b in element["bindings"]}
    return [par_id[element["content"]["rows"][0]["cells"][c].get("bindingId")] for c in ("c1", "c2", "c3")]


def test_meme_serie_trois_cellules_periodes_independantes_undo_redo_f5_et_independance(session219):
    page, st, url = session219
    _, eid = open_table(page, st, url, cols=3, targets=3)
    avant = live_element(page, eid)
    search(page, "MXEF"); expand(page)
    sid = st["data"]["series"][0]["seriesId"]
    check(page, sid)                                              # UNE série pour trois cellules
    next_dates(page)
    assert not page.get_by_role("alert").count() or "incompatible" not in page.get_by_role("alert").inner_text()
    scope = page.locator("[data-ds=scope]")
    expect(scope).to_have_value("r1|c1")
    _saisir(page, "2026-10-30")                                   # c1 : niveau à une date
    scope.select_option("r1|c2")
    page.locator("[data-ds=perf]").click()
    _saisir(page, "2026-10-01", "2026-11-20")                     # c2 : performance 01/10 → 20/11
    scope.select_option("r1|c3")
    page.locator("[data-ds=perf]").click()
    _saisir(page, "2026-09-01", "2026-11-20")                     # c3 : performance 01/09 → 20/11 (autre période, même série)
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)
    if os.environ.get("TRAME_P12_20_CAPTURES"):   # captures facultatives, jamais écrites dans le dépôt
        page.screenshot(path=os.path.join(os.environ["TRAME_P12_20_CAPTURES"], "p12_20_meme_serie_trois_cellules.png"))
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    apres = live_element(page, eid)
    b1, b2, b3 = _liaisons(apres)
    # structure et dimensions inchangées ; trois liaisons INDÉPENDANTES sur la MÊME série
    assert [len(apres["content"]["rows"]), len(apres["content"]["columns"])] == [len(avant["content"]["rows"]), len(avant["content"]["columns"])]
    assert len({b1["bindingId"], b2["bindingId"], b3["bindingId"]}) == 3
    assert [b1["seriesId"], b2["seriesId"], b3["seriesId"]] == [sid] * 3
    assert "performance" not in b1 and b2["performance"]["version"] == "level-return-2" and b3["performance"]["version"] == "level-return-2"
    assert b2["performance"]["startRule"] != b3["performance"]["startRule"] and b2["performance"]["start"]["requested"] == "2026-10-01" and b3["performance"]["start"]["requested"] == "2026-09-01"
    v = lambda j: value(sid, dt.date.fromisoformat(j))
    cells = apres["content"]["rows"][0]["cells"]
    assert cells["c1"]["value"] == __import__("pytest").approx(v("2026-10-30"))
    assert cells["c2"]["value"] == __import__("pytest").approx(v("2026-11-20") / v("2026-10-01") - 1)      # calcul propre à chaque cellule
    assert cells["c3"]["value"] == __import__("pytest").approx(v("2026-11-20") / v("2026-09-01") - 1)
    assert cells["c2"]["value"] != cells["c3"]["value"]
    # Undo / Redo : une seule opération d'historique ; F5 : tout est relu à l'identique
    page.locator('[data-ref="btnUndo"]').click()
    assert live_element(page, eid) == avant
    page.locator('[data-ref="btnRedo"]').click()
    assert live_element(page, eid) == apres
    assert save_reload(page, eid) == apres
    # indépendance : retirer l'automatisation de c2 ne touche ni c1 ni c3
    r = page.evaluate("""eid => { const ws = TrameAtelier.courant(), p = ws.getProject(), e = p.slides[0].elements.find(x => x.elementId === eid);
      return ws.applyTableAutomation({ slideId: p.slides[0].slideId, elementId: eid, cells: [{ row: 'r1', col: 'c2', unlink: true }] }); }""", eid)
    assert r.get("ok") is not False, r
    final = live_element(page, eid)
    f1, f2, f3 = _liaisons(final)
    assert f2["seriesId"] is None and f1 == b1 and f3 == b3
    assert final["content"]["rows"][0]["cells"]["c1"] == apres["content"]["rows"][0]["cells"]["c1"]
    assert final["content"]["rows"][0]["cells"]["c3"] == apres["content"]["rows"][0]["cells"]["c3"]


def test_deux_series_pour_trois_cellules_refusees_et_destination_protegee(session219):
    page, st, url = session219
    _, eid = open_table(page, st, url, cols=3, targets=3)
    avant = live_element(page, eid)
    search(page, "MXEF"); expand(page)
    ids = [s["seriesId"] for s in st["data"]["series"][:2]]
    for sid in ids:
        check(page, sid)
    page.locator(".dm-tdp-foot [data-act=next]").click()
    expect(page.get_by_role("alert")).to_contain_text("Sélection incompatible : 2 série(s) pour 3 cellule(s)")
    assert live_element(page, eid) == avant and not st["points"]            # aucune lecture, aucune modification
    # une cellule déjà automatisée : la même série pour plusieurs cellules est refusée intégralement (aucune écriture partielle)
    page.locator('[data-cs-series="' + ids[1] + '"]').uncheck()
    page.locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector("[data-ds=scope]")
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    avec_liaisons = live_element(page, eid)
    assert len([b for b in avec_liaisons["bindings"] if b.get("seriesId")]) == 3
    cells = page.locator(".dm-tdp-cell")
    sidebar_cells = [cells.nth(i) for i in range(2)]
    sidebar_cells[0].click(); sidebar_cells[1].click(modifiers=["Control"])
    page.locator("[data-act=link]").click()
    page.wait_for_selector("[data-input=catalog-search]")
    search(page, "MXEF"); expand(page); check(page, ids[0])
    page.locator(".dm-tdp-foot [data-act=next]").click()
    expect(page.get_by_role("alert")).to_contain_text("Destination protégée")
    assert live_element(page, eid) == avec_liaisons


def _remplacer(session219, freq_a, freq_b, attendu):
    """P12-20-C1 : série A remplacée par B avant l'application (série partagée) : période conservée, seuil recalculé pour B."""
    page, st, url = session219
    a, b = st["data"]["series"][0], st["data"]["series"][1]
    a["metadata"]["observationFrequency"] = freq_a
    b["metadata"]["observationFrequency"] = freq_b
    _, eid = open_table(page, st, url, cols=3, targets=3)
    search(page, "MXEF"); expand(page)
    check(page, a["seriesId"])
    next_dates(page)
    scope = page.locator("[data-ds=scope]")
    for cle in ("r1|c1", "r1|c2", "r1|c3"):
        scope.select_option(cle)
        page.locator("[data-ds=perf]").click()
        _saisir(page, "2026-10-01", "2026-11-20")                # période propre (performance) : doit être conservée
    page.locator(".dm-tdp-arrow[data-act=prev]").click()         # retour au Catalogue
    page.wait_for_selector("[data-input=catalog-search]")
    search(page, "MXEF"); expand(page)
    page.locator('[data-cs-series="' + a["seriesId"] + '"]').uncheck()
    check(page, b["seriesId"])
    next_dates(page)
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    liaisons = _liaisons(live_element(page, eid))
    assert [x["seriesId"] for x in liaisons] == [b["seriesId"]] * 3
    assert all(x["performance"]["start"]["requested"] == "2026-10-01" and x["performance"]["end"]["requested"] == "2026-11-20" for x in liaisons), "période conservée"
    assert [x["performance"]["maxAgeDays"] for x in liaisons] == [attendu] * 3


def test_c1_remplacer_la_serie_recalcule_le_seuil_dependant_de_la_frequence(session219):
    """Quotidienne (7 j) → mensuelle (45 j)."""
    _remplacer(session219, "daily", "monthly", 45)


def test_c1_sens_inverse_mensuelle_vers_quotidienne(session219):
    """Mensuelle (45 j) → quotidienne (7 j)."""
    _remplacer(session219, "monthly", "daily", 7)


def _seuil(page, valeur):
    if not page.locator("[data-ds=threshold]").is_visible():
        page.locator("[data-ds=gear]").click()
    page.locator("[data-ds=threshold]").select_option(str(valeur))


def test_c2_n_series_n_cellules_inversion_conserve_les_tolerances_personnalisees(session219):
    """P12-20-C2 : N séries / N cellules : les réglages suivent la SÉRIE (A = 3 j, B = 15 j) ; inverser l'ordre ne les réinitialise pas."""
    page, st, url = session219
    a, b = st["data"]["series"][0], st["data"]["series"][1]
    a["metadata"]["observationFrequency"] = "daily"
    b["metadata"]["observationFrequency"] = "monthly"
    _, eid = open_table(page, st, url, cols=2, targets=2)
    search(page, "MXEF"); expand(page)
    check(page, a["seriesId"]); check(page, b["seriesId"])          # c1 = A, c2 = B
    next_dates(page)
    scope = page.locator("[data-ds=scope]")
    for cle, seuil in (("r1|c1", 3), ("r1|c2", 15)):
        scope.select_option(cle)
        page.locator("[data-ds=perf]").click()
        _saisir(page, "2026-10-01", "2026-11-20")
        _seuil(page, seuil)
    page.locator(".dm-tdp-arrow[data-act=prev]").click()
    page.wait_for_selector("[data-input=catalog-search]")
    search(page, "MXEF"); expand(page)
    page.locator('[data-cs-series="' + a["seriesId"] + '"]').uncheck()
    page.locator('[data-cs-series="' + b["seriesId"] + '"]').uncheck()
    check(page, b["seriesId"]); check(page, a["seriesId"])          # ordre inversé : c1 = B, c2 = A
    next_dates(page)
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    el = live_element(page, eid)
    par_id = {x["bindingId"]: x for x in el["bindings"]}
    c1, c2 = [par_id[el["content"]["rows"][0]["cells"][c]["bindingId"]] for c in ("c1", "c2")]
    assert [c1["seriesId"], c2["seriesId"]] == [b["seriesId"], a["seriesId"]]
    assert [c1["performance"]["maxAgeDays"], c2["performance"]["maxAgeDays"]] == [15, 3]    # réglages personnalisés conservés par série

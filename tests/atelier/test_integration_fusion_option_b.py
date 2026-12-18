"""Intégration phase 3 — fusion de cellules, option B (décision, 27/10/2026), en complément de TASK 04.

Une cellule VIDE dont la liaison est vraiment libre (ni série ni univers, aucune autre clé renseignée, une seule
référence) peut être couverte : la liaison est retirée proprement. Toute liaison active (série DataLoader), toute clé
inconnue renseignée et toute valeur couverte restent des refus, sans aucune modification.
1. Opérations (module element-ops) : règles 1 à 6, projet valide, liaisons financières préservées.
2. Interface : fusion autorisée sur des cellules à liaisons libres, refus sur une liaison reliée, Annuler / Rétablir,
   enregistrement et rechargement.
"""
import copy

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur sur port libre, data_dir temporaire
from test_personnalisation import annuler, enregistrer
from test_task07_avance import CREER, elements_de_test, el_serveur, td

ACTIVE = {"seriesId": "fixture_taux|ZZTX10 XX|YIELD", "universeId": "fixture_taux"}


@pytest.fixture
def ops(navigateur, adresse):
    context = navigateur.new_context()
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
    page.evaluate("""() => {
      window.O = DeckMaker.workspace.ops07;
      window.cree = () => DeckMaker.workspace.tableStructure.create(3, 3).element;   // liaison libre sur chaque cellule
      window.run = (e, cells) => {
        const before = JSON.stringify(e), result = O.mergeCells(e, cells);
        if (JSON.stringify(e) !== before) throw Error('Mutation de l’entrée');
        if (result.ok) {
          const p = DeckMaker.utils.createBlankProject(); p.slides[0].elements = [result.replace];
          const v = DeckMaker.utils.validateProject(p); if (!v.ok) throw Error(JSON.stringify(v.errors));
          if (!O.linkedDataPreserved(e, result.replace).ok) throw Error('Liaison financière altérée');
        }
        return {before: JSON.parse(before), result};
      };
      window.ligne1 = n => Array.from({length: n}, (_, i) => ({row: 'r1', col: 'c' + (i + 1)}));
    }""")
    yield page
    context.close()
    assert not errors, errors


def ids(e):
    return sorted(b["bindingId"] for b in e["bindings"])


def test_regles_option_b_liaisons_libres_actives_et_valeurs(ops):
    r = ops.evaluate("""a => {
      const out = {};
      let e = cree();                                              // 1-2 : vides, liaisons libres
      out.libres = run(e, ligne1(3));
      e = cree(); e.bindings[1] = Object.assign({}, e.bindings[1], a); // 3 : liaison active sur une cellule VIDE couverte
      out.active = run(e, ligne1(3));
      e = cree(); e.bindings[2].sourceRef = 'registre-externe';     // clé inconnue renseignée : jamais considérée libre
      out.inconnue = run(e, ligne1(3));
      e = cree(); e.content.rows[0].cells.c1.value = 1; e.content.rows[0].cells.c2.value = 1;   // 4 : deux valeurs
      out.deux = run(e, ligne1(3));
      e = cree(); e.content.rows[0].cells.c3.value = 12.5;          // 5 : valeur unique hors origine, liaison libre
      e.style.cellStyles = {r1: {c3: {bold: true}}};
      out.unique = run(e, ligne1(3));
      e = cree(); e.content.rows[0].cells.c2.value = 4.2; e.bindings[1] = Object.assign({}, e.bindings[1], a);   // 5 : valeur reliée
      out.reliee = run(e, ligne1(3));
      return out;
    }""", ACTIVE)
    # 1-2 : fusion autorisée ; les deux liaisons libres couvertes sont retirées (cellule et liste), l'origine garde la sienne
    lib = r["libres"]
    after = lib["result"]["replace"]
    assert lib["result"]["ok"] and after["content"]["merges"] == [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
    b = lib["before"]["content"]["rows"][0]["cells"]
    assert ids(after) == sorted(set(ids(lib["before"])) - {b["c2"]["bindingId"], b["c3"]["bindingId"]})
    assert after["content"]["rows"][0]["cells"]["c1"] == b["c1"]
    assert after["content"]["rows"][0]["cells"]["c2"]["bindingId"] is None and after["content"]["rows"][0]["cells"]["c3"]["bindingId"] is None
    assert after["content"]["rows"][1:] == lib["before"]["content"]["rows"][1:]          # cellules extérieures intactes
    # 3 : liaison active, même vide : refus, rien de modifié ; clé inconnue : refus
    for cas in ("active", "inconnue"):
        assert not r[cas]["result"]["ok"] and "liaison" in r[cas]["result"]["message"], cas
    # 4 : plusieurs valeurs : refus sans perte
    # (la cellule couverte porte une valeur ET une liaison : le refus est donné par le contrôle des liaisons, en premier)
    assert not r["deux"]["result"]["ok"] and "Fusion impossible" in r["deux"]["result"]["message"]
    assert "replace" not in r["deux"]["result"]
    # 5 : valeur unique : à l'origine avec son style et SA liaison ; la liaison libre de l'origine (vide) est retirée
    u, ub = r["unique"]["result"]["replace"], r["unique"]["before"]["content"]["rows"][0]["cells"]
    assert r["unique"]["result"]["ok"] and u["content"]["rows"][0]["cells"]["c1"] == ub["c3"]
    assert u["style"]["cellStyles"]["r1"]["c1"]["bold"] is True
    assert ub["c3"]["bindingId"] in ids(u) and ub["c1"]["bindingId"] not in ids(u) and ub["c2"]["bindingId"] not in ids(u)
    # 5 bis : valeur reliée unique hors origine : sa liaison active suit la valeur ; les libres vides sont retirées
    rl, rb = r["reliee"]["result"]["replace"], r["reliee"]["before"]
    assert r["reliee"]["result"]["ok"] and rl["content"]["rows"][0]["cells"]["c1"] == rb["content"]["rows"][0]["cells"]["c2"]
    actives = [x for x in rl["bindings"] if x["seriesId"]]
    assert actives == [x for x in rb["bindings"] if x["seriesId"]]                      # 6 : aucune référence active perdue


def test_interface_fusion_liaisons_libres_refus_liaison_reliee_annulation_rechargement(navigateur, trame):  # noqa: F811
    context = navigateur.new_context(viewport={"width": 1600, "height": 950})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate(CREER, elements_de_test())                       # el-tab : liaison libre sur chaque cellule,
        page.goto(f"{trame}/projets/{pid}")                                   # r1/c2 reliée (ZZTX10 XX), ligne 3 vide
        td(page, "r3", "c1").wait_for()
        avant = el_serveur(page, pid, "el-tab")

        def fusionner(first, last):
            td(page, *first).click()
            td(page, *last).click(modifiers=["Shift"])
            ruban = page.locator(".dm-workspace-ribbon")
            ruban.get_by_role("tab", name="Disposition", exact=True).click()
            ruban.get_by_role("button", name="Fusionner les cellules", exact=True).click()
        fusionner(("r1", "c2"), ("r2", "c2"))                                 # couvre r2/c2 sous la cellule reliée : valeurs
        assert "Fusion impossible" in page.locator(".dm-workspace-toast").last.inner_text()
        fusionner(("r2", "c3"), ("r3", "c3"))                                 # r2/c3 vide libre (origine), r3/c3 vide libre
        assert td(page, "r2", "c3").get_attribute("rowspan") == "2"
        fusionner(("r3", "c1"), ("r3", "c2"))                                 # ligne 3 vide, liaisons libres
        assert td(page, "r3", "c1").get_attribute("colspan") == "2"
        enregistrer(page)
        apres = el_serveur(page, pid, "el-tab")
        retirees = {"b-r3-c3", "b-r3-c2"}
        assert apres["content"]["merges"] == [{"rowKey": "r2", "columnKey": "c3", "rowSpan": 2, "colSpan": 1},
                                              {"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]
        assert ids(apres) == sorted(set(ids(avant)) - retirees)
        assert [b for b in apres["bindings"] if b["seriesId"]] == [b for b in avant["bindings"] if b["seriesId"]]
        assert [[c["value"] for c in r["cells"].values()] for r in apres["content"]["rows"]] == \
               [[c["value"] for c in r["cells"].values()] for r in avant["content"]["rows"]]
        annuler(page)
        annuler(page)
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == avant                       # retour exact, liaisons libres restaurées
        annuler(page, "Control+y")
        annuler(page, "Control+y")
        enregistrer(page)
        page.reload()
        td(page, "r3", "c1").wait_for()
        assert el_serveur(page, pid, "el-tab") == apres
        assert td(page, "r3", "c1").get_attribute("colspan") == "2" and td(page, "r2", "c3").get_attribute("rowspan") == "2"
    finally:
        context.close()
    assert not errors, errors

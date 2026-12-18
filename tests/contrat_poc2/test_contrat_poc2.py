"""Étape 3 — contrat poc-2 côté navigateur (contrats.js), sur les fixtures communes du contrat v1.1.

Chaque test charge contrats.js seul dans une page vierge (Edge sans fenêtre). Les fixtures sont synthétiques ;
le test des projets réels ne lit que des COPIES (variable TRAME_PROJETS_REELS), jamais data/.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from conftest import FIXTURES, fixture

CR, LF, TAB = chr(13), chr(10), chr(9)
# dossier de référence facultatif (poste de développement) : TRAME_CONTRAT_FIXTURES=<dossier des fixtures qui font foi>
CONTRAT_COMMUN = Path(os.environ["TRAME_CONTRAT_FIXTURES"]) if os.environ.get("TRAME_CONTRAT_FIXTURES") else None
INVALIDES = fixture("poc2_invalides.json")["cas"]
REFUS = fixture("poc1_refus.json")["cas"]


def js(page, code, *args):
    return page.evaluate(code, list(args) if len(args) != 1 else args[0])


def migrer(page, projet):
    return js(page, "p => DeckMaker.utils.migrateProject(p)", projet)


def valider(page, projet):
    return js(page, "p => DeckMaker.utils.validateProject(p)", projet)


# --- Fixtures : intégrité -----------------------------------------------------------------------------------


def test_fixtures_identiques_au_dossier_du_contrat():
    attendu = (FIXTURES / "EMPREINTES.txt").read_text(encoding="utf-8").split()
    noms = sorted(p.name for p in FIXTURES.glob("*.json"))
    assert len(noms) == 6
    for nom in noms:
        empreinte = hashlib.sha256((FIXTURES / nom).read_bytes()).hexdigest()
        assert empreinte in attendu, nom
        if CONTRAT_COMMUN and CONTRAT_COMMUN.exists():   # copie identique au dossier qui fait foi
            assert (CONTRAT_COMMUN / nom).read_bytes() == (FIXTURES / nom).read_bytes(), nom


# --- Migration poc-1 → poc-2 ------------------------------------------------------------------------------


def test_version_et_lecture(contrat):
    c = js(contrat, "() => ({ v: DeckMaker.contracts.SCHEMA_VERSION, lus: DeckMaker.contracts.READABLE_SCHEMA_VERSIONS })")
    assert c == {"v": "poc-2", "lus": ["poc-1", "poc-2"]}


def test_migration_egale_au_resultat_attendu(contrat):
    r = migrer(contrat, fixture("poc1_complet.json"))
    assert r["ok"], r
    assert r["value"] == fixture("poc1_complet.migre.json")          # égalité profonde (ordre des clés indifférent)


def test_rapport_egal_au_rapport_attendu(contrat):
    r = migrer(contrat, fixture("poc1_complet.json"))
    assert r["report"] == fixture("poc1_complet.rapport.json")       # mêmes entrées, même ordre, mêmes raisons


def test_migration_ne_modifie_pas_l_entree(contrat):
    reste = js(contrat, """p => { const avant = JSON.stringify(p); DeckMaker.utils.migrateProject(p);
        return JSON.stringify(p) === avant; }""", fixture("poc1_complet.json"))
    assert reste is True


def test_migration_idempotente(contrat):
    migre = fixture("poc1_complet.migre.json")
    r = migrer(contrat, migre)
    assert r["ok"] and r["value"] == migre and r["report"] == {"from": "poc-2", "to": "poc-2", "changes": []}


def test_projet_migre_valide(contrat):
    assert valider(contrat, migrer(contrat, fixture("poc1_complet.json"))["value"]) == {"ok": True, "errors": []}


def _annuler_rapport(migre, rapport):
    """Défait chaque entrée du rapport : le résultat doit être l'entrée poc-1 (aucune perte silencieuse)."""
    p = copy.deepcopy(migre)
    slides = {s["slideId"]: s for s in p["slides"]}
    for c in rapport["changes"]:
        if c["action"] == "version":
            p["schemaVersion"] = c["before"]
            continue
        cible = slides[c["slideId"]]
        if c["elementId"]:
            cible = next(e for e in cible["elements"] if e["elementId"] == c["elementId"])
        *chemin, feuille = c["path"].split(".")
        for k in chemin:
            cible = cible[k]
        if c["action"] == "added" and feuille.startswith("@"):   # P5 : ligne ajoutée (content.rows.@rowKey)
            cible[:] = [r for r in cible if r["rowKey"] != feuille[1:]]
        elif c["action"] == "added":
            del cible[feuille]
        elif c["action"] == "removed":   # P5 : clé retirée, rendue telle quelle
            assert feuille not in cible, c
            cible[feuille] = c["before"]
        else:
            assert cible[feuille] == c["after"], c
            cible[feuille] = c["before"]
    return p


def test_toute_difference_figure_au_rapport(contrat):
    p1 = fixture("poc1_complet.json")
    r = migrer(contrat, p1)
    assert _annuler_rapport(r["value"], r["report"]) == p1


def test_ids_liaisons_et_valeurs_conserves(contrat):
    p1, migre = fixture("poc1_complet.json"), migrer(contrat, fixture("poc1_complet.json"))["value"]
    for s1, s2 in zip(p1["slides"], migre["slides"]):
        assert s1["slideId"] == s2["slideId"]
        for e1, e2 in zip(s1["elements"], s2["elements"]):
            assert e1["elementId"] == e2["elementId"] and e1["bindings"] == e2["bindings"] and e1["layout"] == e2["layout"]
            if e1["kind"] == "chart":
                assert e1["content"]["series"] == e2["content"]["series"]   # cachedPoints, bindingId, libellés
            if e1["kind"] == "table":   # valeurs, colonnes, formats, clé inconnue legacyNote ; P5 : seule la ligne r0 (ex-en-tête) s'ajoute
                assert e1["content"]["columns"] == e2["content"]["columns"]
                assert e1["content"]["rows"] == [r for r in e2["content"]["rows"] if r["rowKey"] != "r0"]
                assert all(e2["style"][k] == v for k, v in e1["style"].items() if k not in ("showHeader", "zebra", "headerBackground", "headerColor"))
    assert migre["trame"] == p1["trame"]
    forme = migre["slides"][1]["elements"][0]
    assert forme["x-extension"] == p1["slides"][1]["elements"][0]["x-extension"] and forme["style"]["fillOpacity"] == 0.5
    reliee = migre["slides"][0]["elements"][3]["bindings"][0]
    assert reliee["seriesId"] == "fixture_actions|ZZAP XX|PX_LAST" and reliee["universeId"] == "fixture_actions"


@pytest.mark.parametrize("cas", REFUS, ids=[c["nom"] for c in REFUS])
def test_migration_refusee_en_entier(contrat, cas):
    r = js(contrat, """p => { const avant = JSON.stringify(p); const r = DeckMaker.utils.migrateProject(p);
        return { r: r, intacte: JSON.stringify(p) === avant }; }""", cas["projet"])
    assert r["intacte"]
    assert r["r"]["ok"] is False and "value" not in r["r"], r
    assert r["r"]["error"]["code"] == "DM_E_INVALID_VALUE" and r["r"]["error"]["message"]


def test_migration_d_un_element_isole(contrat):
    texte = fixture("poc1_complet.json")["slides"][0]["elements"][1]
    r = js(contrat, "a => DeckMaker.utils.migrateElement(a[0], a[1])", texte, "poc-1")
    assert r["ok"] and r["value"] == fixture("poc1_complet.migre.json")["slides"][0]["elements"][1]
    assert [c["action"] for c in r["report"]["changes"]] == ["normalized", "added"]
    assert js(contrat, "a => DeckMaker.utils.migrateElement(a[0], a[1]).ok", texte, "poc-9") is False
    p2 = fixture("poc2_complet.json")["slides"][0]["elements"][0]
    r = js(contrat, "a => DeckMaker.utils.migrateElement(a[0], a[1])", p2, "poc-2")
    assert r["ok"] and r["value"] == p2 and r["report"]["changes"] == []
    image = fixture("poc1_complet.json")["slides"][1]["elements"][2]          # src javascript: → null (M6)
    r = js(contrat, "a => DeckMaker.utils.migrateElement(a[0], a[1])", image, "poc-1")
    assert r["value"]["content"]["src"] is None and r["report"]["changes"][0]["before"] == "javascript:alert(1)"


# --- Validation poc-2 --------------------------------------------------------------------------------------


def test_projet_poc2_complet_valide(contrat):
    assert valider(contrat, fixture("poc2_complet.json")) == {"ok": True, "errors": []}


def test_projet_poc2_complet_non_modifie_par_la_migration(contrat):
    p2 = fixture("poc2_complet.json")
    r = migrer(contrat, p2)
    assert r["ok"] and r["value"] == p2 and r["report"]["changes"] == []


@pytest.mark.parametrize("cas", INVALIDES, ids=[c["regle"] + " " + c["nom"] for c in INVALIDES])
def test_cas_invalide_refuse(contrat, cas):
    v = js(contrat, "a => DeckMaker.utils.validateProject(appliquerCas(a[0], a[1]))", fixture("poc2_complet.json"), cas)
    assert v["ok"] is False
    assert any(cas["fragmentNavigateur"] in e for e in v["errors"]), v["errors"]
    if cas["remplace"] == "element":     # message préfixé par slideId/elementId (§ 9.3)
        assert any(e.startswith(cas["slideId"] + "/" + cas["valeur"]["elementId"] + " : ") for e in v["errors"]), v["errors"]


def test_nombre_non_fini_refuse(contrat):
    """G9 : non représentable en JSON strict, construit dans la page (NaN, Infinity)."""
    v = js(contrat, """p => { const q = DeckMaker.utils.clone(p);
        q.slides[1].elements[3].content.series[0].cachedPoints[0].y = NaN;
        q.slides[0].elements[2].layout.rotation = Infinity;
        return DeckMaker.utils.validateProject(q); }""", fixture("poc2_complet.json"))
    assert not v["ok"]
    assert any("cachedPoints[0].y : nombre non fini" in e for e in v["errors"])
    assert any("layout.rotation : nombre non fini" in e for e in v["errors"])


def test_validation_ne_leve_jamais_d_exception(contrat):
    for projet in [None, [], {"slides": None}, {"schemaVersion": "poc-2", "slides": [None, 3, {"slideId": "s", "elements": [None, "x", 4]}]},
                   {"schemaVersion": "poc-2", "projectId": "p", "sourceKind": "blank", "slides": [{"slideId": "s", "elements": [
                       {"elementId": "e", "kind": "chart", "layout": {"x": 0, "y": 0, "width": 1, "height": 1},
                        "bindings": [None, "b"], "content": {"series": [None, 2], "slices": [None]}, "style": None}]}]}]:
        v = valider(contrat, projet)
        assert v["ok"] is False and v["errors"], projet


def test_aller_retour_json(contrat):
    """lecture → migration → validation → sérialisation → relecture : identique, toujours valide."""
    r = js(contrat, """a => { const U = DeckMaker.utils, out = [];
        for (const brut of a) {
          const m = U.migrateProject(JSON.parse(brut));
          const texte = JSON.stringify(m.value), relu = JSON.parse(texte), m2 = U.migrateProject(relu);
          out.push({ ok: m.ok, valide: U.validateProject(relu).ok, identique: JSON.stringify(relu) === texte,
                     stable: m2.ok && m2.report.changes.length === 0 && JSON.stringify(m2.value) === texte });
        }
        return out; }""", [(FIXTURES / n).read_text(encoding="utf-8") for n in ("poc1_complet.json", "poc2_complet.json")])
    assert r == [{"ok": True, "valide": True, "identique": True, "stable": True}] * 2


# --- Texte structuré ---------------------------------------------------------------------------------------


TEXTES = ["", "a", LF, "a" + LF + "b", "a" + LF + LF + "b" + LF, TAB + "x" + TAB, LF + LF, "é – ▪ € 😀"]


def test_projection_et_paragraphes_reciproques(contrat):
    r = js(contrat, """ts => ts.map(t => { const T = DeckMaker.utils.text, p = T.fromPlainText(t);
        return { retour: T.toPlainText(p) === t, n: p.length, simple: T.isSimple(p) }; })""", TEXTES)
    assert all(x["retour"] and x["simple"] for x in r)
    assert [x["n"] for x in r] == [t.count(LF) + 1 for t in TEXTES]


def test_zone_simple_et_normalisation(contrat):
    riche = fixture("poc2_complet.json")["slides"][0]["elements"][0]["content"]["paragraphs"]
    r = js(contrat, """p => { const T = DeckMaker.utils.text;
        const n = T.normalize([{ runs: [{ text: 'a', style: { bold: true } }, { text: '', style: {} }, { text: 'b', style: { bold: true, color: null } }],
                                 level: 0, list: null, align: null, spaceAfterPt: 4 }]);
        return { riche: T.isSimple(p), n: n, vide: T.normalize([{ runs: [{ text: '', style: {} }], level: 0, list: null }]) }; }""", riche)
    assert r["riche"] is False
    assert r["n"] == [{"runs": [{"text": "ab", "style": {"bold": True}}], "level": 0, "list": None, "spaceAfterPt": 4}]
    assert r["vide"] == [{"runs": [{"text": "", "style": {}}], "level": 0, "list": None}]


def test_saisie_du_texte_d_une_zone_simple(contrat):
    simple = fixture("poc2_complet.json")["slides"][0]["elements"][1]
    r = js(contrat, "a => DeckMaker.utils.applyElementChange(a[0], 'content.text', a[1])", simple, "Un" + LF + LF + "Trois")
    assert r["ok"]
    c = r["value"]["content"]
    assert c["text"] == "Un" + LF + LF + "Trois" and [p["runs"][0]["text"] for p in c["paragraphs"]] == ["Un", "", "Trois"]
    r = js(contrat, "a => DeckMaker.utils.applyElementChange(a[0], 'content.text', a[1])", simple, "A" + CR + LF + "B")
    assert r["ok"] and r["value"]["content"]["text"] == "A" + LF + "B"     # retour chariot normalisé, jamais stocké


def test_saisie_du_texte_d_une_zone_riche_refusee(contrat):
    riche = fixture("poc2_complet.json")["slides"][0]["elements"][0]
    r = js(contrat, """e => { const avant = JSON.stringify(e); const r = DeckMaker.utils.applyElementChange(e, 'content.text', 'écrasé');
        return { r: r, intact: JSON.stringify(e) === avant }; }""", riche)
    assert r["intact"] and r["r"]["ok"] is False and r["r"]["error"]["code"] == "DM_E_INVALID_VALUE"


def test_ecriture_des_paragraphes_recalcule_le_texte(contrat):
    simple = fixture("poc2_complet.json")["slides"][0]["elements"][1]
    paras = [{"runs": [{"text": "Gras ", "style": {"bold": True}}, {"text": "et normal", "style": {}}], "level": 0, "list": None},
             {"runs": [{"text": "Puce", "style": {}}], "level": 1, "list": {"type": "bullet"}}]
    r = js(contrat, "a => DeckMaker.utils.applyElementChange(a[0], 'content.paragraphs', a[1])", simple, paras)
    assert r["ok"] and r["value"]["content"]["text"] == "Gras et normal" + LF + "Puce"
    assert r["value"]["content"]["paragraphs"] == paras


def test_creation_d_une_zone_de_texte(contrat):
    r = js(contrat, """() => { const U = DeckMaker.utils, p = U.createBlankProject({ name: 'x' }), e = U.createElement('text');
        p.slides[0].elements.push(e); return { c: e.content, v: U.validateProject(p) }; }""")
    assert r["v"]["ok"] and r["c"]["text"] == "Saisissez votre texte"
    assert r["c"]["paragraphs"] == [{"runs": [{"text": "Saisissez votre texte", "style": {}}], "level": 0, "list": None}]


# --- Champs facultatifs, duplication, sécurité --------------------------------------------------------------


def test_creation_d_un_champ_facultatif(contrat):
    tab = fixture("poc1_complet.migre.json")["slides"][0]["elements"][3]       # tableau sans aucun style poc-2
    r = js(contrat, """e => { const U = DeckMaker.utils;
        const a = U.setOptionalPath(e, 'style.border.widthPt', 1.5);
        const b = U.setOptionalPath(a.value, 'style.cellStyles.r1.c2.background', '#FFF4CC');
        const c = U.setOptionalPath(b.value, 'style.border.dash', 'dotted');            // parent déjà créé : chemin existant
        return { a: a.ok, b: b.ok, st: c.value.style, avant: e.style.border === undefined,
                 hors: U.setOptionalPath(e, 'style.inconnu.x', 1).ok, proto: U.setOptionalPath(e, 'style.__proto__.x', 1).ok,
                 couleur: U.setOptionalPath(e, 'style.rowStyles.r1.background', 'url(x)').ok,
                 protegee: U.setOptionalPath(e, 'content.rows.@r1.cells.c2.bindingId', null).ok }; }""", tab)
    assert r["a"] and r["b"] and r["avant"]                     # l'élément d'origine n'est pas modifié
    assert r["hors"] is False and r["proto"] is False and r["couleur"] is False and r["protegee"] is False
    assert r["st"]["border"] == {"widthPt": 1.5, "dash": "dotted"}
    assert r["st"]["cellStyles"]["r1"] == {"c2": {"background": "#FFF4CC"}}   # P5 : r0 (ex-en-tête) garde son format Texte
    assert set(r["st"]["cellStyles"]) == {"r0", "r1"}


def test_champ_facultatif_orphelin_refuse_a_la_validation(contrat):
    """setOptionalPath ne connaît pas les rowKey : la clé orpheline est écrite, puis refusée par validateProject (G6)."""
    v = js(contrat, """p => { const U = DeckMaker.utils, q = U.clone(p);
        const r = U.setOptionalPath(q.slides[0].elements[3], 'style.rowStyles.r9.bold', true);
        q.slides[0].elements[3] = r.value;
        return { ecrit: r.ok, v: U.validateProject(q) }; }""", fixture("poc1_complet.migre.json"))
    assert v["ecrit"] is True
    assert v["v"]["ok"] is False and any("clé inconnue « r9 »" in e for e in v["v"]["errors"])


def test_duplication_d_un_nuage_xy(contrat):
    r = js(contrat, """p => { const U = DeckMaker.utils, q = U.clone(p), s = q.slides[1], nuage = s.elements[2];
        const dup = U.duplicateElement(nuage); s.elements.push(dup.element);
        return { d: dup.element, map: dup.idMap, src: nuage, v: U.validateProject(q) }; }""", fixture("poc2_complet.json"))
    d, src = r["d"], r["src"]
    assert r["v"] == {"ok": True, "errors": []}
    assert set(r["map"]["bindings"]) == {"bnd-p2-y", "bnd-p2-x"}
    assert d["elementId"] != src["elementId"]
    ids = {b["bindingId"] for b in d["bindings"]}
    assert ids.isdisjoint({b["bindingId"] for b in src["bindings"]})
    serie = d["content"]["series"][0]
    assert {serie["bindingId"], serie["xSource"]["bindingId"]} == ids       # xSource renommé comme les autres
    assert [b["seriesId"] for b in d["bindings"]] == [b["seriesId"] for b in src["bindings"]]
    assert serie["cachedPoints"] == src["content"]["series"][0]["cachedPoints"]


ADRESSES = {
    "api/images/0123456789abcdef01234567.png": True, "api/images/0123456789abcdef01234567.svg": True,
    "data:image/png;base64,AAAA": True, "data:image/svg+xml;base64,AAAA": True, "data:image/jpeg;base64,AA": True,
    "api/images/0123456789ABCDEF01234567.png": False, "api/images/0123.png": False, "api/images/../x.png": False,
    "/api/images/0123456789abcdef01234567.png": False, "https://exemple.invalid/a.png": False,
    "//exemple.invalid/a.png": False, "javascript:alert(1)": False, "data:text/html;base64,PGI+": False,
    "DATA:image/png;base64,AAAA": False, "data:image/png,AAAA": False, "": False,
}


def test_regle_des_adresses_d_image(contrat):
    r = js(contrat, "ts => ts.map(t => DeckMaker.utils.isTrameImageSrc(t))", list(ADRESSES))
    assert dict(zip(ADRESSES, r)) == ADRESSES


def test_couleurs_dangereuses(contrat):
    """G3 partout dans l'élément ; une clé « fill » qui désigne un objet n'est pas une couleur (A4)."""
    p = fixture("poc2_complet.json")
    r = js(contrat, """p => { const U = DeckMaker.utils, out = {};
        for (const [nom, v] of [['url', 'url(https://x)'], ['expr', 'red;background:url(x)'], ['var', 'var(--x)'],
                                ['court', '#FFF'], ['long', '#FFFFFFF'], ['vide', ''], ['ok', '#a1B2c3'], ['nul', null]]) {
          const q = U.clone(p); q.slides[2].elements[3].style.fill = v; out[nom] = U.validateProject(q).ok;
        }
        const q = U.clone(p), t = q.slides[0].elements[2];        // tableau : colonne de clé « fill »
        t.content.columns[0].columnKey = 'fill';
        t.content.rows.forEach(r => { r.cells.fill = r.cells.c1; delete r.cells.c1; });
        t.style.columnStyles.fill = t.style.columnStyles.c1; delete t.style.columnStyles.c1;
        t.style.cellStyles.r1.fill = t.style.cellStyles.r1.c2; delete t.style.cellStyles.r1.c2;   // P5 : plus d'en-tête dans la fixture
        t.content.merges[0].columnKey = 'fill';
        out.cleFill = U.validateProject(q);
        return out; }""", p)
    assert r.pop("cleFill") == {"ok": True, "errors": []}
    assert r == {"url": False, "expr": False, "var": False, "court": False, "long": False, "vide": False, "ok": True, "nul": True}


def test_modification_couleur_refusee(contrat):
    e = fixture("poc2_complet.json")["slides"][2]["elements"][3]
    r = js(contrat, "e => DeckMaker.utils.applyElementChange(e, 'style.fill', 'url(https://x)')", e)
    assert r["ok"] is False


# --- Projets réels (copies uniquement) ---------------------------------------------------------------------

REELS = os.environ.get("TRAME_PROJETS_REELS")


@pytest.mark.skipif(not REELS, reason="TRAME_PROJETS_REELS non défini (dossier de COPIES de projets réels)")
def test_migration_des_projets_reels(contrat):
    fichiers = sorted(Path(REELS).glob("prj-*.json"))
    assert fichiers, REELS
    for f in fichiers:
        brut = f.read_text(encoding="utf-8")
        r = js(contrat, """b => { const U = DeckMaker.utils, p = JSON.parse(b), m = U.migrateProject(p);
            if (!m.ok) return { ok: false, err: m.error.message };
            const v = U.validateProject(m.value), m2 = U.migrateProject(m.value), act = {};
            m.report.changes.forEach(c => act[c.action] = (act[c.action] || 0) + 1);
            const sans = q => { q = U.clone(q); delete q.schemaVersion;
              q.slides.forEach(s => s.elements.forEach(e => { if (e.kind === 'text') delete e.content.paragraphs; })); return JSON.stringify(q); };
            return { ok: true, v: v.errors.slice(0, 5), actions: act, conserve: sans(p) === sans(m.value),
                     intacte: JSON.stringify(p) === JSON.stringify(JSON.parse(b)),
                     idem: m2.report.changes.length === 0 && JSON.stringify(m2.value) === JSON.stringify(m.value) }; }""", brut)
        assert r["ok"], (f.name, r)
        assert r["v"] == [] and r["conserve"] and r["intacte"] and r["idem"], (f.name, r)
        assert set(r["actions"]) <= {"version", "added"}, (f.name, r["actions"])   # aucune valeur remplacée


# --- Contrat v1.3 : police par cellule (patch ergonomique des tableaux), mêmes refus que le serveur ----------------

@pytest.mark.parametrize("police, valide", [("Georgia", True), (None, True), ("", False), ('Ari"al', False), ("A<b", False),
                                            ("x" * 65, False), (12, False), (True, False)])
def test_police_de_cellule_v13(contrat, police, valide):
    projet = copy.deepcopy(fixture("poc2_complet.json"))
    tab = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-p2-tab")
    tab["style"]["cellStyles"]["r1"]["c2"]["fontFamily"] = police
    tab["style"].setdefault("headerCellStyles", {}).setdefault("c1", {})["fontFamily"] = police
    assert valider(contrat, projet)["ok"] is valide, police
